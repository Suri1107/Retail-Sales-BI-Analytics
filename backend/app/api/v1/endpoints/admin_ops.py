"""Milestone 21A — Enterprise Admin Operations Endpoints & Public Active Announcements."""

from __future__ import annotations

import asyncio
import time
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.v1.endpoints.admin_access import AdminAccessContext, require_admin_access_actor
from backend.app.core.database import get_db_session
from backend.app.schemas.admin_ops import (
    AdminAlertItem,
    AdminAlertListResponse,
    AdminAnnouncementItem,
    AdminAnnouncementListResponse,
    AdminApiMetricItem,
    AdminApiMetricsListResponse,
    AdminQuotaItem,
    AdminQuotaListResponse,
    AdminUserActionsResponse,
    CreateAdminAlertRequest,
    CreateAnnouncementRequest,
    CreateScheduledDigestRequest,
    DataLineageResponse,
    FailoverSensorsResponse,
    ScheduledDigestItem,
    ScheduledDigestListResponse,
    ScheduledDigestRunResponse,
    ToggleAnnouncementRequest,
    ToggleScheduledDigestRequest,
    UpdateAdminAlertStatusRequest,
    UpdateAdminQuotaRequest,
    UserActionEventItem,
)
from backend.app.services.admin_ops_service import (
    create_alert,
    create_announcement,
    create_digest,
    get_active_announcements,
    get_data_lineage,
    list_alerts,
    list_announcements,
    list_api_metrics,
    list_digests,
    list_quotas,
    list_user_actions,
    run_digest_now,
    toggle_announcement,
    toggle_digest,
    update_alert_status,
    update_quota,
)
from backend.app.services.sensor_service import evaluate_all_sensors

router = APIRouter(dependencies=[Depends(require_admin_access_actor)])
announcements_public_router = APIRouter()

_ANNOUNCEMENTS_TTL_S = 60.0
_announcements_cache: Optional[tuple[float, AdminAnnouncementListResponse]] = None
_announcements_lock = asyncio.Lock()


def _invalidate_announcements_cache() -> None:
    global _announcements_cache
    _announcements_cache = None


@router.get("/alerts", response_model=AdminAlertListResponse, summary="List Admin Operational Alerts")
async def get_admin_alerts(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    severity: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db_session),
):
    rows = await list_alerts(db, status_filter=status_filter, severity_filter=severity, limit=limit)
    return AdminAlertListResponse(items=[AdminAlertItem(**r) for r in rows], total_count=len(rows))


@router.post("/alerts", response_model=AdminAlertItem, status_code=status.HTTP_201_CREATED, summary="Create Admin Alert")
async def post_admin_alert(
    payload: CreateAdminAlertRequest,
    db: AsyncSession = Depends(get_db_session),
):
    created = await create_alert(
        db=db,
        severity=payload.severity,
        category=payload.category,
        title=payload.title,
        message=payload.message,
        user_id=payload.user_id,
        tenant_id=payload.tenant_id,
        dataset_version_id=payload.dataset_version_id,
    )
    if not created:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to persist alert.")
    return AdminAlertItem(**created)


@router.patch("/alerts/{alert_id}", response_model=AdminAlertItem, summary="Update Alert Status")
async def patch_admin_alert(
    alert_id: str,
    payload: UpdateAdminAlertStatusRequest,
    ctx: AdminAccessContext = Depends(require_admin_access_actor),
    db: AsyncSession = Depends(get_db_session),
):
    updated = await update_alert_status(
        db=db,
        alert_id=alert_id,
        new_status=payload.status,
        actor_email=ctx.user.email,
    )
    return AdminAlertItem(**updated)


@router.get("/api-metrics", response_model=AdminApiMetricsListResponse, summary="Hourly API Traffic & Latency Metrics")
async def get_admin_api_metrics(
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db_session),
):
    rows = await list_api_metrics(db, limit=limit)
    return AdminApiMetricsListResponse(items=[AdminApiMetricItem(**r) for r in rows], total_count=len(rows))


@router.get("/user-actions", response_model=AdminUserActionsResponse, summary="List Granular User Action Events")
async def get_admin_user_actions(
    user_id: Optional[str] = Query(default=None),
    action_type: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db_session),
):
    rows = await list_user_actions(db, user_id=user_id, action_type=action_type, limit=limit)
    return AdminUserActionsResponse(items=[UserActionEventItem(**r) for r in rows], total_count=len(rows))


@router.get("/quotas", response_model=AdminQuotaListResponse, summary="List Per-User Workspace Quotas")
async def get_admin_quotas(
    db: AsyncSession = Depends(get_db_session),
):
    rows = await list_quotas(db)
    return AdminQuotaListResponse(items=[AdminQuotaItem(**r) for r in rows], total_count=len(rows))


@router.put("/quotas/{user_id}", response_model=AdminQuotaItem, summary="Update Workspace Quota or Suspension")
async def put_admin_quota(
    user_id: str,
    payload: UpdateAdminQuotaRequest,
    ctx: AdminAccessContext = Depends(require_admin_access_actor),
    db: AsyncSession = Depends(get_db_session),
):
    updated = await update_quota(
        db=db,
        user_id=user_id,
        actor_email=ctx.user.email,
        actor_user_id=ctx.user.sub,
        max_datasets=payload.max_datasets,
        max_storage_mb=payload.max_storage_mb,
        daily_ai_limit=payload.daily_ai_limit,
        is_suspended=payload.is_suspended,
        suspension_reason=payload.suspension_reason,
    )
    return AdminQuotaItem(**updated)


@router.get("/announcements", response_model=AdminAnnouncementListResponse, summary="List All Admin Announcements")
async def get_admin_announcements(
    db: AsyncSession = Depends(get_db_session),
):
    rows = await list_announcements(db)
    return AdminAnnouncementListResponse(items=[AdminAnnouncementItem(**r) for r in rows], total_count=len(rows))


@router.post("/announcements", response_model=AdminAnnouncementItem, status_code=status.HTTP_201_CREATED, summary="Create Announcement")
async def post_admin_announcement(
    payload: CreateAnnouncementRequest,
    ctx: AdminAccessContext = Depends(require_admin_access_actor),
    db: AsyncSession = Depends(get_db_session),
):
    created = await create_announcement(
        db=db,
        actor_email=ctx.user.email,
        title=payload.title,
        body=payload.body,
        level=payload.level,
        is_active=payload.is_active,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
    )
    _invalidate_announcements_cache()
    return AdminAnnouncementItem(**created)


@router.patch("/announcements/{announcement_id}", response_model=AdminAnnouncementItem, summary="Toggle Announcement Active State")
async def patch_admin_announcement(
    announcement_id: str,
    payload: ToggleAnnouncementRequest,
    db: AsyncSession = Depends(get_db_session),
):
    updated = await toggle_announcement(db, announcement_id=announcement_id, is_active=payload.is_active)
    _invalidate_announcements_cache()
    return AdminAnnouncementItem(**updated)


@announcements_public_router.get("/active", response_model=AdminAnnouncementListResponse, summary="List Active Platform Announcements")
async def get_public_active_announcements(
    db: AsyncSession = Depends(get_db_session),
):
    global _announcements_cache
    now = time.monotonic()
    if _announcements_cache is not None and (now - _announcements_cache[0]) < _ANNOUNCEMENTS_TTL_S:
        return _announcements_cache[1]
    async with _announcements_lock:
        now2 = time.monotonic()
        if _announcements_cache is not None and (now2 - _announcements_cache[0]) < _ANNOUNCEMENTS_TTL_S:
            return _announcements_cache[1]
        rows = await get_active_announcements(db)
        resp = AdminAnnouncementListResponse(items=[AdminAnnouncementItem(**r) for r in rows], total_count=len(rows))
        _announcements_cache = (time.monotonic(), resp)
        return resp


@router.get("/digests", response_model=ScheduledDigestListResponse, summary="List Scheduled Report Digests")
async def get_scheduled_digests(
    db: AsyncSession = Depends(get_db_session),
):
    rows = await list_digests(db)
    return ScheduledDigestListResponse(items=[ScheduledDigestItem(**r) for r in rows], total_count=len(rows))


@router.post("/digests", response_model=ScheduledDigestItem, status_code=status.HTTP_201_CREATED, summary="Create Scheduled Digest")
async def post_scheduled_digest(
    payload: CreateScheduledDigestRequest,
    ctx: AdminAccessContext = Depends(require_admin_access_actor),
    db: AsyncSession = Depends(get_db_session),
):
    created = await create_digest(
        db=db,
        owner_user_id=ctx.user.sub,
        tenant_id=ctx.user.tenant_id,
        title=payload.title,
        digest_type=payload.digest_type,
        frequency=payload.frequency,
        file_format=payload.file_format,
        recipient_email=payload.recipient_email,
    )
    return ScheduledDigestItem(**created)


@router.patch("/digests/{digest_id}", response_model=ScheduledDigestItem, summary="Toggle Scheduled Digest Active State")
async def patch_scheduled_digest(
    digest_id: str,
    payload: ToggleScheduledDigestRequest,
    db: AsyncSession = Depends(get_db_session),
):
    updated = await toggle_digest(db, digest_id=digest_id, is_active=payload.is_active)
    return ScheduledDigestItem(**updated)


@router.post("/digests/{digest_id}/run-now", response_model=ScheduledDigestRunResponse, summary="Execute Scheduled Digest Immediately")
async def post_run_scheduled_digest(
    digest_id: str,
    ctx: AdminAccessContext = Depends(require_admin_access_actor),
    db: AsyncSession = Depends(get_db_session),
):
    res = await run_digest_now(db, digest_id=digest_id, actor_user_id=ctx.user.sub)
    return ScheduledDigestRunResponse(
        digest=ScheduledDigestItem(**res["digest"]),
        report_path=res["report_path"],
        bytes_written=res["bytes_written"],
        summary=res["summary"],
    )


@router.get("/lineage", response_model=DataLineageResponse, summary="Live Medallion & Lakehouse Data Lineage Graph")
async def get_admin_data_lineage(
    db: AsyncSession = Depends(get_db_session),
):
    payload = await get_data_lineage(db)
    return DataLineageResponse(**payload)


@router.get("/sensors", response_model=FailoverSensorsResponse, summary="Primary + Backup Failover Health Sensors")
async def get_admin_failover_sensors(
    response: Response,
    simulate_primary_failure: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db_session),
):
    response.headers["Cache-Control"] = "no-store, private"
    payload = await evaluate_all_sensors(db, simulate_primary_failure=simulate_primary_failure)
    return FailoverSensorsResponse(**payload)
