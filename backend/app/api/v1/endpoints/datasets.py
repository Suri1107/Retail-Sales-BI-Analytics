"""FastAPI endpoints for Dataset Lifecycle and Dynamic File Ingestion."""

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_active_user, get_tenant_db_session, require_roles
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
from backend.app.services.dataset_service import DatasetService

router = APIRouter()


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


@router.post(
    "/upload",
    response_model=DatasetUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and Register Raw Dataset File",
    dependencies=[Depends(require_roles(["TENANT_ADMIN", "DATA_ENGINEER"]))],
)
async def upload_dataset_file(
    file: UploadFile = File(..., description="Multipart CSV or XLSX dataset file (<50MB)"),
    dataset_id: str = Form(default="ONLINE_RETAIL", description="Dataset domain identifier"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """
    Accepts raw multipart CSV/XLSX, validates file format and size, initializes upload attempt
    via sp_init_upload_attempt, and streams raw records into raw_dataset_uploads.
    """
    return await DatasetService.upload_and_register_file(
        db=db,
        file=file,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        dataset_id=dataset_id,
    )


@router.post(
    "/process",
    response_model=DatasetProcessResponse,
    status_code=status.HTTP_200_OK,
    summary="Process Raw Ingestion through Medallion Pipeline",
    dependencies=[Depends(require_roles(["TENANT_ADMIN", "DATA_ENGINEER"]))],
)
async def process_dataset_pipeline(
    payload: DatasetProcessRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """
    Executes 3-stage Medallion processing:
    1. sp_stage_raw_transactions (Staging with SHA-256 fingerprinting and quarantine identification)
    2. sp_transform_to_work (Conformed domain casting and validation bitmask classification)
    3. sp_validate_and_prepare_manifest (3-stage reconciliation audit and manifest preparation)
    """
    return await DatasetService.process_dataset(
        db=db,
        tenant_id=current_user.tenant_id,
        dataset_id=payload.dataset_id,
        upload_id=payload.upload_id,
        fencing_token=payload.fencing_token,
    )


@router.post(
    "/activate",
    response_model=DatasetActivateResponse,
    status_code=status.HTTP_200_OK,
    summary="Commit to Silver and Atomically Swap Active Pointer",
    dependencies=[Depends(require_roles(["TENANT_ADMIN"]))],
)
async def activate_dataset_version(
    payload: DatasetActivateRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """
    Commits validated work transactions to immutable Silver ledger (sp_commit_work_to_silver)
    and executes atomic swap of active pointer (sp_set_active_dataset_version).
    """
    return await DatasetService.activate_dataset(
        db=db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.sub,
        dataset_id=payload.dataset_id,
        upload_id=payload.upload_id,
        fencing_token=payload.fencing_token,
    )
