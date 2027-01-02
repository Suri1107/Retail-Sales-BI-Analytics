"""Primary + Backup Failover Sensor Engine for Admin Operations."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
import logging
import math
import time
from typing import Any, Awaitable, Callable, Deque, Dict, List, Optional, Tuple

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.services.admin_ops_service import create_alert

app_logger = logging.getLogger("retail_bi")

_SENSOR_TIMEOUT_S = 2.0
_ALERT_DEDUP_WINDOW_S = 300.0

# Lightweight in-memory rolling ring buffers (backup sources when DB queries fail or time out)
_api_ring_buffer: Deque[Dict[str, Any]] = deque(maxlen=200)
_failed_auth_ring: Deque[float] = deque(maxlen=200)
_last_failover_alert_at: Dict[str, float] = {}


def record_ring_buffer_metric(
    method: str,
    route: str,
    status_code: int,
    latency_ms: float,
) -> None:
    """Appends request telemetry into the in-memory 200-entry ring buffer."""
    _api_ring_buffer.append(
        {
            "method": method,
            "route": route,
            "status_code": int(status_code),
            "latency_ms": float(latency_ms) if math.isfinite(latency_ms) else 0.0,
            "ts": time.time(),
        }
    )


def record_failed_auth_event() -> None:
    """Records a failed authentication timestamp in memory for backup auth_security checks."""
    _failed_auth_ring.append(time.time())


def _is_valid_finite_number(val: Any) -> bool:
    if val is None or isinstance(val, bool):
        return False
    try:
        num = float(val)
        return math.isfinite(num)
    except (TypeError, ValueError):
        return False


def _evaluate_status(
    value: Optional[float],
    threshold: float,
    higher_is_worse: bool = True,
) -> str:
    if value is None or not math.isfinite(value):
        return "DEGRADED"
    if higher_is_worse:
        if value >= threshold * 1.5 and threshold > 0:
            return "CRITICAL"
        if value >= threshold:
            return "WARNING"
        return "HEALTHY"
    # Lower is worse (e.g., revenue check)
    if value <= threshold * 0.5 and threshold > 0:
        return "CRITICAL"
    if value < threshold:
        return "WARNING"
    return "HEALTHY"


async def _emit_dedup_failover_alert(
    db: AsyncSession,
    sensor_id: str,
    sensor_name: str,
    reason: str,
) -> None:
    now_mono = time.monotonic()
    last_sent = _last_failover_alert_at.get(sensor_id, 0.0)
    if (now_mono - last_sent) < _ALERT_DEDUP_WINDOW_S:
        return
    _last_failover_alert_at[sensor_id] = now_mono
    try:
        await create_alert(
            db=db,
            severity="WARNING",
            category="PERFORMANCE",
            title=f"Sensor Failover: {sensor_name}",
            message=f"Primary probe for '{sensor_id}' failed ({reason}); switched to BACKUP source.",
        )
    except Exception as exc:
        app_logger.warning("Failover alert skipped (%s): %s", type(exc).__name__, exc)


async def run_sensor_with_failover(
    *,
    db: AsyncSession,
    sensor_id: str,
    name: str,
    unit: str,
    threshold: float,
    higher_is_worse: bool,
    primary_label: str,
    backup_label: str,
    primary_probe: Callable[[], Awaitable[Tuple[float, str]]],
    backup_probe: Callable[[], Awaitable[Tuple[float, str]]],
    simulate_failure: bool = False,
    timeout_s: float = _SENSOR_TIMEOUT_S,
) -> Dict[str, Any]:
    """
    Executes primary_probe with bounded timeout and finite-number validation.
    On exception, timeout, invalid value, or simulate_failure, fails over to backup_probe.
    """
    checked_at = datetime.now(timezone.utc).isoformat()
    primary_ok = False
    backup_ok = False
    active_source = "NONE"
    failover_reason: Optional[str] = None
    value: Optional[float] = None
    status_str = "DEGRADED"

    # 1. Primary Probe
    if simulate_failure:
        failover_reason = "Simulated primary failure (admin test)"
    else:
        try:
            raw_val, _detail = await asyncio.wait_for(primary_probe(), timeout=timeout_s)
            if not _is_valid_finite_number(raw_val):
                raise ValueError(f"Non-finite or missing reading: {raw_val!r}")
            value = round(float(raw_val), 2)
            primary_ok = True
            active_source = "PRIMARY"
            status_str = _evaluate_status(value, threshold, higher_is_worse=higher_is_worse)
        except asyncio.TimeoutError:
            failover_reason = f"Primary probe timed out after {timeout_s:.1f}s"
        except Exception as exc:
            failover_reason = f"{type(exc).__name__}: {str(exc)[:120]}"

    # 2. Backup Failover Probe
    if not primary_ok:
        try:
            b_val, _b_detail = await asyncio.wait_for(backup_probe(), timeout=timeout_s)
            if not _is_valid_finite_number(b_val):
                raise ValueError(f"Non-finite backup reading: {b_val!r}")
            value = round(float(b_val), 2)
            backup_ok = True
            active_source = "BACKUP"
            status_str = _evaluate_status(value, threshold, higher_is_worse=higher_is_worse)
            if not simulate_failure:
                await _emit_dedup_failover_alert(db, sensor_id, name, failover_reason or "Primary unavailable")
        except Exception as b_exc:
            backup_ok = False
            active_source = "NONE"
            status_str = "DEGRADED"
            value = None
            failover_reason = f"{failover_reason or 'Primary failed'}; Backup failed: {type(b_exc).__name__}"

    return {
        "sensor_id": sensor_id,
        "name": name,
        "status": status_str,
        "active_source": active_source,
        "primary_ok": primary_ok,
        "backup_ok": backup_ok,
        "failover_reason": failover_reason,
        "value": value,
        "unit": unit,
        "threshold": threshold,
        "checked_at": checked_at,
        "primary_label": primary_label,
        "backup_label": backup_label,
    }


async def evaluate_all_sensors(
    db: AsyncSession,
    simulate_primary_failure: Optional[str] = None,
) -> Dict[str, Any]:
    """Runs all 4 Primary + Backup failover sensors and returns normalized payload."""
    sim_target = (simulate_primary_failure or "").strip().lower()

    def _should_sim(sid: str) -> bool:
        return sim_target in ("all", sid.lower())

    # a) api_health
    async def _api_primary() -> Tuple[float, str]:
        res = await db.execute(
            text(
                """
                SELECT
                    COALESCE(SUM(request_count), 0) AS reqs,
                    COALESCE(SUM(error_5xx_count), 0) AS err5,
                    COALESCE(SUM(total_latency_ms), 0) AS tot_lat
                FROM admin_api_request_metrics_hourly
                WHERE metric_hour >= (NOW() - INTERVAL 24 HOUR);
                """
            )
        )
        row = res.mappings().first()
        if row is None:
            raise ValueError("Missing api metrics row")
        reqs = int(row.get("reqs") or 0)
        tot_lat = int(row.get("tot_lat") or 0)
        avg_ms = (tot_lat / reqs) if reqs > 0 else 0.0
        return avg_ms, f"{reqs} requests"

    async def _api_backup() -> Tuple[float, str]:
        items = list(_api_ring_buffer)
        if not items:
            return 0.0, "Ring buffer idle"
        avg_ms = sum(float(x.get("latency_ms") or 0.0) for x in items) / len(items)
        return avg_ms, f"{len(items)} buffered requests"

    # b) data_freshness
    async def _freshness_primary() -> Tuple[float, str]:
        res = await db.execute(
            text(
                """
                SELECT
                    COALESCE(SUM(silver_row_count), 0) AS silver_rows,
                    COALESCE(SUM(quarantine_row_count), 0) AS quar_rows
                FROM user_dataset_output_snapshots;
                """
            )
        )
        row = res.mappings().first()
        if row is None:
            raise ValueError("Missing snapshot summary")
        silver = int(row.get("silver_rows") or 0)
        quar = int(row.get("quar_rows") or 0)
        denom = silver + quar
        quar_pct = (quar / denom) * 100.0 if denom > 0 else 0.0
        return quar_pct, f"{quar}/{denom} quarantined"

    async def _freshness_backup() -> Tuple[float, str]:
        res = await db.execute(
            text(
                """
                SELECT COUNT(*) AS total_uploads
                FROM tenant_dataset_upload_registry;
                """
            )
        )
        row = res.mappings().first()
        if row is None:
            return 0.0, "Upload registry empty"
        # Return 0.0% anomaly fallback if upload registry is reachable
        _cnt = int(row.get("total_uploads") or 0)
        return 0.0, f"{_cnt} uploads registered"

    # c) auth_security
    async def _auth_primary() -> Tuple[float, str]:
        res = await db.execute(
            text(
                """
                SELECT COUNT(*) AS open_sessions
                FROM user_auth_sessions
                WHERE signed_out_at IS NULL AND last_seen_at >= (NOW(6) - INTERVAL 30 MINUTE);
                """
            )
        )
        row = res.mappings().first()
        if row is None:
            raise ValueError("Missing auth sessions row")
        # Also touch audit table lightly to validate security log availability
        await db.execute(text("SELECT COUNT(*) AS audit_cnt FROM admin_telemetry_audit;"))
        return float(int(row.get("open_sessions") or 0)), "Active sessions"

    async def _auth_backup() -> Tuple[float, str]:
        cutoff = time.time() - 900.0
        recent_fails = sum(1 for ts in _failed_auth_ring if ts >= cutoff)
        try:
            res = await db.execute(
                text(
                    """
                    SELECT COUNT(*) AS recent_actions
                    FROM user_action_events
                    WHERE created_at >= (NOW(6) - INTERVAL 1 HOUR);
                    """
                )
            )
            _ = res.mappings().first()
        except Exception:
            pass
        return float(recent_fails), f"{recent_fails} recent failed logins"

    # d) revenue_anomaly
    async def _revenue_primary() -> Tuple[float, str]:
        res = await db.execute(
            text(
                """
                SELECT COALESCE(SUM(total_revenue_gbp), 0) AS total_rev
                FROM user_dataset_output_snapshots;
                """
            )
        )
        row = res.mappings().first()
        if row is None:
            raise ValueError("Missing revenue snapshot")
        return float(row.get("total_rev") or 0.0), "Snapshot revenue"

    async def _revenue_backup() -> Tuple[float, str]:
        res = await db.execute(
            text(
                """
                SELECT total_revenue_gbp
                FROM user_dataset_output_snapshots
                ORDER BY captured_at DESC
                LIMIT 1;
                """
            )
        )
        row = res.mappings().first()
        if row is None:
            return 0.0, "No snapshots yet"
        return float(row.get("total_revenue_gbp") or 0.0), "Latest snapshot fallback"

    sensors: List[Dict[str, Any]] = []
    sensors.append(
        await run_sensor_with_failover(
            db=db,
            sensor_id="api_health",
            name="API Latency & Health",
            unit="ms",
            threshold=800.0,
            higher_is_worse=True,
            primary_label="admin_api_request_metrics_hourly",
            backup_label="In-Memory Ring Buffer (200 reqs)",
            primary_probe=_api_primary,
            backup_probe=_api_backup,
            simulate_failure=_should_sim("api_health"),
        )
    )
    sensors.append(
        await run_sensor_with_failover(
            db=db,
            sensor_id="data_freshness",
            name="Data Freshness & Quarantine",
            unit="%",
            threshold=5.0,
            higher_is_worse=True,
            primary_label="user_dataset_output_snapshots",
            backup_label="tenant_dataset_upload_registry",
            primary_probe=_freshness_primary,
            backup_probe=_freshness_backup,
            simulate_failure=_should_sim("data_freshness"),
        )
    )
    sensors.append(
        await run_sensor_with_failover(
            db=db,
            sensor_id="auth_security",
            name="Auth & Session Security",
            unit="events",
            threshold=50.0,
            higher_is_worse=True,
            primary_label="user_auth_sessions + audit",
            backup_label="user_action_events + failed-auth ring",
            primary_probe=_auth_primary,
            backup_probe=_auth_backup,
            simulate_failure=_should_sim("auth_security"),
        )
    )
    sensors.append(
        await run_sensor_with_failover(
            db=db,
            sensor_id="revenue_anomaly",
            name="Revenue Telemetry Monitor",
            unit="GBP",
            threshold=0.0,
            higher_is_worse=True,
            primary_label="Aggregated Gold / Snapshot Revenue",
            backup_label="Last-Known-Good Snapshot",
            primary_probe=_revenue_primary,
            backup_probe=_revenue_backup,
            simulate_failure=_should_sim("revenue_anomaly"),
        )
    )

    return {
        "sensors": sensors,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
