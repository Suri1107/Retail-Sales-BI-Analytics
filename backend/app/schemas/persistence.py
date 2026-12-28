"""Pydantic schemas for Milestone 11 Complete Data Persistence Architecture."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator


# ==============================================================================
# 1. User Management, Login History, Activity Audit, Preferences & Settings
# ==============================================================================
class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=12)
    full_name: str = Field(..., min_length=2, max_length=255)
    role: Literal["ADMIN", "ANALYST", "AUDITOR", "OPERATOR"] = "ANALYST"


class PublicSignupRequest(BaseModel):
    """Self-service registration schema with explicit safe role enforcement."""
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=2, max_length=255)
    email: EmailStr
    password: str = Field(..., min_length=12, max_length=128)
    confirm_password: str = Field(..., min_length=12, max_length=128)
    tenant_id: Optional[str] = Field(default=None, max_length=64)
    requested_role: Optional[Literal["ADMIN", "OPERATOR", "ANALYST", "AUDITOR"]] = None

    @model_validator(mode="after")
    def verify_passwords_match(self) -> "PublicSignupRequest":
        if not self.full_name.strip() or len(self.full_name.strip()) < 2:
            raise ValueError("Full name must contain at least 2 non-whitespace characters.")
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm password do not match.")
        return self


class UserSummaryItem(BaseModel):
    user_id: str
    tenant_id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: str
    last_login_at: Optional[str] = None


class UserListResponse(BaseModel):
    items: List[UserSummaryItem]
    total_count: int


class TenantDirectoryItem(BaseModel):
    tenant_id: str
    tenant_name: str
    region: Optional[str] = None
    is_active: bool = True


class TenantDirectoryResponse(BaseModel):
    items: List[TenantDirectoryItem]
    total_count: int


class UserRoleUpdateRequest(BaseModel):
    role: Optional[Literal["ADMIN", "ANALYST", "AUDITOR", "OPERATOR"]] = None
    is_active: Optional[bool] = None


class LoginHistoryItem(BaseModel):
    login_id: int
    tenant_id: str
    user_id: Optional[str] = None
    email: str
    login_status: str
    failure_reason: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    logged_at: str


class LoginHistoryResponse(BaseModel):
    items: List[LoginHistoryItem]
    total_count: int


class ActivityLogItem(BaseModel):
    activity_id: int
    tenant_id: str
    user_id: str
    user_role: str
    action_type: str
    resource_type: str
    resource_id: Optional[str] = None
    details_json: Optional[Dict[str, Any]] = None
    ip_address: Optional[str] = None
    created_at: str


class ActivityLogResponse(BaseModel):
    items: List[ActivityLogItem]
    total_count: int


class UserPreferencesRequest(BaseModel):
    default_tab: str = Field(default="overview", max_length=64)
    default_date_range: str = Field(default="LAST_30_DAYS", max_length=64)
    default_sort_by: str = Field(default="net_revenue", max_length=64)
    filters_json: Dict[str, Any] = Field(default_factory=dict)
    ui_settings_json: Dict[str, Any] = Field(default_factory=dict)


class UserPreferencesResponse(UserPreferencesRequest):
    tenant_id: str
    user_id: str
    updated_at: Optional[str] = None


class TenantSettingsRequest(BaseModel):
    default_currency: str = Field(default="GBP", min_length=3, max_length=16)
    timezone: str = Field(default="UTC", max_length=64)
    retention_days: int = Field(default=365, ge=30, le=3650)
    max_upload_mb: int = Field(default=50, ge=1, le=200)
    settings_json: Dict[str, Any] = Field(default_factory=dict)


class TenantSettingsResponse(TenantSettingsRequest):
    tenant_id: str
    updated_by_user: Optional[str] = None
    updated_at: Optional[str] = None


# ==============================================================================
# 2. Dataset Archive & History
# ==============================================================================
class DatasetHistoryItem(BaseModel):
    tenant_id: str
    dataset_id: str
    upload_id: str
    fencing_token: int
    upload_source_type: str
    source_file_name: Optional[str] = None
    source_file_size_bytes: Optional[int] = None
    status: Optional[str] = None
    staged_record_count: int = 0
    valid_work_record_count: int = 0
    quarantine_record_count: int = 0
    archive_available: bool = False
    file_sha256: Optional[str] = None
    uploaded_by_user: Optional[str] = None
    created_at: Optional[str] = None
    activated_at: Optional[str] = None


class DatasetHistoryResponse(BaseModel):
    items: List[DatasetHistoryItem]
    total_count: int


# ==============================================================================
# 3. Saved Analytics Configurations & Generated Reports
# ==============================================================================
class SavedAnalyticsConfigCreate(BaseModel):
    config_name: str = Field(..., min_length=1, max_length=128)
    section_tab: str = Field(..., min_length=1, max_length=64)
    filters_json: Dict[str, Any] = Field(default_factory=dict)
    is_shared: bool = False


class SavedAnalyticsConfigItem(BaseModel):
    config_id: int
    tenant_id: str
    user_id: str
    config_name: str
    section_tab: str
    filters_json: Dict[str, Any]
    is_shared: bool
    created_at: str
    updated_at: str


class SavedAnalyticsConfigListResponse(BaseModel):
    items: List[SavedAnalyticsConfigItem]
    total_count: int


class GenerateReportRequest(BaseModel):
    report_type: Literal[
        "FINANCIAL_STATEMENT",
        "AUDIT_LINEAGE",
        "DATA_QUALITY_SUMMARY",
        "EXECUTIVE_OVERVIEW",
    ] = "FINANCIAL_STATEMENT"
    report_title: Optional[str] = Field(default=None, max_length=255)
    dataset_id: str = Field(default="ONLINE_RETAIL", max_length=64)
    parameters_json: Dict[str, Any] = Field(default_factory=dict)


class GeneratedReportItem(BaseModel):
    report_id: str
    tenant_id: str
    dataset_id: str
    active_upload_id: Optional[str] = None
    active_fencing_token: Optional[int] = None
    generated_by_user: str
    report_type: str
    report_title: str
    parameters_json: Optional[Dict[str, Any]] = None
    snapshot_metrics_json: Dict[str, Any]
    file_sha256: Optional[str] = None
    download_available: bool = False
    generated_at: str


class GeneratedReportListResponse(BaseModel):
    items: List[GeneratedReportItem]
    total_count: int


# ==============================================================================
# 4. ML Model Registry, Training & Prediction History
# ==============================================================================
MLModelName = Literal[
    "CUSTOMER_SEGMENTATION",
    "SALES_FORECAST",
    "PURCHASE_PROPENSITY",
    "PRODUCT_RECOMMENDATION",
]


class MLModelRegistryItem(BaseModel):
    model_version_id: str
    tenant_id: str
    model_name: str
    version_tag: str
    algorithm: str
    is_heuristic: bool
    artifact_relative_path: Optional[str] = None
    artifact_sha256: Optional[str] = None
    training_dataset_upload_id: Optional[str] = None
    training_fencing_token: Optional[int] = None
    hyperparameters_json: Optional[Dict[str, Any]] = None
    evaluation_metrics_json: Optional[Dict[str, Any]] = None
    training_notes: Optional[str] = None
    training_status: str
    is_active: bool
    trained_by_user: str
    trained_at: str


class MLModelRegistryListResponse(BaseModel):
    items: List[MLModelRegistryItem]
    total_count: int


class MLTrainRequest(BaseModel):
    model_name: MLModelName
    version_tag: Optional[str] = Field(default=None, max_length=64)
    activate: bool = False
    random_seed: int = 42
    n_clusters: int = Field(default=5, ge=3, le=8)
    candidate_algorithm: Optional[str] = Field(default=None, max_length=64)


class MLTrainResponse(BaseModel):
    model: MLModelRegistryItem
    message: str


class MLPredictionHistoryItem(BaseModel):
    prediction_id: str
    tenant_id: str
    model_version_id: str
    model_name: Optional[str] = None
    version_tag: Optional[str] = None
    is_heuristic: Optional[bool] = None
    requested_by_user: str
    prediction_type: str
    input_params_json: Optional[Dict[str, Any]] = None
    output_summary_json: Dict[str, Any]
    latency_ms: Optional[float] = None
    dataset_upload_id: Optional[str] = None
    dataset_fencing_token: Optional[int] = None
    created_at: str


class MLPredictionHistoryResponse(BaseModel):
    items: List[MLPredictionHistoryItem]
    total_count: int
