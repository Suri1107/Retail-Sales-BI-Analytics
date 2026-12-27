import { apiClient } from '../services/api';

// -----------------------------------------------------------------------------
// Admin User 360° Telemetry Types (Milestone 20C/20E)
// -----------------------------------------------------------------------------

export interface TopTabItem {
  tab_key: string;
  subtab_key: string;
  total_opens: number;
  total_dwell_ms: number;
  unique_users: number;
}

export interface RecentTelemetryEventItem {
  event_type: 'SIGN_IN' | 'DATASET_CAPTURE' | string;
  user_id: string;
  email: string | null;
  tenant_id: string;
  summary: string;
  occurred_at: string;
}

export interface AdminUser360OverviewResponse {
  total_users: number;
  online_users: number;
  active_sessions: number;
  total_datasets: number;
  total_raw_rows: number;
  total_silver_rows: number;
  total_quarantined_rows: number;
  total_tab_opens: number;
  top_tabs: TopTabItem[];
  recent_events: RecentTelemetryEventItem[];
}

export interface AdminUser360ListItem {
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  tenant_id: string;
  is_active: boolean;
  is_online: boolean;
  session_count: number;
  last_sign_in: string | null;
  last_sign_out: string | null;
  dataset_count: number;
  total_tab_opens: number;
}

export interface AdminUser360ListResponse {
  items: AdminUser360ListItem[];
  total_count: number;
  limit: number;
  offset: number;
}

export interface UserAuthSessionItem {
  session_id: string;
  user_id: string;
  email: string | null;
  tenant_id: string;
  workspace_id: string | null;
  signed_in_at: string;
  signed_out_at: string | null;
  last_seen_at: string | null;
  logout_reason: 'MANUAL' | 'EXPIRED' | 'REVOKED' | 'UNKNOWN' | string;
  ip_prefix: string | null;
  user_agent: string | null;
  duration_seconds: number | null;
}

export interface UserTabActivityItem {
  tab_key: string;
  subtab_key: string;
  total_opens: number;
  total_dwell_ms: number;
  last_opened_at: string | null;
}

export interface UserDatasetSummaryItem {
  snapshot_id: string;
  user_id: string;
  email: string | null;
  tenant_id: string;
  dataset_version_id: string;
  upload_id: string | null;
  filename: string;
  file_format: string;
  file_size_bytes: number | null;
  raw_row_count: number;
  silver_row_count: number;
  quarantine_row_count: number;
  date_range_start: string | null;
  date_range_end: string | null;
  total_revenue_gbp: number;
  captured_at: string;
}

export interface AdminUser360DetailResponse {
  profile: AdminUser360ListItem;
  recent_sessions: UserAuthSessionItem[];
  tab_activity: UserTabActivityItem[];
  datasets: UserDatasetSummaryItem[];
}

export interface AdminDatasetOutputSnapshotResponse {
  snapshot_id: string;
  user_id: string;
  tenant_id: string;
  dataset_version_id: string;
  upload_id: string | null;
  filename: string;
  file_format: string;
  file_size_bytes: number | null;
  raw_row_count: number;
  silver_row_count: number;
  quarantine_row_count: number;
  date_range_start: string | null;
  date_range_end: string | null;
  total_revenue_gbp: number;
  captured_at: string;
  schema_json: Array<{ column: string; type: string }>;
  sample_rows_json: Array<Record<string, unknown>>;
  kpi_summary_json: Record<string, unknown>;
  chart_payload_json: {
    monthly_revenue_series?: Array<{ label: string; net_revenue: number; orders: number }>;
    [key: string]: unknown;
  };
}

export interface AdminAuthSessionsResponse {
  items: UserAuthSessionItem[];
  total_count: number;
  limit: number;
  offset: number;
}

export interface AdminCrossUserDatasetsResponse {
  items: UserDatasetSummaryItem[];
  total_count: number;
  limit: number;
  offset: number;
}

export interface TopEngagedUserItem {
  user_id: string;
  email: string;
  full_name: string;
  tenant_id: string;
  total_opens: number;
  total_dwell_ms: number;
  distinct_tabs: number;
}

export interface AdminTabActivityResponse {
  tab_totals: TopTabItem[];
  top_engaged_users: TopEngagedUserItem[];
}

export interface AdminTelemetryAuditItem {
  event_id: string;
  admin_user_id: string;
  target_user_id: string | null;
  action: string;
  meta_json: Record<string, unknown> | null;
  created_at: string;
}

export interface AdminUser360SystemHealthResponse {
  database_status: string;
  pool_metrics: Record<string, number>;
  cache_metrics: Record<string, number>;
  ai_provider_mode: string;
  ai_model_id: string | null;
  recent_audit_events: AdminTelemetryAuditItem[];
}

// -----------------------------------------------------------------------------
// Admin Access Grants Types (Milestone 20D)
// -----------------------------------------------------------------------------

export type AdminGrantDurationTier = '1_WEEK' | '4_WEEKS' | '6_WEEKS' | 'PERMANENT';

export interface AdminAccessMeResponse {
  email: string;
  is_root_admin: boolean;
  access_type: 'ROOT' | 'PERMANENT' | 'TEMPORARY' | string;
  can_revoke_permanent: boolean;
}

export interface AdminGrantItem {
  grant_id: string;
  email: string;
  duration_tier: AdminGrantDurationTier | string;
  granted_by_email: string;
  granted_at: string;
  expires_at: string | null;
  revoked_at: string | null;
  revoked_by_email: string | null;
  status: string;
  effective_status: 'ACTIVE' | 'EXPIRED' | 'REVOKED' | string;
  notes: string | null;
}

export interface AdminGrantListResponse {
  items: AdminGrantItem[];
  total_count: number;
}

export interface CreateAdminGrantRequest {
  email: string;
  duration_tier: AdminGrantDurationTier;
  notes?: string;
}

// -----------------------------------------------------------------------------
// API Functions
// -----------------------------------------------------------------------------

export const adminUser360Api = {
  async getOverview(): Promise<AdminUser360OverviewResponse> {
    const res = await apiClient.get<AdminUser360OverviewResponse>('/admin/user360/overview');
    return res.data;
  },

  async listUsers(params?: {
    search?: string;
    region?: string;
    online_only?: boolean;
    limit?: number;
    offset?: number;
  }): Promise<AdminUser360ListResponse> {
    const res = await apiClient.get<AdminUser360ListResponse>('/admin/user360/users', { params });
    return res.data;
  },

  async getUserDetail(userId: string): Promise<AdminUser360DetailResponse> {
    const res = await apiClient.get<AdminUser360DetailResponse>(
      `/admin/user360/users/${encodeURIComponent(userId)}`
    );
    return res.data;
  },

  async getUserDatasetOutput(
    userId: string,
    datasetVersionId: string
  ): Promise<AdminDatasetOutputSnapshotResponse> {
    const res = await apiClient.get<AdminDatasetOutputSnapshotResponse>(
      `/admin/user360/users/${encodeURIComponent(userId)}/datasets/${encodeURIComponent(datasetVersionId)}/output`
    );
    return res.data;
  },

  async listSessions(params?: {
    logout_reason?: string;
    user_id?: string;
    active_only?: boolean;
    limit?: number;
    offset?: number;
  }): Promise<AdminAuthSessionsResponse> {
    const res = await apiClient.get<AdminAuthSessionsResponse>('/admin/user360/sessions', { params });
    return res.data;
  },

  async listDatasets(params?: {
    user_id?: string;
    quarantined_only?: boolean;
    search?: string;
    limit?: number;
    offset?: number;
  }): Promise<AdminCrossUserDatasetsResponse> {
    const res = await apiClient.get<AdminCrossUserDatasetsResponse>('/admin/user360/datasets', { params });
    return res.data;
  },

  async getActivity(): Promise<AdminTabActivityResponse> {
    const res = await apiClient.get<AdminTabActivityResponse>('/admin/user360/activity');
    return res.data;
  },

  async getSystemHealth(): Promise<AdminUser360SystemHealthResponse> {
    const res = await apiClient.get<AdminUser360SystemHealthResponse>('/admin/user360/system-health');
    return res.data;
  },
};

export const adminAccessApi = {
  async getMe(): Promise<AdminAccessMeResponse> {
    const res = await apiClient.get<AdminAccessMeResponse>('/admin/access/me');
    return res.data;
  },

  async listGrants(status?: string): Promise<AdminGrantListResponse> {
    const res = await apiClient.get<AdminGrantListResponse>('/admin/access/grants', {
      params: status ? { status } : undefined,
    });
    return res.data;
  },

  async createGrant(payload: CreateAdminGrantRequest): Promise<AdminGrantItem> {
    const res = await apiClient.post<AdminGrantItem>('/admin/access/grants', payload);
    return res.data;
  },

  async revokeGrant(grantId: string): Promise<AdminGrantItem> {
    const res = await apiClient.post<AdminGrantItem>(
      `/admin/access/grants/${encodeURIComponent(grantId)}/revoke`
    );
    return res.data;
  },
};
