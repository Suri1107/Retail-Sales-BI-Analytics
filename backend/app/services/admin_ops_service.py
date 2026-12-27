"""Milestone 21A — Non-blocking Enterprise Admin Operations Service."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.services.audit_service import parse_json_field

app_logger = logging.getLogger("retail_bi")


def _str_dt(val: Any) -> Optional[str]:
    return str(val) if val is not None else None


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
        req_cnt = int(r["request_count"] or 0)
        tot_lat = int(r["total_latency_ms"] or 0)
        items.append(
            {
                "metric_hour": str(r["metric_hour"]),
                "method": r["method"],
                "route_pattern": r["route_pattern"],
                "request_count": req_cnt,
                "error_4xx_count": int(r["error_4xx_count"] or 0),
                "error_5xx_count": int(r["error_5xx_count"] or 0),
                "total_latency_ms": tot_lat,
                "avg_latency_ms": round(tot_lat / req_cnt, 2) if req_cnt > 0 else 0.0,
                "max_latency_ms": int(r["max_latency_ms"] or 0),
            }
        )
    return items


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
