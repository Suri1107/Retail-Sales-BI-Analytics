"""Milestone 21A — Pydantic v2 schemas for Enterprise Admin Operations."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field


AlertSeverity = Literal["INFO", "WARNING", "CRITICAL"]
AlertCategory = Literal["SECURITY", "DATA_QUALITY", "INGESTION", "PERFORMANCE", "AI_ML", "QUOTA"]
AlertStatus = Literal["OPEN", "ACKNOWLEDGED", "RESOLVED"]
UserActionType = Literal[
    "EXPORT_CSV",
    "EXPORT_XLSX",
    "EXPORT_PDF",
    "AI_QUERY",
    "ML_PREDICT",
    "DATASET_UPLOAD",
    "DATASET_ACTIVATE",
    "DATASET_DELETE",
    "FILTER_APPLY",
]
AnnouncementLevel = Literal["INFO", "WARNING", "MAINTENANCE"]


class CreateAdminAlertRequest(BaseModel):
    severity: AlertSeverity = "WARNING"
    category: AlertCategory = "PERFORMANCE"
    title: str = Field(..., min_length=1, max_length=160)
    message: str = Field(..., min_length=1)
    user_id: Optional[str] = Field(default=None, max_length=64)
    tenant_id: Optional[str] = Field(default=None, max_length=64)
    dataset_version_id: Optional[str] = Field(default=None, max_length=64)


class UpdateAdminAlertStatusRequest(BaseModel):
    status: AlertStatus


class AdminAlertItem(BaseModel):
    alert_id: str
    severity: str
    category: str
    title: str
    message: str
    user_id: Optional[str] = None
    tenant_id: Optional[str] = None
    dataset_version_id: Optional[str] = None
    status: str
    resolved_by_email: Optional[str] = None
    created_at: str
    resolved_at: Optional[str] = None


class AdminAlertListResponse(BaseModel):
    items: List[AdminAlertItem] = Field(default_factory=list)
    total_count: int = 0


class AdminApiMetricItem(BaseModel):
    metric_hour: str
    method: str
    route_pattern: str
    request_count: int = 0
    error_4xx_count: int = 0
    error_5xx_count: int = 0
    total_latency_ms: int = 0
    avg_latency_ms: float = 0.0
    max_latency_ms: int = 0


class AdminApiMetricsListResponse(BaseModel):
    items: List[AdminApiMetricItem] = Field(default_factory=list)
    total_count: int = 0


class UserActionEventItem(BaseModel):
    event_id: str
    user_id: str
    email: Optional[str] = None
    tenant_id: str
    action_type: str
    target_ref: Optional[str] = None
    meta_json: Optional[Dict[str, Any]] = None
    created_at: str


class AdminUserActionsResponse(BaseModel):
    items: List[UserActionEventItem] = Field(default_factory=list)
    total_count: int = 0


class AdminQuotaItem(BaseModel):
    user_id: str
    email: Optional[str] = None
    tenant_id: str
    max_datasets: int = 25
    max_storage_mb: int = 500
    used_storage_mb: float = 0.0
    daily_ai_limit: int = 100
    is_suspended: bool = False
    suspension_reason: Optional[str] = None
    updated_by_email: Optional[str] = None
    updated_at: Optional[str] = None


class AdminQuotaListResponse(BaseModel):
    items: List[AdminQuotaItem] = Field(default_factory=list)
    total_count: int = 0


class UpdateAdminQuotaRequest(BaseModel):
    max_datasets: int = Field(default=25, ge=1, le=10000)
    max_storage_mb: int = Field(default=500, ge=10, le=1000000)
    daily_ai_limit: int = Field(default=100, ge=1, le=100000)
    is_suspended: bool = False
    suspension_reason: Optional[str] = Field(default=None, max_length=255)


class CreateAnnouncementRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    body: str = Field(..., min_length=1)
    level: AnnouncementLevel = "INFO"
    is_active: bool = True
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None


class ToggleAnnouncementRequest(BaseModel):
    is_active: bool


class AdminAnnouncementItem(BaseModel):
    announcement_id: str
    title: str
    body: str
    level: str
    is_active: bool = True
    starts_at: Optional[str] = None
    ends_at: Optional[str] = None
    created_by_email: str
    created_at: str


class AdminAnnouncementListResponse(BaseModel):
    items: List[AdminAnnouncementItem] = Field(default_factory=list)
    total_count: int = 0


DigestType = Literal["EXECUTIVE_BI", "ADMIN_OPS"]
DigestFrequency = Literal["DAILY", "WEEKLY", "MONTHLY"]
DigestFormat = Literal["PDF", "XLSX", "CSV"]


class CreateScheduledDigestRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    digest_type: DigestType = "ADMIN_OPS"
    frequency: DigestFrequency = "WEEKLY"
    file_format: DigestFormat = "CSV"
    recipient_email: EmailStr


class ToggleScheduledDigestRequest(BaseModel):
    is_active: bool


class ScheduledDigestItem(BaseModel):
    digest_id: str
    owner_user_id: str
    tenant_id: str
    title: str
    digest_type: str
    frequency: str
    file_format: str
    recipient_email: str
    is_active: bool = True
    last_run_at: Optional[str] = None
    next_run_at: Optional[str] = None
    created_at: str


class ScheduledDigestListResponse(BaseModel):
    items: List[ScheduledDigestItem] = Field(default_factory=list)
    total_count: int = 0


class ScheduledDigestRunResponse(BaseModel):
    digest: ScheduledDigestItem
    report_path: str
    bytes_written: int
    summary: Dict[str, Any] = Field(default_factory=dict)


class DataLineageNode(BaseModel):
    id: str
    title: str
    column: int
    status: Literal["HEALTHY", "WARNING", "READY"] = "HEALTHY"
    metric_label: str
    secondary_metric: str = ""
    row_count: Optional[int] = None
    tables_views: List[str] = Field(default_factory=list)
    description: str
    adr_ref: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DataLineageEdge(BaseModel):
    source: str
    target: str
    label: str = ""


class DataLineageResponse(BaseModel):
    nodes: List[DataLineageNode] = Field(default_factory=list)
    edges: List[DataLineageEdge] = Field(default_factory=list)
    generated_at: str


class FailoverSensorItem(BaseModel):
    sensor_id: str
    name: str
    status: Literal["HEALTHY", "WARNING", "CRITICAL", "DEGRADED"] = "HEALTHY"
    active_source: Literal["PRIMARY", "BACKUP", "NONE"] = "PRIMARY"
    primary_ok: bool = True
    backup_ok: bool = False
    failover_reason: Optional[str] = None
    value: Optional[float] = None
    unit: str
    threshold: float
    checked_at: str
    primary_label: str
    backup_label: str


class FailoverSensorsResponse(BaseModel):
    sensors: List[FailoverSensorItem] = Field(default_factory=list)
    checked_at: str
