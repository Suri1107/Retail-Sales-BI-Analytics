"""Milestone 20B — Non-blocking backend telemetry persistence helpers."""

from __future__ import annotations

from datetime import date, datetime
import ipaddress
import json
import logging
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

app_logger = logging.getLogger("retail_bi")

MAX_SAMPLE_ROWS = 25
VALID_LOGOUT_REASONS = ("MANUAL", "EXPIRED", "REVOKED", "UNKNOWN")


def truncate_ip_prefix(ip_address: Optional[str]) -> Optional[str]:
    """Returns a privacy-preserving IP prefix (/24 IPv4 or /48 IPv6), max 64 chars."""
    if not ip_address:
        return None
    raw = str(ip_address).split(",")[0].strip()
    if not raw or raw.lower() == "unknown":
        return None
    try:
        ip_obj = ipaddress.ip_address(raw)
        if isinstance(ip_obj, ipaddress.IPv4Address):
            net = ipaddress.ip_network(f"{ip_obj}/24", strict=False)
            return str(net)[:64]
        net6 = ipaddress.ip_network(f"{ip_obj}/48", strict=False)
        return str(net6)[:64]
    except ValueError:
        return raw[:64]


def _json_dumps_safe(val: Any) -> Optional[str]:
    if val is None:
        return None
    return json.dumps(val, default=str, ensure_ascii=False)


def _invalidate_admin_overview_cache() -> None:
    try:
        from backend.app.api.v1.endpoints.admin_user360 import invalidate_user360_overview_cache

        invalidate_user360_overview_cache()
    except Exception:
        pass


async def record_sign_in(
    db: AsyncSession,
    user_id: str,
    tenant_id: str,
    workspace_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> Optional[str]:
    """Inserts a new user_auth_sessions row. Never raises on telemetry errors."""
    session_id = f"SES_{uuid.uuid4().hex[:20].upper()}"
    ip_prefix = truncate_ip_prefix(ip_address)
    ua = (user_agent or "").strip()[:512] or None
    ws_id = workspace_id or (tenant_id if str(tenant_id).startswith("WS_") else None)
    try:
        await db.execute(
            text(
                """
                INSERT INTO user_auth_sessions (
                    session_id, user_id, tenant_id, workspace_id,
                    signed_in_at, last_seen_at, logout_reason, ip_prefix, user_agent
                ) VALUES (
                    :session_id, :user_id, :tenant_id, :workspace_id,
                    NOW(6), NOW(6), 'UNKNOWN', :ip_prefix, :user_agent
                );
                """
            ),
            {
                "session_id": session_id,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "workspace_id": ws_id,
                "ip_prefix": ip_prefix,
                "user_agent": ua,
            },
        )
        _invalidate_admin_overview_cache()
        return session_id
    except Exception as exc:
        app_logger.warning("Telemetry record_sign_in skipped (%s): %s", type(exc).__name__, exc)
        return None


async def record_sign_out(
    db: AsyncSession,
    user_id: str,
    session_id: Optional[str] = None,
    reason: str = "MANUAL",
) -> bool:
    """Marks a user session signed out. Never raises on telemetry errors."""
    safe_reason = reason if reason in VALID_LOGOUT_REASONS else "UNKNOWN"
    try:
        if session_id:
            await db.execute(
                text(
                    """
                    UPDATE user_auth_sessions
                    SET signed_out_at = NOW(6),
                        last_seen_at = NOW(6),
                        logout_reason = :reason
                    WHERE session_id = :session_id
                      AND user_id = :user_id;
                    """
                ),
                {"session_id": session_id, "user_id": user_id, "reason": safe_reason},
            )
        else:
            await db.execute(
                text(
                    """
                    UPDATE user_auth_sessions
                    SET signed_out_at = NOW(6),
                        last_seen_at = NOW(6),
                        logout_reason = :reason
                    WHERE user_id = :user_id
                      AND signed_out_at IS NULL
                    ORDER BY signed_in_at DESC
                    LIMIT 1;
                    """
                ),
                {"user_id": user_id, "reason": safe_reason},
            )
        _invalidate_admin_overview_cache()
        return True
    except Exception as exc:
        app_logger.warning("Telemetry record_sign_out skipped (%s): %s", type(exc).__name__, exc)
        return False


async def upsert_tab_open(
    db: AsyncSession,
    user_id: str,
    tenant_id: str,
    tab_key: str,
    subtab_key: str = "",
    dwell_ms: int = 0,
    activity_date: Optional[date] = None,
) -> bool:
    """Upserts daily tab open counts and dwell time. Never raises on telemetry errors."""
    safe_date = activity_date or date.today()
    safe_tab = str(tab_key or "").strip()[:64]
    safe_subtab = str(subtab_key or "").strip()[:64]
    safe_dwell = max(int(dwell_ms or 0), 0)
    if not safe_tab:
        return False
    try:
        await db.execute(
            text(
                """
                INSERT INTO user_tab_activity_daily (
                    activity_date, user_id, tenant_id, tab_key, subtab_key,
                    open_count, total_dwell_ms, last_opened_at
                ) VALUES (
                    :activity_date, :user_id, :tenant_id, :tab_key, :subtab_key,
                    1, :dwell_ms, NOW(6)
                )
                ON DUPLICATE KEY UPDATE
                    open_count = open_count + 1,
                    total_dwell_ms = total_dwell_ms + VALUES(total_dwell_ms),
                    last_opened_at = NOW(6);
                """
            ),
            {
                "activity_date": safe_date,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "tab_key": safe_tab,
                "subtab_key": safe_subtab,
                "dwell_ms": safe_dwell,
            },
        )
        _invalidate_admin_overview_cache()
        return True
    except Exception as exc:
        app_logger.warning("Telemetry upsert_tab_open skipped (%s): %s", type(exc).__name__, exc)
        return False


async def upsert_dataset_output_snapshot(
    db: AsyncSession,
    user_id: str,
    tenant_id: str,
    dataset_version_id: str,
    upload_id: Optional[str] = None,
    filename: str = "dataset.csv",
    file_format: str = "CSV",
    file_size_bytes: Optional[int] = None,
    raw_row_count: int = 0,
    silver_row_count: int = 0,
    quarantine_row_count: int = 0,
    date_range_start: Optional[str] = None,
    date_range_end: Optional[str] = None,
    total_revenue_gbp: float = 0.0,
    schema_json: Optional[Any] = None,
    sample_rows_json: Optional[List[Dict[str, Any]]] = None,
    kpi_summary_json: Optional[Dict[str, Any]] = None,
    chart_payload_json: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Upserts a per-(user_id, dataset_version_id) dataset output snapshot. Caps sample_rows at 25."""
    snapshot_id = f"SNP_{uuid.uuid4().hex[:20].upper()}"
    capped_samples = list(sample_rows_json)[:MAX_SAMPLE_ROWS] if sample_rows_json is not None else None
    try:
        await db.execute(
            text(
                """
                INSERT INTO user_dataset_output_snapshots (
                    snapshot_id, user_id, tenant_id, dataset_version_id, upload_id,
                    filename, file_format, file_size_bytes,
                    raw_row_count, silver_row_count, quarantine_row_count,
                    date_range_start, date_range_end, total_revenue_gbp,
                    schema_json, sample_rows_json, kpi_summary_json, chart_payload_json,
                    captured_at
                ) VALUES (
                    :snapshot_id, :user_id, :tenant_id, :dataset_version_id, :upload_id,
                    :filename, :file_format, :file_size_bytes,
                    :raw_row_count, :silver_row_count, :quarantine_row_count,
                    :date_range_start, :date_range_end, :total_revenue_gbp,
                    :schema_json, :sample_rows_json, :kpi_summary_json, :chart_payload_json,
                    NOW(6)
                )
                ON DUPLICATE KEY UPDATE
                    upload_id = VALUES(upload_id),
                    filename = VALUES(filename),
                    file_format = VALUES(file_format),
                    file_size_bytes = VALUES(file_size_bytes),
                    raw_row_count = VALUES(raw_row_count),
                    silver_row_count = VALUES(silver_row_count),
                    quarantine_row_count = VALUES(quarantine_row_count),
                    date_range_start = VALUES(date_range_start),
                    date_range_end = VALUES(date_range_end),
                    total_revenue_gbp = VALUES(total_revenue_gbp),
                    schema_json = VALUES(schema_json),
                    sample_rows_json = VALUES(sample_rows_json),
                    kpi_summary_json = VALUES(kpi_summary_json),
                    chart_payload_json = VALUES(chart_payload_json),
                    captured_at = NOW(6);
                """
            ),
            {
                "snapshot_id": snapshot_id,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "dataset_version_id": str(dataset_version_id)[:64],
                "upload_id": str(upload_id)[:64] if upload_id else None,
                "filename": str(filename or "dataset")[:255],
                "file_format": str(file_format or "CSV")[:32],
                "file_size_bytes": int(file_size_bytes) if file_size_bytes is not None else None,
                "raw_row_count": max(int(raw_row_count or 0), 0),
                "silver_row_count": max(int(silver_row_count or 0), 0),
                "quarantine_row_count": max(int(quarantine_row_count or 0), 0),
                "date_range_start": date_range_start,
                "date_range_end": date_range_end,
                "total_revenue_gbp": round(float(total_revenue_gbp or 0.0), 2),
                "schema_json": _json_dumps_safe(schema_json),
                "sample_rows_json": _json_dumps_safe(capped_samples),
                "kpi_summary_json": _json_dumps_safe(kpi_summary_json),
                "chart_payload_json": _json_dumps_safe(chart_payload_json),
            },
        )
        _invalidate_admin_overview_cache()
        return snapshot_id
    except Exception as exc:
        app_logger.warning("Telemetry upsert_dataset_output_snapshot skipped (%s): %s", type(exc).__name__, exc)
        return None


async def capture_dataset_snapshot_from_db(
    db: AsyncSession,
    user_id: str,
    tenant_id: str,
    dataset_id: str,
    upload_id: str,
    fencing_token: int,
    fallback_counts: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    """Queries Gold views (under tenant context) + upload/manifest metadata and persists a dataset output snapshot."""
    try:
        meta_res = await db.execute(
            text(
                """
                SELECT u.source_file_name, u.source_file_size_bytes,
                       m.staged_record_count, m.valid_work_record_count, m.quarantine_record_count
                FROM tenant_dataset_upload_registry u
                LEFT JOIN tenant_dataset_prepared_manifest m
                  ON m.tenant_id = u.tenant_id AND m.upload_id = u.upload_id AND m.fencing_token = :ft
                WHERE u.tenant_id = :tid AND u.upload_id = :uid
                LIMIT 1;
                """
            ),
            {"tid": tenant_id, "uid": upload_id, "ft": fencing_token},
        )
        meta = meta_res.mappings().first() or {}
        filename = str(meta.get("source_file_name") or f"{dataset_id}_{upload_id}.csv")
        file_format = filename.rsplit(".", 1)[-1].upper() if "." in filename else "CSV"
        file_size = meta.get("source_file_size_bytes")
        fb = fallback_counts or {}
        raw_cnt = int(meta.get("staged_record_count") or fb.get("raw_row_count") or 0)
        silver_cnt = int(meta.get("valid_work_record_count") or fb.get("silver_row_count") or 0)
        quar_cnt = int(meta.get("quarantine_record_count") or fb.get("quarantine_row_count") or 0)

        ov: Dict[str, Any] = {}
        dt_row: Dict[str, Any] = {}
        sample_rows: List[Dict[str, Any]] = []
        monthly_series: List[Dict[str, Any]] = []

        # Query Gold views under tenant session context (least-privilege fastapi_app safe)
        try:
            await db.execute(text("CALL sp_set_app_tenant_context(:tid);"), {"tid": tenant_id})

            ov_res = await db.execute(
                text(
                    """
                    SELECT total_orders, total_customers, net_sales
                    FROM v_gold_sales_overview
                    LIMIT 1;
                    """
                )
            )
            ov = dict(ov_res.mappings().first() or {})

            dt_res = await db.execute(
                text(
                    """
                    SELECT MIN(sales_date) AS min_dt, MAX(sales_date) AS max_dt
                    FROM v_gold_executive_daily_sales;
                    """
                )
            )
            dt_row = dict(dt_res.mappings().first() or {})

            sample_res = await db.execute(
                text(
                    """
                    SELECT stock_code, description, total_quantity_sold AS quantity,
                           average_selling_price AS unit_price, net_revenue AS total_amount,
                           orders_count
                    FROM v_gold_product_performance
                    ORDER BY net_revenue DESC
                    LIMIT 25;
                    """
                )
            )
            sample_rows = [dict(r) for r in sample_res.mappings().all()]

            chart_res = await db.execute(
                text(
                    """
                    SELECT year_month_label AS month_label,
                           ROUND(COALESCE(net_commercial_revenue, 0.00), 2) AS net_revenue,
                           COALESCE(total_invoices, 0) AS orders_count
                    FROM v_gold_monthly_sales_trends
                    ORDER BY sales_year ASC, sales_month ASC
                    LIMIT 24;
                    """
                )
            )
            monthly_series = [
                {"label": r["month_label"], "net_revenue": float(r["net_revenue"] or 0.0), "orders": int(r["orders_count"] or 0)}
                for r in chart_res.mappings().all()
            ]
        except Exception as gold_exc:
            app_logger.warning(
                "Telemetry Gold enrichment skipped for %s (%s): %s",
                tenant_id,
                type(gold_exc).__name__,
                gold_exc,
            )
            try:
                await db.rollback()
            except Exception:
                pass

        schema_json = [
            {"column": "stock_code", "type": "VARCHAR(64)"},
            {"column": "description", "type": "VARCHAR(500)"},
            {"column": "quantity", "type": "BIGINT"},
            {"column": "unit_price", "type": "DECIMAL(10,2)"},
            {"column": "total_amount", "type": "DECIMAL(12,2)"},
            {"column": "orders_count", "type": "BIGINT"},
        ]
        total_rev = float(ov.get("net_sales") or 0.0)
        total_orders = int(ov.get("total_orders") or 0)
        kpi_summary = {
            "total_revenue_gbp": round(total_rev, 2),
            "total_orders": total_orders,
            "total_customers": int(ov.get("total_customers") or 0),
            "average_order_value_gbp": round(total_rev / total_orders, 2) if total_orders > 0 else 0.0,
            "raw_row_count": raw_cnt,
            "silver_row_count": silver_cnt,
            "quarantine_row_count": quar_cnt,
        }
        chart_payload = {"monthly_revenue_series": monthly_series}
        dataset_version_id = f"{dataset_id}:{upload_id}:{fencing_token}"

        return await upsert_dataset_output_snapshot(
            db=db,
            user_id=user_id,
            tenant_id=tenant_id,
            dataset_version_id=dataset_version_id,
            upload_id=upload_id,
            filename=filename,
            file_format=file_format,
            file_size_bytes=file_size,
            raw_row_count=raw_cnt,
            silver_row_count=silver_cnt,
            quarantine_row_count=quar_cnt,
            date_range_start=str(dt_row["min_dt"]) if dt_row.get("min_dt") else None,
            date_range_end=str(dt_row["max_dt"]) if dt_row.get("max_dt") else None,
            total_revenue_gbp=total_rev,
            schema_json=schema_json,
            sample_rows_json=sample_rows,
            kpi_summary_json=kpi_summary,
            chart_payload_json=chart_payload,
        )
    except Exception as exc:
        app_logger.warning("Telemetry capture_dataset_snapshot_from_db skipped (%s): %s", type(exc).__name__, exc)
        return None
