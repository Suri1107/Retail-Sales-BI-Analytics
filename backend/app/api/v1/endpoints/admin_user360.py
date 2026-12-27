"""Milestone 20C — Read-only Platform-Owner Admin User 360° Telemetry Endpoints."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import require_platform_owner
from backend.app.api.v1.endpoints.health import _safe_pool_metrics
from backend.app.core.cache import analytics_cache
from backend.app.core.database import get_db_session
from backend.app.core.security import TokenPayload
from backend.app.schemas.admin_user360 import (
    AdminAuthSessionsResponse,
    AdminCrossUserDatasetsResponse,
    AdminDatasetOutputSnapshotResponse,
    AdminTabActivityResponse,
    AdminTelemetryAuditItem,
    AdminUser360DetailResponse,
    AdminUser360ListItem,
    AdminUser360ListResponse,
    AdminUser360OverviewResponse,
    AdminUser360SystemHealthResponse,
    RecentTelemetryEventItem,
    TopEngagedUserItem,
    TopTabItem,
    UserAuthSessionItem,
    UserDatasetSummaryItem,
    UserTabActivityItem,
)
from backend.app.services.ai_provider_service import AIProviderService
from backend.app.services.audit_service import parse_json_field

app_logger = logging.getLogger("retail_bi")

router = APIRouter(dependencies=[Depends(require_platform_owner)])

_OVERVIEW_TTL_S = 10.0
_overview_cache: Optional[tuple[float, AdminUser360OverviewResponse]] = None
_overview_lock = asyncio.Lock()


def invalidate_user360_overview_cache() -> None:
    global _overview_cache
    _overview_cache = None


def _str_dt(val: Any) -> Optional[str]:
    return str(val) if val is not None else None


@router.get("/overview", response_model=AdminUser360OverviewResponse, summary="User 360° KPI Overview & Recent Telemetry")
async def get_user360_overview(
    db: AsyncSession = Depends(get_db_session),
):
    """Returns platform-wide user, session, dataset, and tab engagement totals."""
    global _overview_cache
    now = time.monotonic()
    if _overview_cache is not None and (now - _overview_cache[0]) < _OVERVIEW_TTL_S:
        return _overview_cache[1]

    async with _overview_lock:
        now2 = time.monotonic()
        if _overview_cache is not None and (now2 - _overview_cache[0]) < _OVERVIEW_TTL_S:
            return _overview_cache[1]
        resp = await _compute_user360_overview(db)
        _overview_cache = (time.monotonic(), resp)
        return resp


async def _compute_user360_overview(db: AsyncSession) -> AdminUser360OverviewResponse:
    kpi_res = await db.execute(
        text(
            """
            SELECT
                (SELECT COUNT(*) FROM app_users) AS total_users,
                (SELECT COUNT(DISTINCT user_id) FROM user_auth_sessions
                 WHERE signed_out_at IS NULL AND last_seen_at >= (NOW(6) - INTERVAL 30 MINUTE)) AS online_users,
                (SELECT COUNT(*) FROM user_auth_sessions WHERE signed_out_at IS NULL) AS active_sessions,
                (SELECT COUNT(*) FROM user_dataset_output_snapshots) AS total_datasets,
                (SELECT COALESCE(SUM(raw_row_count), 0) FROM user_dataset_output_snapshots) AS total_raw_rows,
                (SELECT COALESCE(SUM(silver_row_count), 0) FROM user_dataset_output_snapshots) AS total_silver_rows,
                (SELECT COALESCE(SUM(quarantine_row_count), 0) FROM user_dataset_output_snapshots) AS total_quarantined_rows,
                (SELECT COALESCE(SUM(open_count), 0) FROM user_tab_activity_daily) AS total_tab_opens;
            """
        )
    )
    kpi = kpi_res.mappings().first() or {}

    top_res = await db.execute(
        text(
            """
            SELECT tab_key, subtab_key,
                   COALESCE(SUM(open_count), 0) AS total_opens,
                   COALESCE(SUM(total_dwell_ms), 0) AS total_dwell_ms,
                   COUNT(DISTINCT user_id) AS unique_users
            FROM user_tab_activity_daily
            GROUP BY tab_key, subtab_key
            ORDER BY total_opens DESC
            LIMIT 10;
            """
        )
    )
    top_tabs = [
        TopTabItem(
            tab_key=r["tab_key"],
            subtab_key=r["subtab_key"] or "",
            total_opens=int(r["total_opens"] or 0),
            total_dwell_ms=int(r["total_dwell_ms"] or 0),
            unique_users=int(r["unique_users"] or 0),
        )
        for r in top_res.mappings().all()
    ]

    ev_res = await db.execute(
        text(
            """
            SELECT event_type, user_id, email, tenant_id, summary, occurred_at
            FROM (
                SELECT 'SIGN_IN' AS event_type, s.user_id, u.email, s.tenant_id,
                       CONCAT('Signed in (', COALESCE(s.ip_prefix, 'unknown'), ')') AS summary,
                       s.signed_in_at AS occurred_at
                FROM user_auth_sessions s
                LEFT JOIN app_users u ON u.user_id = s.user_id
                UNION ALL
                SELECT 'DATASET_CAPTURE' AS event_type, d.user_id, u.email, d.tenant_id,
                       CONCAT('Captured ', d.filename, ' (', d.silver_row_count, ' silver rows)') AS summary,
                       d.captured_at AS occurred_at
                FROM user_dataset_output_snapshots d
                LEFT JOIN app_users u ON u.user_id = d.user_id
            ) AS combined_events
            ORDER BY occurred_at DESC
            LIMIT 15;
            """
        )
    )
    recent_events = [
        RecentTelemetryEventItem(
            event_type=r["event_type"],
            user_id=r["user_id"],
            email=r.get("email"),
            tenant_id=r["tenant_id"],
            summary=r["summary"],
            occurred_at=str(r["occurred_at"]),
        )
        for r in ev_res.mappings().all()
    ]

    return AdminUser360OverviewResponse(
        total_users=int(kpi.get("total_users") or 0),
        online_users=int(kpi.get("online_users") or 0),
        active_sessions=int(kpi.get("active_sessions") or 0),
        total_datasets=int(kpi.get("total_datasets") or 0),
        total_raw_rows=int(kpi.get("total_raw_rows") or 0),
        total_silver_rows=int(kpi.get("total_silver_rows") or 0),
        total_quarantined_rows=int(kpi.get("total_quarantined_rows") or 0),
        total_tab_opens=int(kpi.get("total_tab_opens") or 0),
        top_tabs=top_tabs,
        recent_events=recent_events,
    )


@router.get("/users", response_model=AdminUser360ListResponse, summary="Deduplicated User Directory with Telemetry Aggregates")
async def list_user360_directory(
    search: Optional[str] = Query(default=None, max_length=128),
    region: Optional[str] = Query(default=None, max_length=64),
    online_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db_session),
):
    """Returns strictly 1 deduplicated row per app_users.user_id via pre-aggregated subqueries."""
    where_clauses = ["1=1"]
    params: Dict[str, Any] = {"limit": limit, "offset": offset}
    if search:
        where_clauses.append("(u.email LIKE :q OR u.full_name LIKE :q OR u.user_id LIKE :q OR u.tenant_id LIKE :q)")
        params["q"] = f"%{search.strip()}%"
    if region:
        where_clauses.append("JSON_UNQUOTE(JSON_EXTRACT(ts.settings_json, '$.region')) = :region")
        params["region"] = region.strip()
    if online_only:
        where_clauses.append("COALESCE(sa.is_online, 0) = 1")

    where_sql = " AND ".join(where_clauses)
    base_from = f"""
        FROM app_users u
        LEFT JOIN app_tenant_settings ts ON ts.tenant_id = u.tenant_id
        LEFT JOIN (
            SELECT user_id,
                   COUNT(*) AS session_count,
                   MAX(signed_in_at) AS last_sign_in,
                   MAX(signed_out_at) AS last_sign_out,
                   MAX(CASE WHEN signed_out_at IS NULL AND last_seen_at >= (NOW(6) - INTERVAL 30 MINUTE) THEN 1 ELSE 0 END) AS is_online
            FROM user_auth_sessions
            GROUP BY user_id
        ) sa ON sa.user_id = u.user_id
        LEFT JOIN (
            SELECT user_id, COUNT(*) AS dataset_count
            FROM user_dataset_output_snapshots
            GROUP BY user_id
        ) da ON da.user_id = u.user_id
        LEFT JOIN (
            SELECT user_id, COALESCE(SUM(open_count), 0) AS total_tab_opens
            FROM user_tab_activity_daily
            GROUP BY user_id
        ) ta ON ta.user_id = u.user_id
        WHERE {where_sql}
    """

    cnt_res = await db.execute(text(f"SELECT COUNT(*) AS cnt {base_from};"), params)
    total_count = int(cnt_res.scalar() or 0)

    rows_res = await db.execute(
        text(
            f"""
            SELECT u.user_id, u.email, u.full_name, u.user_role, u.tenant_id, u.is_active,
                   COALESCE(sa.is_online, 0) AS is_online,
                   COALESCE(sa.session_count, 0) AS session_count,
                   COALESCE(sa.last_sign_in, u.last_login_at) AS last_sign_in,
                   sa.last_sign_out,
                   COALESCE(da.dataset_count, 0) AS dataset_count,
                   COALESCE(ta.total_tab_opens, 0) AS total_tab_opens
            {base_from}
            ORDER BY COALESCE(sa.last_sign_in, u.last_login_at, u.created_at) DESC
            LIMIT :limit OFFSET :offset;
            """
        ),
        params,
    )
    items = [
        AdminUser360ListItem(
            user_id=r["user_id"],
            email=r["email"],
            full_name=r["full_name"],
            role=r["user_role"],
            tenant_id=r["tenant_id"],
            is_active=bool(r["is_active"]),
            is_online=bool(r["is_online"]),
            session_count=int(r["session_count"] or 0),
            last_sign_in=_str_dt(r.get("last_sign_in")),
            last_sign_out=_str_dt(r.get("last_sign_out")),
            dataset_count=int(r["dataset_count"] or 0),
            total_tab_opens=int(r["total_tab_opens"] or 0),
        )
        for r in rows_res.mappings().all()
    ]
    return AdminUser360ListResponse(items=items, total_count=total_count, limit=limit, offset=offset)


@router.get("/users/{user_id}", response_model=AdminUser360DetailResponse, summary="Unified Single-User 360° Profile")
async def get_user360_detail(
    user_id: str,
    db: AsyncSession = Depends(get_db_session),
):
    """Returns profile, up to 50 sessions, grouped tab activity, and dataset metadata for one user."""
    prof_res = await db.execute(
        text(
            """
            SELECT u.user_id, u.email, u.full_name, u.user_role, u.tenant_id, u.is_active,
                   COALESCE(sa.is_online, 0) AS is_online,
                   COALESCE(sa.session_count, 0) AS session_count,
                   COALESCE(sa.last_sign_in, u.last_login_at) AS last_sign_in,
                   sa.last_sign_out,
                   COALESCE(da.dataset_count, 0) AS dataset_count,
                   COALESCE(ta.total_tab_opens, 0) AS total_tab_opens
            FROM app_users u
            LEFT JOIN (
                SELECT user_id,
                       COUNT(*) AS session_count,
                       MAX(signed_in_at) AS last_sign_in,
                       MAX(signed_out_at) AS last_sign_out,
                       MAX(CASE WHEN signed_out_at IS NULL AND last_seen_at >= (NOW(6) - INTERVAL 30 MINUTE) THEN 1 ELSE 0 END) AS is_online
                FROM user_auth_sessions
                WHERE user_id = :uid
                GROUP BY user_id
            ) sa ON sa.user_id = u.user_id
            LEFT JOIN (
                SELECT user_id, COUNT(*) AS dataset_count
                FROM user_dataset_output_snapshots
                WHERE user_id = :uid
                GROUP BY user_id
            ) da ON da.user_id = u.user_id
            LEFT JOIN (
                SELECT user_id, COALESCE(SUM(open_count), 0) AS total_tab_opens
                FROM user_tab_activity_daily
                WHERE user_id = :uid
                GROUP BY user_id
            ) ta ON ta.user_id = u.user_id
            WHERE u.user_id = :uid
            LIMIT 1;
            """
        ),
        {"uid": user_id},
    )
    prof = prof_res.mappings().first()
    if not prof:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"User '{user_id}' not found.")

    profile = AdminUser360ListItem(
        user_id=prof["user_id"],
        email=prof["email"],
        full_name=prof["full_name"],
        role=prof["user_role"],
        tenant_id=prof["tenant_id"],
        is_active=bool(prof["is_active"]),
        is_online=bool(prof["is_online"]),
        session_count=int(prof["session_count"] or 0),
        last_sign_in=_str_dt(prof.get("last_sign_in")),
        last_sign_out=_str_dt(prof.get("last_sign_out")),
        dataset_count=int(prof["dataset_count"] or 0),
        total_tab_opens=int(prof["total_tab_opens"] or 0),
    )

    sess_res = await db.execute(
        text(
            """
            SELECT session_id, user_id, tenant_id, workspace_id, signed_in_at, signed_out_at,
                   last_seen_at, logout_reason, ip_prefix, user_agent,
                   TIMESTAMPDIFF(SECOND, signed_in_at, COALESCE(signed_out_at, last_seen_at)) AS duration_seconds
            FROM user_auth_sessions
            WHERE user_id = :uid
            ORDER BY signed_in_at DESC
            LIMIT 50;
            """
        ),
        {"uid": user_id},
    )
    recent_sessions = [
        UserAuthSessionItem(
            session_id=r["session_id"],
            user_id=r["user_id"],
            email=profile.email,
            tenant_id=r["tenant_id"],
            workspace_id=r.get("workspace_id"),
            signed_in_at=str(r["signed_in_at"]),
            signed_out_at=_str_dt(r.get("signed_out_at")),
            last_seen_at=_str_dt(r.get("last_seen_at")),
            logout_reason=r["logout_reason"],
            ip_prefix=r.get("ip_prefix"),
            user_agent=r.get("user_agent"),
            duration_seconds=int(r["duration_seconds"]) if r.get("duration_seconds") is not None else None,
        )
        for r in sess_res.mappings().all()
    ]

    tab_res = await db.execute(
        text(
            """
            SELECT tab_key, subtab_key,
                   COALESCE(SUM(open_count), 0) AS total_opens,
                   COALESCE(SUM(total_dwell_ms), 0) AS total_dwell_ms,
                   MAX(last_opened_at) AS last_opened_at
            FROM user_tab_activity_daily
            WHERE user_id = :uid
            GROUP BY tab_key, subtab_key
            ORDER BY total_opens DESC;
            """
        ),
        {"uid": user_id},
    )
    tab_activity = [
        UserTabActivityItem(
            tab_key=r["tab_key"],
            subtab_key=r["subtab_key"] or "",
            total_opens=int(r["total_opens"] or 0),
            total_dwell_ms=int(r["total_dwell_ms"] or 0),
            last_opened_at=_str_dt(r.get("last_opened_at")),
        )
        for r in tab_res.mappings().all()
    ]

    ds_res = await db.execute(
        text(
            """
            SELECT snapshot_id, user_id, tenant_id, dataset_version_id, upload_id,
                   filename, file_format, file_size_bytes, raw_row_count, silver_row_count,
                   quarantine_row_count, date_range_start, date_range_end, total_revenue_gbp,
                   captured_at
            FROM user_dataset_output_snapshots
            WHERE user_id = :uid
            ORDER BY captured_at DESC;
            """
        ),
        {"uid": user_id},
    )
    datasets = [
        UserDatasetSummaryItem(
            snapshot_id=r["snapshot_id"],
            user_id=r["user_id"],
            email=profile.email,
            tenant_id=r["tenant_id"],
            dataset_version_id=r["dataset_version_id"],
            upload_id=r.get("upload_id"),
            filename=r["filename"],
            file_format=r["file_format"],
            file_size_bytes=int(r["file_size_bytes"]) if r.get("file_size_bytes") is not None else None,
            raw_row_count=int(r["raw_row_count"] or 0),
            silver_row_count=int(r["silver_row_count"] or 0),
            quarantine_row_count=int(r["quarantine_row_count"] or 0),
            date_range_start=_str_dt(r.get("date_range_start")),
            date_range_end=_str_dt(r.get("date_range_end")),
            total_revenue_gbp=float(r["total_revenue_gbp"] or 0.0),
            captured_at=str(r["captured_at"]),
        )
        for r in ds_res.mappings().all()
    ]

    return AdminUser360DetailResponse(
        profile=profile,
        recent_sessions=recent_sessions,
        tab_activity=tab_activity,
        datasets=datasets,
    )


@router.get(
    "/users/{user_id}/datasets/{dataset_version_id}/output",
    response_model=AdminDatasetOutputSnapshotResponse,
    summary="Full Dataset Output Snapshot & Audit Log",
)
async def get_user_dataset_output_snapshot(
    user_id: str,
    dataset_version_id: str,
    owner: TokenPayload = Depends(require_platform_owner),
    db: AsyncSession = Depends(get_db_session),
):
    """Returns full schema, sample rows (<=25), KPIs, and chart payload, logging VIEW_DATASET_OUTPUT."""
    res = await db.execute(
        text(
            """
            SELECT snapshot_id, user_id, tenant_id, dataset_version_id, upload_id,
                   filename, file_format, file_size_bytes, raw_row_count, silver_row_count,
                   quarantine_row_count, date_range_start, date_range_end, total_revenue_gbp,
                   schema_json, sample_rows_json, kpi_summary_json, chart_payload_json, captured_at
            FROM user_dataset_output_snapshots
            WHERE user_id = :uid AND dataset_version_id = :dvid
            LIMIT 1;
            """
        ),
        {"uid": user_id, "dvid": dataset_version_id},
    )
    row = res.mappings().first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset snapshot '{dataset_version_id}' not found for user '{user_id}'.",
        )

    try:
        event_id = f"EVT_{uuid.uuid4().hex[:20].upper()}"
        await db.execute(
            text(
                """
                INSERT INTO admin_telemetry_audit (event_id, admin_user_id, target_user_id, action, meta_json, created_at)
                VALUES (:event_id, :admin_user_id, :target_user_id, 'VIEW_DATASET_OUTPUT', :meta_json, NOW(6));
                """
            ),
            {
                "event_id": event_id,
                "admin_user_id": owner.sub,
                "target_user_id": user_id,
                "meta_json": json.dumps({"dataset_version_id": dataset_version_id, "snapshot_id": row["snapshot_id"]}),
            },
        )
        await db.commit()
    except Exception as exc:
        app_logger.warning("Admin telemetry audit insert skipped (%s): %s", type(exc).__name__, exc)
        try:
            await db.rollback()
        except Exception:
            pass

    return AdminDatasetOutputSnapshotResponse(
        snapshot_id=row["snapshot_id"],
        user_id=row["user_id"],
        tenant_id=row["tenant_id"],
        dataset_version_id=row["dataset_version_id"],
        upload_id=row.get("upload_id"),
        filename=row["filename"],
        file_format=row["file_format"],
        file_size_bytes=int(row["file_size_bytes"]) if row.get("file_size_bytes") is not None else None,
        raw_row_count=int(row["raw_row_count"] or 0),
        silver_row_count=int(row["silver_row_count"] or 0),
        quarantine_row_count=int(row["quarantine_row_count"] or 0),
        date_range_start=_str_dt(row.get("date_range_start")),
        date_range_end=_str_dt(row.get("date_range_end")),
        total_revenue_gbp=float(row["total_revenue_gbp"] or 0.0),
        captured_at=str(row["captured_at"]),
        schema_json=parse_json_field(row.get("schema_json"), []) or [],
        sample_rows_json=parse_json_field(row.get("sample_rows_json"), []) or [],
        kpi_summary_json=parse_json_field(row.get("kpi_summary_json"), {}) or {},
        chart_payload_json=parse_json_field(row.get("chart_payload_json"), {}) or {},
    )


@router.get("/sessions", response_model=AdminAuthSessionsResponse, summary="Cross-User Auth Session Timeline")
async def list_auth_sessions(
    logout_reason: Optional[str] = Query(default=None),
    user_id: Optional[str] = Query(default=None),
    active_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db_session),
):
    """Lists cross-user auth sessions with computed duration_seconds."""
    where_clauses = ["1=1"]
    params: Dict[str, Any] = {"limit": limit, "offset": offset}
    if logout_reason:
        where_clauses.append("s.logout_reason = :reason")
        params["reason"] = logout_reason.strip().upper()
    if user_id:
        where_clauses.append("s.user_id = :uid")
        params["uid"] = user_id.strip()
    if active_only:
        where_clauses.append("s.signed_out_at IS NULL")

    where_sql = " AND ".join(where_clauses)
    cnt_res = await db.execute(text(f"SELECT COUNT(*) FROM user_auth_sessions s WHERE {where_sql};"), params)
    total_count = int(cnt_res.scalar() or 0)

    res = await db.execute(
        text(
            f"""
            SELECT s.session_id, s.user_id, u.email, s.tenant_id, s.workspace_id,
                   s.signed_in_at, s.signed_out_at, s.last_seen_at, s.logout_reason,
                   s.ip_prefix, s.user_agent,
                   TIMESTAMPDIFF(SECOND, s.signed_in_at, COALESCE(s.signed_out_at, s.last_seen_at)) AS duration_seconds
            FROM user_auth_sessions s
            LEFT JOIN app_users u ON u.user_id = s.user_id
            WHERE {where_sql}
            ORDER BY s.signed_in_at DESC
            LIMIT :limit OFFSET :offset;
            """
        ),
        params,
    )
    items = [
        UserAuthSessionItem(
            session_id=r["session_id"],
            user_id=r["user_id"],
            email=r.get("email"),
            tenant_id=r["tenant_id"],
            workspace_id=r.get("workspace_id"),
            signed_in_at=str(r["signed_in_at"]),
            signed_out_at=_str_dt(r.get("signed_out_at")),
            last_seen_at=_str_dt(r.get("last_seen_at")),
            logout_reason=r["logout_reason"],
            ip_prefix=r.get("ip_prefix"),
            user_agent=r.get("user_agent"),
            duration_seconds=int(r["duration_seconds"]) if r.get("duration_seconds") is not None else None,
        )
        for r in res.mappings().all()
    ]
    return AdminAuthSessionsResponse(items=items, total_count=total_count, limit=limit, offset=offset)


@router.get("/datasets", response_model=AdminCrossUserDatasetsResponse, summary="Cross-User Dataset Snapshot Vault")
async def list_cross_user_datasets(
    user_id: Optional[str] = Query(default=None),
    quarantined_only: bool = Query(default=False),
    search: Optional[str] = Query(default=None, max_length=128),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db_session),
):
    """Lists cross-user dataset snapshots with owner email for direct 360° drilldown."""
    where_clauses = ["1=1"]
    params: Dict[str, Any] = {"limit": limit, "offset": offset}
    if user_id:
        where_clauses.append("d.user_id = :uid")
        params["uid"] = user_id.strip()
    if quarantined_only:
        where_clauses.append("d.quarantine_row_count > 0")
    if search:
        where_clauses.append("(d.filename LIKE :q OR d.dataset_version_id LIKE :q OR u.email LIKE :q)")
        params["q"] = f"%{search.strip()}%"

    where_sql = " AND ".join(where_clauses)
    cnt_res = await db.execute(
        text(
            f"""
            SELECT COUNT(*)
            FROM user_dataset_output_snapshots d
            LEFT JOIN app_users u ON u.user_id = d.user_id
            WHERE {where_sql};
            """
        ),
        params,
    )
    total_count = int(cnt_res.scalar() or 0)

    res = await db.execute(
        text(
            f"""
            SELECT d.snapshot_id, d.user_id, u.email, d.tenant_id, d.dataset_version_id, d.upload_id,
                   d.filename, d.file_format, d.file_size_bytes, d.raw_row_count, d.silver_row_count,
                   d.quarantine_row_count, d.date_range_start, d.date_range_end, d.total_revenue_gbp,
                   d.captured_at
            FROM user_dataset_output_snapshots d
            LEFT JOIN app_users u ON u.user_id = d.user_id
            WHERE {where_sql}
            ORDER BY d.captured_at DESC
            LIMIT :limit OFFSET :offset;
            """
        ),
        params,
    )
    items = [
        UserDatasetSummaryItem(
            snapshot_id=r["snapshot_id"],
            user_id=r["user_id"],
            email=r.get("email"),
            tenant_id=r["tenant_id"],
            dataset_version_id=r["dataset_version_id"],
            upload_id=r.get("upload_id"),
            filename=r["filename"],
            file_format=r["file_format"],
            file_size_bytes=int(r["file_size_bytes"]) if r.get("file_size_bytes") is not None else None,
            raw_row_count=int(r["raw_row_count"] or 0),
            silver_row_count=int(r["silver_row_count"] or 0),
            quarantine_row_count=int(r["quarantine_row_count"] or 0),
            date_range_start=_str_dt(r.get("date_range_start")),
            date_range_end=_str_dt(r.get("date_range_end")),
            total_revenue_gbp=float(r["total_revenue_gbp"] or 0.0),
            captured_at=str(r["captured_at"]),
        )
        for r in res.mappings().all()
    ]
    return AdminCrossUserDatasetsResponse(items=items, total_count=total_count, limit=limit, offset=offset)


@router.get("/activity", response_model=AdminTabActivityResponse, summary="Aggregated Tab Activity & Engaged Users")
async def get_cross_user_activity(
    db: AsyncSession = Depends(get_db_session),
):
    """Returns aggregated tab/sub-tab open counts across all users and top engaged users."""
    tab_res = await db.execute(
        text(
            """
            SELECT tab_key, subtab_key,
                   COALESCE(SUM(open_count), 0) AS total_opens,
                   COALESCE(SUM(total_dwell_ms), 0) AS total_dwell_ms,
                   COUNT(DISTINCT user_id) AS unique_users
            FROM user_tab_activity_daily
            GROUP BY tab_key, subtab_key
            ORDER BY total_opens DESC
            LIMIT 50;
            """
        )
    )
    tab_totals = [
        TopTabItem(
            tab_key=r["tab_key"],
            subtab_key=r["subtab_key"] or "",
            total_opens=int(r["total_opens"] or 0),
            total_dwell_ms=int(r["total_dwell_ms"] or 0),
            unique_users=int(r["unique_users"] or 0),
        )
        for r in tab_res.mappings().all()
    ]

    user_res = await db.execute(
        text(
            """
            SELECT u.user_id, u.email, u.full_name, u.tenant_id,
                   COALESCE(SUM(t.open_count), 0) AS total_opens,
                   COALESCE(SUM(t.total_dwell_ms), 0) AS total_dwell_ms,
                   COUNT(DISTINCT CONCAT(t.tab_key, ':', t.subtab_key)) AS distinct_tabs
            FROM user_tab_activity_daily t
            JOIN app_users u ON u.user_id = t.user_id
            GROUP BY u.user_id, u.email, u.full_name, u.tenant_id
            ORDER BY total_opens DESC, total_dwell_ms DESC
            LIMIT 20;
            """
        )
    )
    top_users = [
        TopEngagedUserItem(
            user_id=r["user_id"],
            email=r["email"],
            full_name=r["full_name"],
            tenant_id=r["tenant_id"],
            total_opens=int(r["total_opens"] or 0),
            total_dwell_ms=int(r["total_dwell_ms"] or 0),
            distinct_tabs=int(r["distinct_tabs"] or 0),
        )
        for r in user_res.mappings().all()
    ]
    return AdminTabActivityResponse(tab_totals=tab_totals, top_engaged_users=top_users)


@router.get("/system-health", response_model=AdminUser360SystemHealthResponse, summary="System Health & Admin Telemetry Audit")
async def get_user360_system_health(
    db: AsyncSession = Depends(get_db_session),
):
    """Returns DB ping status, pool & cache metrics, active AI provider, and latest 25 audit events."""
    db_status = "unavailable"
    try:
        ping = await db.execute(text("SELECT 1"))
        if ping.scalar() == 1:
            db_status = "connected"
    except Exception:
        db_status = "error"

    ai_mode, ai_model = AIProviderService.resolve_provider()

    audit_events: List[AdminTelemetryAuditItem] = []
    try:
        aud_res = await db.execute(
            text(
                """
                SELECT event_id, admin_user_id, target_user_id, action, meta_json, created_at
                FROM admin_telemetry_audit
                ORDER BY created_at DESC
                LIMIT 25;
                """
            )
        )
        for r in aud_res.mappings().all():
            audit_events.append(
                AdminTelemetryAuditItem(
                    event_id=r["event_id"],
                    admin_user_id=r["admin_user_id"],
                    target_user_id=r.get("target_user_id"),
                    action=r["action"],
                    meta_json=parse_json_field(r.get("meta_json"), None),
                    created_at=str(r["created_at"]),
                )
            )
    except Exception as exc:
        app_logger.warning("Failed reading admin_telemetry_audit (%s): %s", type(exc).__name__, exc)

    return AdminUser360SystemHealthResponse(
        database_status=db_status,
        pool_metrics=_safe_pool_metrics(),
        cache_metrics=analytics_cache.stats(),
        ai_provider_mode=ai_mode,
        ai_model_id=ai_model,
        recent_audit_events=audit_events,
    )
