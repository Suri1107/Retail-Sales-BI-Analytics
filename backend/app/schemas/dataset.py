"""Pydantic schemas for Dataset Lifecycle and Dynamic Ingestion endpoints."""

from typing import List, Optional
from pydantic import BaseModel, Field


class DatasetUploadResponse(BaseModel):
    """Result of raw dataset file upload and registration."""
    upload_id: str = Field(..., description="Unique upload attempt identifier")
    dataset_id: str = Field(..., description="Target dataset domain identifier")
    fencing_token: int = Field(..., description="Monotonically increasing concurrency fencing token")
    file_name: str = Field(..., description="Source file name")
    file_size_bytes: int = Field(..., description="Uploaded file size in bytes")
    rows_staged_raw: int = Field(..., description="Physical line count inserted into raw_dataset_uploads")
    status: str = Field(default="INITIALIZING", description="Upload attempt registration status")
    message: str = Field(..., description="Human-readable status summary")


class DatasetProcessRequest(BaseModel):
    """Payload to trigger staging, work transformation, and manifest preparation."""
    dataset_id: str = Field(default="ONLINE_RETAIL", min_length=1, description="Dataset identifier")
    upload_id: str = Field(..., min_length=1, description="Upload attempt identifier")
    fencing_token: int = Field(..., description="Current fencing token")


class DatasetProcessResponse(BaseModel):
    """Result of Medallion pipeline staging and 3-stage validation audit."""
    tenant_id: str
    dataset_id: str
    upload_id: str
    fencing_token: int
    status: str
    staged_record_count: int
    valid_work_record_count: int
    quarantine_record_count: int
    stage1_reconciled: bool
    stage2_reconciled: bool
    stage3_reconciled: bool
    reconciliation_notes: Optional[str] = None


class DatasetActivateRequest(BaseModel):
    """Payload to commit validated work records to Silver and atomically swap active pointer."""
    dataset_id: str = Field(default="ONLINE_RETAIL", min_length=1, description="Dataset identifier")
    upload_id: str = Field(..., min_length=1, description="Upload attempt identifier")
    fencing_token: int = Field(..., description="Current fencing token")


class DatasetActivateResponse(BaseModel):
    """Confirmation of atomic dataset version activation."""
    tenant_id: str
    dataset_id: str
    active_upload_id: str
    active_fencing_token: int
    activated_by_user: str
    activated_at: str
    status: str = "ACTIVE"
    message: str = "Dataset version successfully activated. Gold analytical views now route to this upload."


class ManifestItem(BaseModel):
    """Audit manifest entry representing a dataset upload attempt."""
    tenant_id: str
    dataset_id: str
    upload_id: str
    fencing_token: int
    status: str
    staged_record_count: int
    valid_work_record_count: int
    quarantine_record_count: int
    prepared_at: Optional[str] = None
    activated_at: Optional[str] = None


class ManifestListResponse(BaseModel):
    items: List[ManifestItem]
    total_count: int


class ActiveVersionResponse(BaseModel):
    """Current active dataset version pointer routing analytical queries."""
    tenant_id: str
    dataset_id: str
    active_upload_id: str
    active_fencing_token: int
    activated_by_user: str
    activated_at: str
