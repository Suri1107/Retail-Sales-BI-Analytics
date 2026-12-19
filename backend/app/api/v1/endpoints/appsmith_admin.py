"""Read-only Private Appsmith Administration API Endpoints (Platform Owner Exclusive)."""

from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import require_platform_owner
from backend.app.core.database import get_db_session
from backend.app.core.security import TokenPayload
from backend.app.schemas.appsmith_admin import (
    AdminActivityPageResponse,
    AdminAnalyticsSnapshotResponse,
    AdminDatasetPreviewResponse,
    AdminLoginHistoryPageResponse,
    AdminMLAndAIPageResponse,
    AdminOverviewResponse,
    AdminReportsPageResponse,
    AdminSystemHealthResponse,
    AdminUploadsPageResponse,
    AdminUsersPageResponse,
)
from backend.app.services.appsmith_admin_service import AppsmithAdminService
from backend.app.services.audit_service import record_activity

router = APIRouter(dependencies=[Depends(require_platform_owner)])


@router.get("/overview", response_model=AdminOverviewResponse, summary="Platform Statistics, DB Health & Storage Usage")
async def get_admin_overview(
    owner: TokenPayload = Depends(require_platform_owner),
    db: AsyncSession = Depends(get_db_session),
):
    try:
        await record_activity(
            db, owner.tenant_id, owner.sub, "PLATFORM_OWNER",
            action_type="ADMIN_CONSOLE_VIEW", resource_type="PLATFORM_OVERVIEW", resource_id="overview",
        )
        await db.commit()
    except Exception:
        await db.rollback()
    return await AppsmithAdminService.get_overview(db)


@router.get("/health", response_model=AdminSystemHealthResponse, summary="System Health, API Latency & Error Telemetry")
async def get_admin_system_health(
    db: AsyncSession = Depends(get_db_session),
):
    return await AppsmithAdminService.get_system_health(db)


@router.get("/users", response_model=AdminUsersPageResponse, summary="List Registered Platform Users (Sanitized)")
async def get_admin_users(
    q: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    tenant_id: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
):
    return await AppsmithAdminService.list_users(db, q, role, tenant_id, is_active, page, page_size)


@router.get("/login-history", response_model=AdminLoginHistoryPageResponse, summary="List Platform Login History")
async def get_admin_login_history(
    q: Optional[str] = Query(default=None),
    login_status: Optional[str] = Query(default=None),
    tenant_id: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
):
    return await AppsmithAdminService.list_login_history(db, q, login_status, tenant_id, page, page_size)


@router.get("/activity", response_model=AdminActivityPageResponse, summary="List Platform Activity Audit Logs")
async def get_admin_activity_logs(
    q: Optional[str] = Query(default=None),
    action_type: Optional[str] = Query(default=None),
    tenant_id: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
):
    return await AppsmithAdminService.list_activity_logs(db, q, action_type, tenant_id, page, page_size)


@router.get("/uploads", response_model=AdminUploadsPageResponse, summary="List Uploaded Datasets & Processing Status")
async def get_admin_uploads(
    q: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    tenant_id: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
):
    return await AppsmithAdminService.list_uploads(db, q, status, tenant_id, page, page_size)


@router.get("/uploads/{upload_id}/preview", response_model=AdminDatasetPreviewResponse, summary="Authorized Archived Dataset Preview")
async def preview_admin_upload(
    upload_id: str,
    limit: int = Query(default=20, ge=1, le=50),
    db: AsyncSession = Depends(get_db_session),
):
    return await AppsmithAdminService.preview_upload(db, upload_id, limit=limit)


@router.get("/analytics", response_model=AdminAnalyticsSnapshotResponse, summary="Authorized Platform Gold Analytics & Charts")
async def get_admin_analytics_snapshot(
    tenant_id: str = Query(default="TENANT_DEFAULT"),
    db: AsyncSession = Depends(get_db_session),
):
    return await AppsmithAdminService.get_analytics_snapshot(db, target_tenant_id=tenant_id)


@router.get("/reports", response_model=AdminReportsPageResponse, summary="List Saved Analytical Reports")
async def get_admin_reports(
    q: Optional[str] = Query(default=None),
    report_type: Optional[str] = Query(default=None),
    tenant_id: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
):
    return await AppsmithAdminService.list_reports(db, q, report_type, tenant_id, page, page_size)


@router.get("/ml", response_model=AdminMLAndAIPageResponse, summary="List ML Models, Prediction History & AI Workflows")
async def get_admin_ml_and_ai(
    q: Optional[str] = Query(default=None),
    tenant_id: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db_session),
):
    return await AppsmithAdminService.list_ml_and_ai(db, q, tenant_id, page, page_size)
