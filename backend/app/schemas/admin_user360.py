"""Milestone 20C — Pydantic v2 schemas for Read-Only Admin User 360° APIs."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class TopTabItem(BaseModel):
    tab_key: str
    subtab_key: str = ""
    total_opens: int = 0
    total_dwell_ms: int = 0
    unique_users: int = 0


class RecentTelemetryEventItem(BaseModel):
    event_type: str  # SIGN_IN | DATASET_CAPTURE
    user_id: str
    email: Optional[str] = None
    tenant_id: str
    summary: str
    occurred_at: str


class AdminUser360OverviewResponse(BaseModel):
    total_users: int = 0
    online_users: int = 0
    active_sessions: int = 0
    total_datasets: int = 0
    total_raw_rows: int = 0
    total_silver_rows: int = 0
    total_quarantined_rows: int = 0
    total_tab_opens: int = 0
    top_tabs: List[TopTabItem] = Field(default_factory=list)
    recent_events: List[RecentTelemetryEventItem] = Field(default_factory=list)


class AdminUser360ListItem(BaseModel):
    user_id: str
    email: str
    full_name: str
    role: str
    tenant_id: str
    is_active: bool = True
    is_online: bool = False
    session_count: int = 0
    last_sign_in: Optional[str] = None
    last_sign_out: Optional[str] = None
    dataset_count: int = 0
    total_tab_opens: int = 0


class AdminUser360ListResponse(BaseModel):
    items: List[AdminUser360ListItem] = Field(default_factory=list)
    total_count: int = 0
    limit: int = 50
    offset: int = 0


class UserAuthSessionItem(BaseModel):
    session_id: str
    user_id: str
    email: Optional[str] = None
    tenant_id: str
    workspace_id: Optional[str] = None
    signed_in_at: str
    signed_out_at: Optional[str] = None
    last_seen_at: Optional[str] = None
    logout_reason: str = "UNKNOWN"
    ip_prefix: Optional[str] = None
    user_agent: Optional[str] = None
    duration_seconds: Optional[int] = None


class UserTabActivityItem(BaseModel):
    tab_key: str
    subtab_key: str = ""
    total_opens: int = 0
    total_dwell_ms: int = 0
    last_opened_at: Optional[str] = None


class UserDatasetSummaryItem(BaseModel):
    snapshot_id: str
    user_id: str
    email: Optional[str] = None
    tenant_id: str
    dataset_version_id: str
    upload_id: Optional[str] = None
    filename: str
    file_format: str
    file_size_bytes: Optional[int] = None
    raw_row_count: int = 0
    silver_row_count: int = 0
    quarantine_row_count: int = 0
    date_range_start: Optional[str] = None
    date_range_end: Optional[str] = None
    total_revenue_gbp: float = 0.0
    captured_at: str


class AdminUser360DetailResponse(BaseModel):
    profile: AdminUser360ListItem
    recent_sessions: List[UserAuthSessionItem] = Field(default_factory=list)
    tab_activity: List[UserTabActivityItem] = Field(default_factory=list)
    datasets: List[UserDatasetSummaryItem] = Field(default_factory=list)


class AdminDatasetOutputSnapshotResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    snapshot_id: str
    user_id: str
    tenant_id: str
    dataset_version_id: str
    upload_id: Optional[str] = None
    filename: str
    file_format: str
    file_size_bytes: Optional[int] = None
    raw_row_count: int = 0
    silver_row_count: int = 0
    quarantine_row_count: int = 0
    date_range_start: Optional[str] = None
    date_range_end: Optional[str] = None
    total_revenue_gbp: float = 0.0
    captured_at: str
    dataset_schema_json: List[Dict[str, Any]] = Field(default_factory=list, alias="schema_json")
    sample_rows_json: List[Dict[str, Any]] = Field(default_factory=list)
    kpi_summary_json: Dict[str, Any] = Field(default_factory=dict)
    chart_payload_json: Dict[str, Any] = Field(default_factory=dict)


class AdminAuthSessionsResponse(BaseModel):
    items: List[UserAuthSessionItem] = Field(default_factory=list)
    total_count: int = 0
    limit: int = 50
    offset: int = 0


class AdminCrossUserDatasetsResponse(BaseModel):
    items: List[UserDatasetSummaryItem] = Field(default_factory=list)
    total_count: int = 0
    limit: int = 50
    offset: int = 0


class TopEngagedUserItem(BaseModel):
    user_id: str
    email: str
    full_name: str
    tenant_id: str
    total_opens: int = 0
    total_dwell_ms: int = 0
    distinct_tabs: int = 0


class AdminTabActivityResponse(BaseModel):
    tab_totals: List[TopTabItem] = Field(default_factory=list)
    top_engaged_users: List[TopEngagedUserItem] = Field(default_factory=list)


class AdminTelemetryAuditItem(BaseModel):
    event_id: str
    admin_user_id: str
    target_user_id: Optional[str] = None
    action: str
    meta_json: Optional[Dict[str, Any]] = None
    created_at: str


class AdminUser360SystemHealthResponse(BaseModel):
    database_status: str
    pool_metrics: Dict[str, int] = Field(default_factory=dict)
    cache_metrics: Dict[str, int] = Field(default_factory=dict)
    ai_provider_mode: str
    ai_model_id: Optional[str] = None
    recent_audit_events: List[AdminTelemetryAuditItem] = Field(default_factory=list)
