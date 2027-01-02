"""FastAPI endpoints for Dataset Lifecycle, Dynamic File Ingestion, and Archive Recovery."""

from typing import Optional
from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import (
    get_current_active_user,
    get_tenant_db_session,
    require_workspace_owner_or_roles,
)
from backend.app.core.cache import invalidate_tenant_caches
from backend.app.core.security import TokenPayload
from backend.app.schemas.dataset import (
    ActiveVersionResponse,
    DatasetActivateRequest,
    DatasetActivateResponse,
    DatasetProcessRequest,
    DatasetProcessResponse,
    DatasetUploadResponse,
    ManifestListResponse,
)
from backend.app.schemas.persistence import DatasetHistoryResponse
from backend.app.services.dataset_service import DatasetService
from backend.app.services.handwriting_ocr_service import extract_handwritten_dataset
from backend.app.services.telemetry_service import capture_dataset_snapshot_from_db
from backend.app.services.admin_ops_service import (
    create_alert,
    enforce_workspace_quota,
    record_user_action,
)

router = APIRouter()


async def _ensure_tenant_context(db: AsyncSession, tenant_id: str) -> None:
    """Re-applies MySQL session tenant context on the active connection before governed SP calls."""
    await db.execute(text("CALL sp_set_app_tenant_context(:tid);"), {"tid": tenant_id})


@router.get("/active", response_model=ActiveVersionResponse, summary="Get Active Dataset Version Pointer")
async def get_active_dataset_version(
    dataset_id: str = "ONLINE_RETAIL",
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Returns current active dataset version pointer routing analytical views."""
    return await DatasetService.get_active_version(db, current_user.tenant_id, dataset_id)


@router.get("/manifests", response_model=ManifestListResponse, summary="List Dataset Audit Manifests")
async def list_dataset_manifests(
    dataset_id: str = "ONLINE_RETAIL",
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Lists historical upload attempts and manifest reconciliation audits."""
    return await DatasetService.list_manifests(db, current_user.tenant_id, dataset_id)


@router.get("/history", response_model=DatasetHistoryResponse, summary="List Dataset Upload & Archive History")
async def list_dataset_upload_history(
    dataset_id: Optional[str] = None,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Lists full upload registry, manifest status, and archived file metadata."""
    return await DatasetService.list_upload_history(db, current_user.tenant_id, dataset_id)


@router.get(
    "/archive/{upload_id}/download",
    dependencies=[Depends(require_workspace_owner_or_roles(["ADMIN", "TENANT_ADMIN", "AUDITOR", "DATA_ENGINEER"]))],
    summary="Download Archived Original Dataset File",
)
async def download_archived_dataset_file(
    upload_id: str,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Recovers and downloads the original archived CSV/XLSX source file for the tenant."""
    file_path, orig_name = await DatasetService.resolve_archived_file(db, current_user.tenant_id, upload_id)
    return FileResponse(path=file_path, filename=orig_name)


@router.post(
    "/extract-handwritten",
    status_code=status.HTTP_200_OK,
    summary="Extract Editable Retail Rows from Handwritten Scan",
    dependencies=[Depends(require_workspace_owner_or_roles(["ADMIN", "TENANT_ADMIN", "DATA_ENGINEER", "OPERATOR"]))],
)
async def extract_handwritten_scan(
    response: Response,
    file: UploadFile = File(..., description="Handwritten ledger/receipt image (PNG, JPEG, WEBP <= 10MB)"),
    current_user: TokenPayload = Depends(get_current_active_user),
):
    """Runs local 2-tier OCR + manual template fallback with zero external API calls."""
    response.headers["Cache-Control"] = "no-store, private"
    _ = current_user
    return await extract_handwritten_dataset(file)


@router.post(
    "/upload",
    response_model=DatasetUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and Register Raw Dataset File",
    dependencies=[Depends(require_workspace_owner_or_roles(["ADMIN", "TENANT_ADMIN", "DATA_ENGINEER", "OPERATOR"]))],
)
async def upload_dataset_file(
    file: UploadFile = File(..., description="Multipart CSV or XLSX dataset file (<50MB)"),
    dataset_id: str = Form(default="ONLINE_RETAIL", description="Dataset domain identifier"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """
    Validates multipart CSV/XLSX, archives original file under storage/uploads/,
    initializes fencing token, and inserts raw lines into raw_dataset_uploads.
    """
    await enforce_workspace_quota(
        db,
        user_id=current_user.sub,
        tenant_id=current_user.tenant_id,
        check_upload=True,
        incoming_file_bytes=getattr(file, "size", 0) or 0,
    )
    await _ensure_tenant_context(db, current_user.tenant_id)
    res = await DatasetService.upload_and_register_file(
        db=db,
        file=file,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        dataset_id=dataset_id,
        user_role=current_user.role,
    )
    try:
        await record_user_action(
            db,
            user_id=current_user.sub,
            tenant_id=current_user.tenant_id,
            action_type="DATASET_UPLOAD",
            target_ref=f"{res.dataset_id}:{res.upload_id}",
        )
        await capture_dataset_snapshot_from_db(
            db=db,
            user_id=current_user.sub,
            tenant_id=current_user.tenant_id,
            dataset_id=res.dataset_id,
            upload_id=res.upload_id,
            fencing_token=res.fencing_token,
            fallback_counts={"raw_row_count": getattr(res, "raw_rows_inserted", 0)},
        )
        await db.commit()
    except Exception:
        await db.rollback()
    return res


@router.post(
    "/process",
    response_model=DatasetProcessResponse,
    status_code=status.HTTP_200_OK,
    summary="Process Raw Ingestion through Medallion Pipeline",
    dependencies=[Depends(require_workspace_owner_or_roles(["ADMIN", "TENANT_ADMIN", "DATA_ENGINEER", "OPERATOR"]))],
)
async def process_dataset_pipeline(
    payload: DatasetProcessRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Executes 3-stage Medallion staging, work transformation, and reconciliation."""
    await _ensure_tenant_context(db, current_user.tenant_id)
    res = await DatasetService.process_dataset(
        db=db,
        tenant_id=current_user.tenant_id,
        dataset_id=payload.dataset_id,
        upload_id=payload.upload_id,
        fencing_token=payload.fencing_token,
        user_id=current_user.sub,
        user_role=current_user.role,
    )
    try:
        staged = int(getattr(res, "staged_record_count", 0) or 0)
        quarantined = int(getattr(res, "quarantine_record_count", 0) or 0)
        if staged > 0 and (quarantined / staged) > 0.05:
            pct = (quarantined / staged) * 100.0
            await create_alert(
                db=db,
                severity="WARNING",
                category="DATA_QUALITY",
                title=f"High Quarantine Ratio ({pct:.1f}%)",
                message=f"Dataset {payload.dataset_id}:{payload.upload_id} quarantined {quarantined}/{staged} rows.",
                user_id=current_user.sub,
                tenant_id=current_user.tenant_id,
                dataset_version_id=f"{payload.dataset_id}:{payload.upload_id}:{payload.fencing_token}",
            )
        await capture_dataset_snapshot_from_db(
            db=db,
            user_id=current_user.sub,
            tenant_id=current_user.tenant_id,
            dataset_id=payload.dataset_id,
            upload_id=payload.upload_id,
            fencing_token=payload.fencing_token,
            fallback_counts={
                "raw_row_count": staged,
                "silver_row_count": int(getattr(res, "valid_work_record_count", 0) or 0),
                "quarantine_row_count": quarantined,
            },
        )
        await db.commit()
    except Exception:
        await db.rollback()
    return res


@router.post(
    "/activate",
    response_model=DatasetActivateResponse,
    status_code=status.HTTP_200_OK,
    summary="Commit to Silver and Atomically Swap Active Pointer",
    dependencies=[Depends(require_workspace_owner_or_roles(["ADMIN", "TENANT_ADMIN"]))],
)
async def activate_dataset_version(
    payload: DatasetActivateRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Commits validated work transactions to immutable Silver and swaps active pointer."""
    await _ensure_tenant_context(db, current_user.tenant_id)
    res = await DatasetService.activate_dataset(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        dataset_id=payload.dataset_id,
        upload_id=payload.upload_id,
        fencing_token=payload.fencing_token,
        user_role=current_user.role,
    )
    try:
        await record_user_action(
            db,
            user_id=current_user.sub,
            tenant_id=current_user.tenant_id,
            action_type="DATASET_ACTIVATE",
            target_ref=f"{payload.dataset_id}:{payload.upload_id}:{payload.fencing_token}",
        )
        await capture_dataset_snapshot_from_db(
            db=db,
            user_id=current_user.sub,
            tenant_id=current_user.tenant_id,
            dataset_id=payload.dataset_id,
            upload_id=payload.upload_id,
            fencing_token=payload.fencing_token,
            fallback_counts={
                "silver_row_count": getattr(res, "silver_records_committed", 0),
            },
        )
        await db.commit()
    except Exception:
        await db.rollback()
    invalidate_tenant_caches(current_user.tenant_id)
    return res
