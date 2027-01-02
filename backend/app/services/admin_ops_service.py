"""Milestone 21A — Non-blocking Enterprise Admin Operations Service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.services.audit_service import parse_json_field

app_logger = logging.getLogger("retail_bi")


def _str_dt(val: Any) -> Optional[str]:
    return str(val) if val is not None else None


def _invalidate_admin_overview_cache() -> None:
    try:
        from backend.app.api.v1.endpoints.admin_user360 import invalidate_user360_overview_cache

        invalidate_user360_overview_cache()
    except Exception:
        pass


async def _log_audit_nonblocking(
    db: AsyncSession,
    admin_user_id: str,
    action: str,
    meta: Dict[str, Any],
    target_user_id: Optional[str] = None,
) -> None:
    try:
        event_id = f"EVT_{uuid.uuid4().hex[:20].upper()}"
        await db.execute(
            text(
                """
                INSERT INTO admin_telemetry_audit (event_id, admin_user_id, target_user_id, action, meta_json, created_at)
                VALUES (:event_id, :admin_user_id, :target_user_id, :action, :meta_json, NOW(6));
                """
            ),
            {
                "event_id": event_id,
                "admin_user_id": admin_user_id,
                "target_user_id": target_user_id,
                "action": action,
                "meta_json": json.dumps(meta, default=str),
            },
        )
    except Exception as exc:
        app_logger.warning("Admin ops audit skipped (%s): %s", type(exc).__name__, exc)


# ------------------------------------------------------------------------------
# 1. Admin Alerts
# ------------------------------------------------------------------------------
async def create_alert(
    db: AsyncSession,
    severity: str,
    category: str,
    title: str,
    message: str,
    user_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    dataset_version_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    alert_id = f"ALT_{uuid.uuid4().hex[:20].upper()}"
    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        await db.execute(
            text(
                """
                INSERT INTO admin_alerts (
                    alert_id, severity, category, title, message,
                    user_id, tenant_id, dataset_version_id, status, created_at
                ) VALUES (
                    :alert_id, :severity, :category, :title, :message,
                    :user_id, :tenant_id, :dataset_version_id, 'OPEN', :created_at
                );
                """
            ),
            {
                "alert_id": alert_id,
                "severity": severity,
                "category": category,
                "title": title[:160],
                "message": message,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "dataset_version_id": dataset_version_id,
                "created_at": now_dt,
            },
        )
        await db.commit()
        _invalidate_admin_overview_cache()
        return {
            "alert_id": alert_id,
            "severity": severity,
            "category": category,
            "title": title[:160],
            "message": message,
            "user_id": user_id,
            "tenant_id": tenant_id,
            "dataset_version_id": dataset_version_id,
            "status": "OPEN",
            "resolved_by_email": None,
            "created_at": str(now_dt),
            "resolved_at": None,
        }
    except Exception as exc:
        app_logger.warning("create_alert skipped (%s): %s", type(exc).__name__, exc)
        try:
            await db.rollback()
        except Exception:
            pass
        return None


async def list_alerts(
    db: AsyncSession,
    status_filter: Optional[str] = None,
    severity_filter: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    where_clauses = ["1=1"]
    params: Dict[str, Any] = {"limit": limit}
    if status_filter:
        where_clauses.append("status = :status")
        params["status"] = status_filter.strip().upper()
    if severity_filter:
        where_clauses.append("severity = :severity")
        params["severity"] = severity_filter.strip().upper()

    res = await db.execute(
        text(
            f"""
            SELECT alert_id, severity, category, title, message, user_id, tenant_id,
                   dataset_version_id, status, resolved_by_email, created_at, resolved_at
            FROM admin_alerts
            WHERE {' AND '.join(where_clauses)}
            ORDER BY created_at DESC
            LIMIT :limit;
            """
        ),
        params,
    )
    return [
        {
            "alert_id": r["alert_id"],
            "severity": r["severity"],
            "category": r["category"],
            "title": r["title"],
            "message": r["message"],
            "user_id": r.get("user_id"),
            "tenant_id": r.get("tenant_id"),
            "dataset_version_id": r.get("dataset_version_id"),
            "status": r["status"],
            "resolved_by_email": r.get("resolved_by_email"),
            "created_at": str(r["created_at"]),
            "resolved_at": _str_dt(r.get("resolved_at")),
        }
        for r in res.mappings().all()
    ]


async def update_alert_status(
    db: AsyncSession,
    alert_id: str,
    new_status: str,
    actor_email: str,
) -> Dict[str, Any]:
    res = await db.execute(
        text(
            """
            SELECT alert_id, severity, category, title, message, user_id, tenant_id,
                   dataset_version_id, status, resolved_by_email, created_at, resolved_at
            FROM admin_alerts
            WHERE alert_id = :alert_id
            LIMIT 1;
            """
        ),
        {"alert_id": alert_id},
    )
    row = res.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Alert '{alert_id}' not found.")

    st = new_status.strip().upper()
    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    resolved_by = actor_email if st == "RESOLVED" else row.get("resolved_by_email")
    resolved_at = now_dt if st == "RESOLVED" else row.get("resolved_at")

    await db.execute(
        text(
            """
            UPDATE admin_alerts
            SET status = :status,
                resolved_by_email = :resolved_by,
                resolved_at = :resolved_at
            WHERE alert_id = :alert_id;
            """
        ),
        {
            "status": st,
            "resolved_by": resolved_by,
            "resolved_at": resolved_at,
            "alert_id": alert_id,
        },
    )
    await db.commit()
    return {
        "alert_id": row["alert_id"],
        "severity": row["severity"],
        "category": row["category"],
        "title": row["title"],
        "message": row["message"],
        "user_id": row.get("user_id"),
        "tenant_id": row.get("tenant_id"),
        "dataset_version_id": row.get("dataset_version_id"),
        "status": st,
        "resolved_by_email": resolved_by,
        "created_at": str(row["created_at"]),
        "resolved_at": _str_dt(resolved_at),
    }


# ------------------------------------------------------------------------------
# 2. Hourly API Request Metrics
# ------------------------------------------------------------------------------
async def record_api_metric_hourly(
    db: AsyncSession,
    method: str,
    route_pattern: str,
    status_code: int,
    latency_ms: float,
    metric_hour: Optional[datetime] = None,
) -> bool:
    now_utc = metric_hour or datetime.now(timezone.utc).replace(tzinfo=None)
    hour_bucket = now_utc.replace(minute=0, second=0, microsecond=0)
    lat_int = max(int(round(latency_ms)), 0)
    err_4xx = 1 if 400 <= status_code < 500 else 0
    err_5xx = 1 if status_code >= 500 else 0

    try:
        await db.execute(
            text(
                """
                INSERT INTO admin_api_request_metrics_hourly (
                    metric_hour, method, route_pattern,
                    request_count, error_4xx_count, error_5xx_count,
                    total_latency_ms, max_latency_ms
                ) VALUES (
                    :metric_hour, :method, :route_pattern,
                    1, :err_4xx, :err_5xx, :lat_ms, :lat_ms
                )
                ON DUPLICATE KEY UPDATE
                    request_count = request_count + 1,
                    error_4xx_count = error_4xx_count + VALUES(error_4xx_count),
                    error_5xx_count = error_5xx_count + VALUES(error_5xx_count),
                    total_latency_ms = total_latency_ms + VALUES(total_latency_ms),
                    max_latency_ms = GREATEST(max_latency_ms, VALUES(max_latency_ms));
                """
            ),
            {
                "metric_hour": hour_bucket,
                "method": str(method or "GET")[:10].upper(),
                "route_pattern": str(route_pattern or "/")[:160],
                "err_4xx": err_4xx,
                "err_5xx": err_5xx,
                "lat_ms": lat_int,
            },
        )
        return True
    except Exception as exc:
        app_logger.warning("record_api_metric_hourly skipped (%s): %s", type(exc).__name__, exc)
        return False


async def list_api_metrics(db: AsyncSession, limit: int = 100) -> List[Dict[str, Any]]:
    try:
        res = await db.execute(
            text(
                """
                SELECT metric_hour, method, route_pattern,
                       request_count, error_4xx_count, error_5xx_count,
                       total_latency_ms, max_latency_ms
                FROM admin_api_request_metrics_hourly
                ORDER BY metric_hour DESC, request_count DESC
                LIMIT :limit;
                """
            ),
            {"limit": limit},
        )
        items = []
        for r in res.mappings().all():
            req_cnt = max(0, int(r.get("request_count") or 0))
            tot_lat = max(0, int(r.get("total_latency_ms") or 0))
            items.append(
                {
                    "metric_hour": str(r.get("metric_hour") or ""),
                    "method": str(r.get("method") or "GET"),
                    "route_pattern": str(r.get("route_pattern") or "/"),
                    "request_count": req_cnt,
                    "error_4xx_count": max(0, int(r.get("error_4xx_count") or 0)),
                    "error_5xx_count": max(0, int(r.get("error_5xx_count") or 0)),
                    "total_latency_ms": tot_lat,
                    "avg_latency_ms": round(tot_lat / req_cnt, 2) if req_cnt > 0 else 0.0,
                    "max_latency_ms": max(0, int(r.get("max_latency_ms") or 0)),
                }
            )
        return items
    except Exception as exc:
        app_logger.warning("list_api_metrics skipped (%s): %s", type(exc).__name__, exc)
        return []


# ------------------------------------------------------------------------------
# 3. Granular User Action Events
# ------------------------------------------------------------------------------
async def record_user_action(
    db: AsyncSession,
    user_id: str,
    tenant_id: str,
    action_type: str,
    target_ref: Optional[str] = None,
    meta_json: Optional[Dict[str, Any]] = None,
) -> Optional[str]:
    event_id = f"ACT_{uuid.uuid4().hex[:20].upper()}"
    try:
        await db.execute(
            text(
                """
                INSERT INTO user_action_events (
                    event_id, user_id, tenant_id, action_type, target_ref, meta_json, created_at
                ) VALUES (
                    :event_id, :user_id, :tenant_id, :action_type, :target_ref, :meta_json, NOW(6)
                );
                """
            ),
            {
                "event_id": event_id,
                "user_id": user_id,
                "tenant_id": tenant_id,
                "action_type": action_type,
                "target_ref": str(target_ref)[:160] if target_ref else None,
                "meta_json": json.dumps(meta_json, default=str) if meta_json is not None else None,
            },
        )
        _invalidate_admin_overview_cache()
        return event_id
    except Exception as exc:
        app_logger.warning("record_user_action skipped (%s): %s", type(exc).__name__, exc)
        return None


async def list_user_actions(
    db: AsyncSession,
    user_id: Optional[str] = None,
    action_type: Optional[str] = None,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    where_clauses = ["1=1"]
    params: Dict[str, Any] = {"limit": limit}
    if user_id:
        where_clauses.append("e.user_id = :uid")
        params["uid"] = user_id.strip()
    if action_type:
        where_clauses.append("e.action_type = :atype")
        params["atype"] = action_type.strip().upper()

    res = await db.execute(
        text(
            f"""
            SELECT e.event_id, e.user_id, u.email, e.tenant_id, e.action_type,
                   e.target_ref, e.meta_json, e.created_at
            FROM user_action_events e
            LEFT JOIN app_users u ON u.user_id = e.user_id
            WHERE {' AND '.join(where_clauses)}
            ORDER BY e.created_at DESC
            LIMIT :limit;
            """
        ),
        params,
    )
    return [
        {
            "event_id": r["event_id"],
            "user_id": r["user_id"],
            "email": r.get("email"),
            "tenant_id": r["tenant_id"],
            "action_type": r["action_type"],
            "target_ref": r.get("target_ref"),
            "meta_json": parse_json_field(r.get("meta_json"), None),
            "created_at": str(r["created_at"]),
        }
        for r in res.mappings().all()
    ]


# ------------------------------------------------------------------------------
# 4. Workspace Quotas & Suspension
# ------------------------------------------------------------------------------
async def get_or_init_quota(
    db: AsyncSession,
    user_id: str,
    tenant_id: str,
    commit_on_init: bool = True,
) -> Dict[str, Any]:
    res = await db.execute(
        text(
            """
            SELECT q.user_id, u.email, q.tenant_id, q.max_datasets, q.max_storage_mb,
                   q.used_storage_mb, q.daily_ai_limit, q.is_suspended,
                   q.suspension_reason, q.updated_by_email, q.updated_at
            FROM admin_workspace_quotas q
            LEFT JOIN app_users u ON u.user_id = q.user_id
            WHERE q.user_id = :uid
            LIMIT 1;
            """
        ),
        {"uid": user_id},
    )
    row = res.mappings().first()
    if row:
        return {
            "user_id": row["user_id"],
            "email": row.get("email"),
            "tenant_id": row["tenant_id"],
            "max_datasets": int(row["max_datasets"]),
            "max_storage_mb": int(row["max_storage_mb"]),
            "used_storage_mb": float(row["used_storage_mb"] or 0.0),
            "daily_ai_limit": int(row["daily_ai_limit"]),
            "is_suspended": bool(row["is_suspended"]),
            "suspension_reason": row.get("suspension_reason"),
            "updated_by_email": row.get("updated_by_email"),
            "updated_at": _str_dt(row.get("updated_at")),
        }

    await db.execute(
        text(
            """
            INSERT IGNORE INTO admin_workspace_quotas (
                user_id, tenant_id, max_datasets, max_storage_mb, used_storage_mb, daily_ai_limit, is_suspended
            ) VALUES (:uid, :tid, 25, 500, 0.00, 100, FALSE);
            """
        ),
        {"uid": user_id, "tid": tenant_id},
    )
    if commit_on_init:
        await db.commit()
    return {
        "user_id": user_id,
        "email": None,
        "tenant_id": tenant_id,
        "max_datasets": 25,
        "max_storage_mb": 500,
        "used_storage_mb": 0.0,
        "daily_ai_limit": 100,
        "is_suspended": False,
        "suspension_reason": None,
        "updated_by_email": None,
        "updated_at": str(datetime.now(timezone.utc).replace(tzinfo=None)),
    }


async def enforce_workspace_quota(
    db: AsyncSession,
    user_id: str,
    tenant_id: str,
    check_upload: bool = False,
    incoming_file_bytes: int = 0,
) -> None:
    """
    Fail-safe workspace quota & suspension guard.
    Raises HTTP 403 if suspended or quota exceeded; logs warning and allows on transient DB errors.
    """
    try:
        quota = await get_or_init_quota(db, user_id, tenant_id, commit_on_init=False)
    except Exception as exc:
        app_logger.warning("Workspace quota lookup skipped (%s): %s", type(exc).__name__, exc)
        return

    if quota.get("is_suspended"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace suspended by platform administrator",
        )

    if not check_upload:
        return

    max_datasets = int(quota.get("max_datasets") or 25)
    max_storage_mb = float(quota.get("max_storage_mb") or 500)
    used_storage_mb = float(quota.get("used_storage_mb") or 0.0)
    incoming_mb = max(float(incoming_file_bytes or 0), 0.0) / (1024.0 * 1024.0)

    try:
        cnt_res = await db.execute(
            text("SELECT COUNT(*) FROM tenant_dataset_upload_registry WHERE tenant_id = :tid;"),
            {"tid": tenant_id},
        )
        ds_count = int(cnt_res.scalar() or 0)
        if ds_count >= max_datasets:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Workspace dataset quota exceeded ({ds_count}/{max_datasets} datasets).",
            )
    except HTTPException:
        raise
    except Exception as exc:
        app_logger.warning("Dataset count quota check skipped (%s): %s", type(exc).__name__, exc)

    projected_mb = used_storage_mb + incoming_mb
    if max_storage_mb > 0:
        if projected_mb > max_storage_mb:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Workspace storage quota exceeded ({projected_mb:.2f}/{max_storage_mb:.0f} MB).",
            )
        if (projected_mb / max_storage_mb) >= 0.90:
            await create_alert(
                db=db,
                severity="WARNING",
                category="QUOTA",
                title="Workspace Storage >= 90%",
                message=f"User {user_id} ({tenant_id}) reached {projected_mb:.2f} MB / {max_storage_mb:.0f} MB.",
                user_id=user_id,
                tenant_id=tenant_id,
            )
            try:
                await db.execute(text("CALL sp_set_app_tenant_context(:tid);"), {"tid": tenant_id})
            except Exception:
                pass


async def list_quotas(db: AsyncSession) -> List[Dict[str, Any]]:
    res = await db.execute(
        text(
            """
            SELECT u.user_id, u.email, u.tenant_id,
                   COALESCE(q.max_datasets, 25) AS max_datasets,
                   COALESCE(q.max_storage_mb, 500) AS max_storage_mb,
                   COALESCE(q.used_storage_mb, 0.00) AS used_storage_mb,
                   COALESCE(q.daily_ai_limit, 100) AS daily_ai_limit,
                   COALESCE(q.is_suspended, FALSE) AS is_suspended,
                   q.suspension_reason, q.updated_by_email, q.updated_at
            FROM app_users u
            LEFT JOIN admin_workspace_quotas q ON q.user_id = u.user_id
            ORDER BY u.created_at ASC;
            """
        )
    )
    return [
        {
            "user_id": r["user_id"],
            "email": r.get("email"),
            "tenant_id": r["tenant_id"],
            "max_datasets": int(r["max_datasets"]),
            "max_storage_mb": int(r["max_storage_mb"]),
            "used_storage_mb": float(r["used_storage_mb"] or 0.0),
            "daily_ai_limit": int(r["daily_ai_limit"]),
            "is_suspended": bool(r["is_suspended"]),
            "suspension_reason": r.get("suspension_reason"),
            "updated_by_email": r.get("updated_by_email"),
            "updated_at": _str_dt(r.get("updated_at")),
        }
        for r in res.mappings().all()
    ]


async def update_quota(
    db: AsyncSession,
    user_id: str,
    actor_email: str,
    actor_user_id: str,
    max_datasets: int,
    max_storage_mb: int,
    daily_ai_limit: int,
    is_suspended: bool,
    suspension_reason: Optional[str] = None,
) -> Dict[str, Any]:
    ures = await db.execute(
        text("SELECT user_id, email, tenant_id FROM app_users WHERE user_id = :uid LIMIT 1;"),
        {"uid": user_id},
    )
    u = ures.mappings().first()
    if not u:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"User '{user_id}' not found.")

    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    await db.execute(
        text(
            """
            INSERT INTO admin_workspace_quotas (
                user_id, tenant_id, max_datasets, max_storage_mb, daily_ai_limit,
                is_suspended, suspension_reason, updated_by_email, updated_at
            ) VALUES (
                :uid, :tid, :max_datasets, :max_storage_mb, :daily_ai_limit,
                :is_suspended, :suspension_reason, :updated_by_email, :updated_at
            )
            ON DUPLICATE KEY UPDATE
                max_datasets = VALUES(max_datasets),
                max_storage_mb = VALUES(max_storage_mb),
                daily_ai_limit = VALUES(daily_ai_limit),
                is_suspended = VALUES(is_suspended),
                suspension_reason = VALUES(suspension_reason),
                updated_by_email = VALUES(updated_by_email),
                updated_at = VALUES(updated_at);
            """
        ),
        {
            "uid": user_id,
            "tid": u["tenant_id"],
            "max_datasets": max_datasets,
            "max_storage_mb": max_storage_mb,
            "daily_ai_limit": daily_ai_limit,
            "is_suspended": is_suspended,
            "suspension_reason": suspension_reason,
            "updated_by_email": actor_email,
            "updated_at": now_dt,
        },
    )

    await _log_audit_nonblocking(
        db,
        admin_user_id=actor_user_id,
        target_user_id=user_id,
        action="UPDATE_WORKSPACE_QUOTA",
        meta={
            "max_datasets": max_datasets,
            "max_storage_mb": max_storage_mb,
            "daily_ai_limit": daily_ai_limit,
            "is_suspended": is_suspended,
            "suspension_reason": suspension_reason,
        },
    )
    await db.commit()
    return {
        "user_id": user_id,
        "email": u.get("email"),
        "tenant_id": u["tenant_id"],
        "max_datasets": max_datasets,
        "max_storage_mb": max_storage_mb,
        "used_storage_mb": 0.0,
        "daily_ai_limit": daily_ai_limit,
        "is_suspended": is_suspended,
        "suspension_reason": suspension_reason,
        "updated_by_email": actor_email,
        "updated_at": str(now_dt),
    }


# ------------------------------------------------------------------------------
# 5. Admin Announcements
# ------------------------------------------------------------------------------
async def list_announcements(db: AsyncSession) -> List[Dict[str, Any]]:
    res = await db.execute(
        text(
            """
            SELECT announcement_id, title, body, level, is_active,
                   starts_at, ends_at, created_by_email, created_at
            FROM admin_announcements
            ORDER BY created_at DESC;
            """
        )
    )
    return [
        {
            "announcement_id": r["announcement_id"],
            "title": r["title"],
            "body": r["body"],
            "level": r["level"],
            "is_active": bool(r["is_active"]),
            "starts_at": _str_dt(r.get("starts_at")),
            "ends_at": _str_dt(r.get("ends_at")),
            "created_by_email": r["created_by_email"],
            "created_at": str(r["created_at"]),
        }
        for r in res.mappings().all()
    ]


async def create_announcement(
    db: AsyncSession,
    actor_email: str,
    title: str,
    body: str,
    level: str = "INFO",
    is_active: bool = True,
    starts_at: Optional[str] = None,
    ends_at: Optional[str] = None,
) -> Dict[str, Any]:
    ann_id = f"ANN_{uuid.uuid4().hex[:20].upper()}"
    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    await db.execute(
        text(
            """
            INSERT INTO admin_announcements (
                announcement_id, title, body, level, is_active, starts_at, ends_at, created_by_email, created_at
            ) VALUES (
                :ann_id, :title, :body, :level, :is_active, :starts_at, :ends_at, :created_by_email, :created_at
            );
            """
        ),
        {
            "ann_id": ann_id,
            "title": title[:160],
            "body": body,
            "level": level,
            "is_active": is_active,
            "starts_at": starts_at,
            "ends_at": ends_at,
            "created_by_email": actor_email,
            "created_at": now_dt,
        },
    )
    await db.commit()
    return {
        "announcement_id": ann_id,
        "title": title[:160],
        "body": body,
        "level": level,
        "is_active": is_active,
        "starts_at": starts_at,
        "ends_at": ends_at,
        "created_by_email": actor_email,
        "created_at": str(now_dt),
    }


async def toggle_announcement(
    db: AsyncSession,
    announcement_id: str,
    is_active: bool,
) -> Dict[str, Any]:
    res = await db.execute(
        text(
            """
            SELECT announcement_id, title, body, level, is_active,
                   starts_at, ends_at, created_by_email, created_at
            FROM admin_announcements
            WHERE announcement_id = :ann_id
            LIMIT 1;
            """
        ),
        {"ann_id": announcement_id},
    )
    row = res.mappings().first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Announcement '{announcement_id}' not found.",
        )

    await db.execute(
        text("UPDATE admin_announcements SET is_active = :is_active WHERE announcement_id = :ann_id;"),
        {"is_active": is_active, "ann_id": announcement_id},
    )
    await db.commit()
    return {
        "announcement_id": row["announcement_id"],
        "title": row["title"],
        "body": row["body"],
        "level": row["level"],
        "is_active": is_active,
        "starts_at": _str_dt(row.get("starts_at")),
        "ends_at": _str_dt(row.get("ends_at")),
        "created_by_email": row["created_by_email"],
        "created_at": str(row["created_at"]),
    }


async def get_active_announcements(db: AsyncSession) -> List[Dict[str, Any]]:
    try:
        res = await db.execute(
            text(
                """
                SELECT announcement_id, title, body, level, is_active,
                       starts_at, ends_at, created_by_email, created_at
                FROM admin_announcements
                WHERE is_active = TRUE
                  AND (starts_at IS NULL OR starts_at <= NOW(6))
                  AND (ends_at IS NULL OR ends_at >= NOW(6))
                ORDER BY created_at DESC
                LIMIT 10;
                """
            )
        )
        return [
            {
                "announcement_id": r["announcement_id"],
                "title": r["title"],
                "body": r["body"],
                "level": r["level"],
                "is_active": bool(r["is_active"]),
                "starts_at": _str_dt(r.get("starts_at")),
                "ends_at": _str_dt(r.get("ends_at")),
                "created_by_email": r["created_by_email"],
                "created_at": str(r["created_at"]),
            }
            for r in res.mappings().all()
        ]
    except Exception as exc:
        app_logger.warning("get_active_announcements skipped (%s): %s", type(exc).__name__, exc)
        return []


# ------------------------------------------------------------------------------
# 6. Scheduled Report Digests (Milestone 22B)
# ------------------------------------------------------------------------------
def compute_next_run_at(frequency: str, from_dt: Optional[datetime] = None) -> datetime:
    base = from_dt or datetime.now(timezone.utc).replace(tzinfo=None)
    freq = (frequency or "WEEKLY").strip().upper()
    if freq == "DAILY":
        return base + timedelta(days=1)
    if freq == "MONTHLY":
        return base + timedelta(days=30)
    return base + timedelta(days=7)


def _row_to_digest(r: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "digest_id": r["digest_id"],
        "owner_user_id": r["owner_user_id"],
        "tenant_id": r["tenant_id"],
        "title": r["title"],
        "digest_type": r["digest_type"],
        "frequency": r["frequency"],
        "file_format": r["file_format"],
        "recipient_email": r["recipient_email"],
        "is_active": bool(r["is_active"]),
        "last_run_at": _str_dt(r.get("last_run_at")),
        "next_run_at": _str_dt(r.get("next_run_at")),
        "created_at": str(r["created_at"]),
    }


async def list_digests(db: AsyncSession) -> List[Dict[str, Any]]:
    res = await db.execute(
        text(
            """
            SELECT digest_id, owner_user_id, tenant_id, title, digest_type, frequency,
                   file_format, recipient_email, is_active, last_run_at, next_run_at, created_at
            FROM scheduled_report_digests
            ORDER BY created_at DESC;
            """
        )
    )
    return [_row_to_digest(dict(r)) for r in res.mappings().all()]


async def create_digest(
    db: AsyncSession,
    owner_user_id: str,
    tenant_id: str,
    title: str,
    digest_type: str,
    frequency: str,
    file_format: str,
    recipient_email: str,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    digest_id = f"DIG_{uuid.uuid4().hex[:20].upper()}"
    now_dt = now or datetime.now(timezone.utc).replace(tzinfo=None)
    next_dt = compute_next_run_at(frequency, from_dt=now_dt)

    await db.execute(
        text(
            """
            INSERT INTO scheduled_report_digests (
                digest_id, owner_user_id, tenant_id, title, digest_type, frequency,
                file_format, recipient_email, is_active, next_run_at, created_at
            ) VALUES (
                :digest_id, :owner_user_id, :tenant_id, :title, :digest_type, :frequency,
                :file_format, :recipient_email, TRUE, :next_run_at, :created_at
            );
            """
        ),
        {
            "digest_id": digest_id,
            "owner_user_id": owner_user_id,
            "tenant_id": tenant_id,
            "title": title[:160],
            "digest_type": digest_type,
            "frequency": frequency,
            "file_format": file_format,
            "recipient_email": recipient_email.strip().lower(),
            "next_run_at": next_dt,
            "created_at": now_dt,
        },
    )
    await db.commit()
    return {
        "digest_id": digest_id,
        "owner_user_id": owner_user_id,
        "tenant_id": tenant_id,
        "title": title[:160],
        "digest_type": digest_type,
        "frequency": frequency,
        "file_format": file_format,
        "recipient_email": recipient_email.strip().lower(),
        "is_active": True,
        "last_run_at": None,
        "next_run_at": str(next_dt),
        "created_at": str(now_dt),
    }


async def toggle_digest(
    db: AsyncSession,
    digest_id: str,
    is_active: bool,
) -> Dict[str, Any]:
    res = await db.execute(
        text(
            """
            SELECT digest_id, owner_user_id, tenant_id, title, digest_type, frequency,
                   file_format, recipient_email, is_active, last_run_at, next_run_at, created_at
            FROM scheduled_report_digests
            WHERE digest_id = :digest_id
            LIMIT 1;
            """
        ),
        {"digest_id": digest_id},
    )
    row = res.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Digest '{digest_id}' not found.")

    await db.execute(
        text("UPDATE scheduled_report_digests SET is_active = :is_active WHERE digest_id = :digest_id;"),
        {"is_active": is_active, "digest_id": digest_id},
    )
    await db.commit()
    out = _row_to_digest(dict(row))
    out["is_active"] = is_active
    return out


async def run_digest_now(
    db: AsyncSession,
    digest_id: str,
    actor_user_id: str,
    output_dir: Optional[Path] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    res = await db.execute(
        text(
            """
            SELECT digest_id, owner_user_id, tenant_id, title, digest_type, frequency,
                   file_format, recipient_email, is_active, last_run_at, next_run_at, created_at
            FROM scheduled_report_digests
            WHERE digest_id = :digest_id
            LIMIT 1;
            """
        ),
        {"digest_id": digest_id},
    )
    row = res.mappings().first()
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Digest '{digest_id}' not found.")

    summary: Dict[str, Any] = {"digest_type": row["digest_type"], "tenant_id": row["tenant_id"]}
    try:
        if row["digest_type"] == "ADMIN_OPS":
            mres = await db.execute(
                text(
                    """
                    SELECT
                        (SELECT COUNT(*) FROM user_auth_sessions WHERE signed_out_at IS NULL) AS active_sessions,
                        (SELECT COUNT(*) FROM user_dataset_output_snapshots) AS dataset_snapshots,
                        (SELECT COUNT(*) FROM admin_alerts WHERE status = 'OPEN') AS open_alerts;
                    """
                )
            )
            m = mres.mappings().first() or {}
            summary.update({k: int(v or 0) for k, v in dict(m).items()})
        else:
            await db.execute(text("CALL sp_set_app_tenant_context(:tid);"), {"tid": row["tenant_id"]})
            ores = await db.execute(
                text("SELECT total_orders, total_customers, net_sales FROM v_gold_sales_overview LIMIT 1;")
            )
            o = ores.mappings().first() or {}
            summary.update(
                {
                    "total_orders": int(o.get("total_orders") or 0),
                    "total_customers": int(o.get("total_customers") or 0),
                    "net_sales_gbp": float(o.get("net_sales") or 0.0),
                }
            )
    except Exception as exc:
        app_logger.warning("Digest KPI query fallback (%s): %s", type(exc).__name__, exc)

    now_dt = now or datetime.now(timezone.utc).replace(tzinfo=None)
    next_dt = compute_next_run_at(row["frequency"], from_dt=now_dt)

    base_dir = (output_dir or (settings.STORAGE_ROOT / "digests")).resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    ts_slug = now_dt.strftime("%Y%m%d_%H%M%S")
    ext = str(row["file_format"] or "CSV").lower()
    target_path = (base_dir / f"{digest_id}_{ts_slug}.{ext}").resolve()
    if base_dir not in target_path.parents:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid digest output path.")

    if ext == "csv":
        lines = ["metric,value"] + [f"{k},{v}" for k, v in summary.items()]
        payload_bytes = ("\n".join(lines) + "\n").encode("utf-8")
    else:
        payload_bytes = json.dumps({"digest_id": digest_id, "generated_at": str(now_dt), "summary": summary}, indent=2).encode("utf-8")
    target_path.write_bytes(payload_bytes)

    await db.execute(
        text(
            """
            UPDATE scheduled_report_digests
            SET last_run_at = :last_run_at,
                next_run_at = :next_run_at
            WHERE digest_id = :digest_id;
            """
        ),
        {"last_run_at": now_dt, "next_run_at": next_dt, "digest_id": digest_id},
    )
    await _log_audit_nonblocking(
        db,
        admin_user_id=actor_user_id,
        action="RUN_SCHEDULED_DIGEST",
        meta={"digest_id": digest_id, "report_path": str(target_path), "bytes_written": len(payload_bytes)},
    )
    await db.commit()

    out = _row_to_digest(dict(row))
    out["last_run_at"] = str(now_dt)
    out["next_run_at"] = str(next_dt)
    return {
        "digest": out,
        "report_path": str(target_path),
        "bytes_written": len(payload_bytes),
        "summary": summary,
    }


# ------------------------------------------------------------------------------
# 6. Live Data Lineage Graph (Milestone 25)
# ------------------------------------------------------------------------------
async def get_data_lineage(
    db: AsyncSession,
    lakehouse_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Compute fail-safe live medallion + telemetry + lakehouse lineage graph."""
    snapshot_count = 0
    total_raw_rows = 0
    total_silver_rows = 0
    total_quarantined_rows = 0
    upload_registry_count = 0
    active_models_count = 0
    total_sessions = 0
    total_tab_opens = 0
    lakehouse_file_count = 0

    try:
        sres = await db.execute(
            text(
                """
                SELECT
                    COUNT(*) AS snapshot_count,
                    COALESCE(SUM(raw_row_count), 0) AS total_raw_rows,
                    COALESCE(SUM(silver_row_count), 0) AS total_silver_rows,
                    COALESCE(SUM(quarantine_row_count), 0) AS total_quarantined_rows
                FROM user_dataset_output_snapshots;
                """
            )
        )
        srow = sres.mappings().first() or {}
        snapshot_count = int(srow.get("snapshot_count") or 0)
        total_raw_rows = int(srow.get("total_raw_rows") or 0)
        total_silver_rows = int(srow.get("total_silver_rows") or 0)
        total_quarantined_rows = int(srow.get("total_quarantined_rows") or 0)
    except Exception as exc:
        app_logger.warning("Lineage snapshot query skipped (%s): %s", type(exc).__name__, exc)

    try:
        ures = await db.execute(text("SELECT COUNT(*) AS upload_count FROM tenant_dataset_upload_registry;"))
        urow = ures.mappings().first() or {}
        upload_registry_count = int(urow.get("upload_count") or 0)
    except Exception as exc:
        app_logger.warning("Lineage upload registry query skipped (%s): %s", type(exc).__name__, exc)

    try:
        mres = await db.execute(text("SELECT COUNT(*) AS active_models FROM ml_model_registry WHERE is_active = 1;"))
        mrow = mres.mappings().first() or {}
        active_models_count = int(mrow.get("active_models") or 0)
    except Exception as exc:
        app_logger.warning("Lineage ML registry query skipped (%s): %s", type(exc).__name__, exc)

    try:
        tres = await db.execute(text("SELECT COUNT(*) AS total_sessions FROM user_auth_sessions;"))
        trow = tres.mappings().first() or {}
        total_sessions = int(trow.get("total_sessions") or 0)
    except Exception as exc:
        app_logger.warning("Lineage sessions query skipped (%s): %s", type(exc).__name__, exc)

    try:
        ares = await db.execute(text("SELECT COALESCE(SUM(open_count), 0) AS total_opens FROM user_tab_activity_daily;"))
        arow = ares.mappings().first() or {}
        total_tab_opens = int(arow.get("total_opens") or 0)
    except Exception as exc:
        app_logger.warning("Lineage tab activity query skipped (%s): %s", type(exc).__name__, exc)

    try:
        lh_dir = (lakehouse_root or (settings.STORAGE_ROOT / "lakehouse")).resolve()
        if lh_dir.exists() and lh_dir.is_dir():
            lakehouse_file_count = sum(1 for p in lh_dir.rglob("*") if p.is_file())
    except Exception as exc:
        app_logger.warning("Lineage lakehouse scan skipped (%s): %s", type(exc).__name__, exc)

    contract_name = "retail_transactions_v1.json"
    contract_fields = 11
    try:
        cpath = Path("data_engineering/contracts/retail_transactions_v1.json")
        if cpath.exists():
            cdata = json.loads(cpath.read_text(encoding="utf-8"))
            contract_name = str(cdata.get("contract_name") or contract_name)
    except Exception:
        pass

    dataset_count = max(snapshot_count, upload_registry_count)
    denom = total_silver_rows + total_quarantined_rows
    quarantine_rate_pct = round((total_quarantined_rows / denom) * 100.0, 4) if denom > 0 else 0.0
    quarantine_status = "WARNING" if quarantine_rate_pct > 2.0 else "HEALTHY"

    nodes: List[Dict[str, Any]] = [
        {
            "id": "sources",
            "title": "Dataset Sources",
            "column": 1,
            "status": "HEALTHY" if dataset_count > 0 else "READY",
            "metric_label": f"{total_raw_rows:,} raw rows",
            "secondary_metric": f"{dataset_count:,} uploaded datasets",
            "row_count": total_raw_rows,
            "tables_views": ["tenant_dataset_upload_registry", "retail_transactions"],
            "description": "Raw CSV/XLSX customer uploads and Bronze ingestion registry with immutable archival.",
            "adr_ref": "ADR-003-sha256-quarantine-isolation.md",
            "metadata": {"dataset_count": dataset_count, "upload_registry_count": upload_registry_count},
        },
        {
            "id": "telemetry",
            "title": "Live Telemetry",
            "column": 1,
            "status": "HEALTHY" if (total_sessions > 0 or total_tab_opens > 0) else "READY",
            "metric_label": f"{total_sessions:,} sessions",
            "secondary_metric": f"{total_tab_opens:,} tab opens",
            "row_count": total_sessions + total_tab_opens,
            "tables_views": ["user_auth_sessions", "user_tab_activity_daily"],
            "description": "Non-blocking authentication session tracking and daily user tab-open telemetry.",
            "adr_ref": "ADR-002-fail-closed-db-rls.md",
            "metadata": {"total_sessions": total_sessions, "total_tab_opens": total_tab_opens},
        },
        {
            "id": "contracts",
            "title": "Contracts & SHA-256",
            "column": 2,
            "status": "HEALTHY",
            "metric_label": "11-field SHA-256",
            "secondary_metric": contract_name,
            "row_count": contract_fields,
            "tables_views": ["data_engineering/contracts/retail_transactions_v1.json", "staging_retail_transactions"],
            "description": "Declarative schema drift, null-rate, and numeric bounds contract plus 11-field SHA-256 deduplication.",
            "adr_ref": "ADR-003-sha256-quarantine-isolation.md",
            "metadata": {"contract_file": "retail_transactions_v1.json", "fingerprint_fields": 11},
        },
        {
            "id": "silver",
            "title": "Silver Validated",
            "column": 2,
            "status": "HEALTHY" if total_silver_rows > 0 else "READY",
            "metric_label": f"{total_silver_rows:,} valid rows",
            "secondary_metric": "Tenant RLS enforced",
            "row_count": total_silver_rows,
            "tables_views": ["silver_retail_transactions", "fn_get_effective_tenant()"],
            "description": "Cleansed, deduplicated transactional records isolated per tenant via fail-closed MySQL RLS.",
            "adr_ref": "ADR-002-fail-closed-db-rls.md",
            "metadata": {"silver_row_count": total_silver_rows},
        },
        {
            "id": "quarantine",
            "title": "Quarantine Vault",
            "column": 2,
            "status": quarantine_status,
            "metric_label": f"{total_quarantined_rows:,} quarantined",
            "secondary_metric": f"{quarantine_rate_pct:.2f}% anomaly rate",
            "row_count": total_quarantined_rows,
            "tables_views": ["quarantine_retail_transactions"],
            "description": "Isolated invalid, negative-price, or malformed rows prevented from polluting Gold analytics.",
            "adr_ref": "ADR-003-sha256-quarantine-isolation.md",
            "metadata": {"quarantine_rate_pct": quarantine_rate_pct},
        },
        {
            "id": "gold",
            "title": "Gold Pre-Aggregations",
            "column": 3,
            "status": "HEALTHY",
            "metric_label": "10 views + gold_agg_*",
            "secondary_metric": "66–70s -> 11.8–638.7 ms",
            "row_count": 10,
            "tables_views": ["v_gold_* (10 baseline views)", "gold_agg_* pre-agg tables", "sp_refresh_tenant_affinity_chunk"],
            "description": "Indexed pre-aggregation tables switched via Migration 010b with decoupled chunked SKU affinity.",
            "adr_ref": "ADR-001-gold-preaggregation-tables.md",
            "metadata": {"latency_improvement": "66–70s -> 11.8–638.7 ms"},
        },
        {
            "id": "bi_snapshots",
            "title": "BI Snapshots",
            "column": 4,
            "status": "HEALTHY" if snapshot_count > 0 else "READY",
            "metric_label": f"{snapshot_count:,} snapshots",
            "secondary_metric": "KPIs, schema & charts",
            "row_count": snapshot_count,
            "tables_views": ["user_dataset_output_snapshots"],
            "description": "Deduplicated per-user dataset BI output snapshots storing KPIs, monthly series, and 25-row previews.",
            "adr_ref": "ADR-001-gold-preaggregation-tables.md",
            "metadata": {"snapshot_count": snapshot_count},
        },
        {
            "id": "ml_models",
            "title": "ML Model Registry",
            "column": 4,
            "status": "HEALTHY" if active_models_count > 0 else "READY",
            "metric_label": f"{active_models_count:,} active models",
            "secondary_metric": "Propensity, RFM & CF",
            "row_count": active_models_count,
            "tables_views": ["ml_model_registry", "ml_prediction_history"],
            "description": "Versioned scikit-learn & heuristic models with SHA-256 artifact checksums and active gating.",
            "adr_ref": "ADR-004-chunked-resumable-affinity.md",
            "metadata": {"active_models_count": active_models_count},
        },
        {
            "id": "lakehouse",
            "title": "Parquet Lakehouse",
            "column": 4,
            "status": "HEALTHY" if lakehouse_file_count > 0 else "READY",
            "metric_label": f"{lakehouse_file_count:,} exported files",
            "secondary_metric": "Hive Parquet + DuckDB",
            "row_count": lakehouse_file_count,
            "tables_views": ["storage/lakehouse/", "data_engineering/parquet_exporter.py"],
            "description": "Hive-partitioned Parquet/JSONL analytical exports queryable zero-copy via DuckDB.",
            "adr_ref": "ADR-005-hive-parquet-duckdb-lakehouse.md",
            "metadata": {"exported_files": lakehouse_file_count},
        },
    ]

    edges: List[Dict[str, str]] = [
        {"source": "sources", "target": "contracts", "label": "Ingest & Validate"},
        {"source": "telemetry", "target": "bi_snapshots", "label": "Usage Telemetry"},
        {"source": "contracts", "target": "silver", "label": "Valid Records"},
        {"source": "contracts", "target": "quarantine", "label": "Quarantined"},
        {"source": "silver", "target": "gold", "label": "Pre-Aggregate"},
        {"source": "silver", "target": "lakehouse", "label": "Hive Export"},
        {"source": "gold", "target": "bi_snapshots", "label": "Serve BI"},
        {"source": "gold", "target": "ml_models", "label": "Train & Score"},
    ]

    return {
        "nodes": nodes,
        "edges": edges,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
