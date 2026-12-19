"""Pydantic schemas for Milestone 17: Private Appsmith Administration Dashboard (Read-Only)."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class StorageAreaStats(BaseModel):
    area: str
    file_count: int
    total_bytes: int
    total_mb: float


class PlatformStatsSummary(BaseModel):
    total_tenants: int
    active_tenants: int
    private_workspaces: int
    total_users: int
    active_users: int
    total_logins: int
    failed_logins: int
    total_activity_logs: int
    total_uploads: int
    active_uploads: int
    quarantined_rows_total: int
    total_reports: int
    total_ml_models: int
    active_ml_models: int
    total_ml_predictions: int
    total_ai_events: int


class DatabaseHealthSummary(BaseModel):
    status: str
    database_name: str
    pool_size: int
    checked_in: int
    checked_out: int
    overflow: int


class AdminOverviewResponse(BaseModel):
    refreshed_at: str
    stats: PlatformStatsSummary
    database: DatabaseHealthSummary
    storage: List[StorageAreaStats]
    role_breakdown: Dict[str, int]
    upload_status_breakdown: Dict[str, int]
    growth_series: List[Dict[str, Any]] = []


class AdminUserItem(BaseModel):
    user_id: str
    tenant_id: str
    tenant_name: Optional[str] = None
    email: str
    full_name: str
    user_role: str
    is_active: bool
    created_at: str
    last_login_at: Optional[str] = None


class AdminUsersPageResponse(BaseModel):
    items: List[AdminUserItem]
    total_count: int
    page: int
    page_size: int


class AdminLoginHistoryPageResponse(BaseModel):
    items: List[Dict[str, Any]]
    total_count: int
    page: int
    page_size: int


class AdminActivityPageResponse(BaseModel):
    items: List[Dict[str, Any]]
    total_count: int
    page: int
    page_size: int


class AdminUploadItem(BaseModel):
    upload_id: str
    tenant_id: str
    dataset_id: str
    fencing_token: int
    file_name: Optional[str] = None
    file_size_bytes: Optional[int] = None
    upload_source_type: str
    status: Optional[str] = None
    staged_record_count: int
    valid_work_record_count: int
    quarantine_record_count: int
    column_count: Optional[int] = None
    archive_available: bool
    file_sha256: Optional[str] = None
    uploaded_by_user: Optional[str] = None
    created_at: Optional[str] = None
    activated_at: Optional[str] = None


class AdminUploadsPageResponse(BaseModel):
    items: List[AdminUploadItem]
    total_count: int
    page: int
    page_size: int


class AdminDatasetPreviewResponse(BaseModel):
    upload_id: str
    tenant_id: str
    file_name: str
    column_count: int
    columns: List[str]
    schema_fields: List[Dict[str, str]] = []
    preview_rows: List[Dict[str, Any]]
    sampled_row_count: int


class AdminAnalyticsSnapshotResponse(BaseModel):
    refreshed_at: str
    tenant_id: str = "TENANT_DEFAULT"
    base_currency: str = "GBP"
    available_tenants: List[Dict[str, Any]] = []
    dataset_lineage: Optional[Dict[str, Any]] = None
    overview: Dict[str, Any]
    monthly_trends: List[Dict[str, Any]]
    top_countries: List[Dict[str, Any]]
    top_products: List[Dict[str, Any]]


class AdminSystemHealthResponse(BaseModel):
    refreshed_at: str
    database: DatabaseHealthSummary
    storage: List[StorageAreaStats]
    api_metrics: Dict[str, Any]


class AdminReportsPageResponse(BaseModel):
    items: List[Dict[str, Any]]
    total_count: int
    page: int
    page_size: int


class AdminMLAndAIPageResponse(BaseModel):
    refreshed_at: str
    models: List[Dict[str, Any]]
    predictions: List[Dict[str, Any]]
    predictions_total: int
    ai_workflows: List[Dict[str, Any]]
    ai_workflows_total: int
    page: int
    page_size: int
