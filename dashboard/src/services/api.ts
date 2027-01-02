import axios from 'axios';
import {
  TokenResponse,
  User,
  PublicSignupRequest,
  TenantDirectoryResponse,
  SalesOverview,
  DailySalesResponse,
  MonthlySalesResponse,
  ProductPerformanceResponse,
  CustomerRFMResponse,
  CountryPerformanceResponse,
  CancellationChurnResponse,
  DataQualityResponse,
  DatasetUploadResponse,
  DatasetProcessResponse,
  DatasetActivateResponse,
  ManifestListResponse,
  ActiveVersionResponse,
  ProductAffinityResponse,
  DataQualityExceptionResponse,
  CustomerSegmentationResponse,
  SalesForecastResponse,
  PurchasePredictionResponse,
  ProductRecommendationResponse,
  UserRegisterRequest,
  UserSummaryItem,
  UserListResponse,
  LoginHistoryResponse,
  ActivityLogResponse,
  UserPreferences,
  TenantSettings,
  DatasetHistoryResponse,
  SavedAnalyticsConfigItem,
  SavedAnalyticsConfigListResponse,
  GeneratedReportItem,
  GeneratedReportListResponse,
  MLModelRegistryItem,
  MLModelRegistryListResponse,
  MLTrainRequest,
  MLTrainResponse,
  MLPredictionHistoryResponse,
  AgentAskResponse,
  AnomalyDetectionResponse,
  AnomalyInvestigationResponse,
  AIProviderStatusResponse,
  AIRecommendationsResponse,
  AgentWorkflowRunResponse,
  AgentHistoryResponse,
  ConversationTurn,
  FXRatesResponse,
  AdminMFAStatusResponse,
} from '../types';

const API_BASE_URL = (import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE_URL || '/api/v1';

// Client-side tenant-scoped TTL cache + in-flight request deduplication (<50ms tab switches)
const CLIENT_CACHE_TTL_MS = 120_000;
const clientResponseCache = new Map<string, { expiresAt: number; data: any }>();
const clientInflight = new Map<string, Promise<any>>();

export function clearClientAnalyticsCache(): void {
  clientResponseCache.clear();
  clientInflight.clear();
}

async function cachedGet<T>(cacheKey: string, fetcher: () => Promise<T>): Promise<T> {
  const tenant = localStorage.getItem('retail_bi_tenant') || 'TENANT_DEFAULT';
  const scopedKey = `${tenant}::${cacheKey}`;
  const hit = clientResponseCache.get(scopedKey);
  if (hit && Date.now() < hit.expiresAt) {
    return hit.data as T;
  }
  const existing = clientInflight.get(scopedKey);
  if (existing) {
    return existing as Promise<T>;
  }
  const req = fetcher()
    .then((data) => {
      clientResponseCache.set(scopedKey, { expiresAt: Date.now() + CLIENT_CACHE_TTL_MS, data });
      return data;
    })
    .finally(() => {
      clientInflight.delete(scopedKey);
    });
  clientInflight.set(scopedKey, req);
  return req;
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000, // 120 seconds default to allow unoptimized baseline Gold views
  headers: {
    'Content-Type': 'application/json',
  },
});

// Attach JWT access token to requests
apiClient.interceptors.request.use((config) => {
  const token = localStorage.getItem('retail_bi_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  const tenantId = localStorage.getItem('retail_bi_tenant');
  if (tenantId) {
    config.headers['X-Tenant-ID'] = tenantId;
  }
  return config;
});

// Response interceptor for unauthorized responses
apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response && error.response.status === 401) {
      localStorage.removeItem('retail_bi_token');
      localStorage.removeItem('retail_bi_user');
      window.dispatchEvent(new Event('auth:unauthorized'));
    }
    return Promise.reject(error);
  }
);

export interface HandwrittenExtractedRow {
  InvoiceNo: string;
  StockCode: string;
  Description: string;
  Quantity: number;
  InvoiceDate: string;
  UnitPrice: number;
  CustomerID: string;
  Country: string;
  confidence?: 'HIGH' | 'MEDIUM' | 'LOW';
}

export interface HandwrittenExtractResponse {
  engine: 'LOCAL_OCR' | 'MANUAL_TEMPLATE';
  ocr_available: boolean;
  warning_message?: string | null;
  raw_text: string;
  row_count: number;
  rows: HandwrittenExtractedRow[];
}

export const apiService = {
  // Auth
  async login(
    credentials: FormData | URLSearchParams | { username: string; password: string; expected_role?: string }
  ): Promise<TokenResponse> {
    let payload: URLSearchParams;
    if (credentials instanceof URLSearchParams) {
      payload = credentials;
    } else if (credentials instanceof FormData) {
      payload = new URLSearchParams();
      credentials.forEach((value, key) => payload.append(key, value.toString()));
    } else {
      payload = new URLSearchParams();
      payload.append('username', credentials.username);
      payload.append('password', credentials.password);
      if ('expected_role' in credentials && credentials.expected_role) {
        payload.append('expected_role', credentials.expected_role);
      }
    }

    const response = await apiClient.post<TokenResponse>('/auth/login', payload.toString(), {
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded',
      },
    });
    return response.data;
  },

  async getCurrentUser(): Promise<User> {
    const response = await apiClient.get<User>('/auth/me');
    return response.data;
  },

  async signup(payload: PublicSignupRequest): Promise<UserSummaryItem> {
    const response = await apiClient.post<UserSummaryItem>('/auth/signup', payload);
    return response.data;
  },

  async getAdminMfaStatus(): Promise<AdminMFAStatusResponse> {
    const response = await apiClient.get<AdminMFAStatusResponse>('/auth/admin/mfa-status');
    return response.data;
  },

  async adminLogin(payload: { email: string; password: string; mfa_code?: string }): Promise<TokenResponse> {
    const response = await apiClient.post<TokenResponse>('/auth/admin/login', payload);
    return response.data;
  },

  async getActiveTenants(): Promise<TenantDirectoryResponse> {
    const response = await apiClient.get<TenantDirectoryResponse>('/auth/tenants');
    return response.data;
  },

  // Analytics Endpoints (deduplicated + client-cached per tenant)
  async getOverview(filters?: {
    start_date?: string;
    end_date?: string;
    country?: string;
    stock_code?: string;
  }): Promise<SalesOverview> {
    const key = `analytics/overview:${filters?.start_date || ''}:${filters?.end_date || ''}:${filters?.country || ''}:${filters?.stock_code || ''}`;
    return cachedGet(key, async () => {
      const params: Record<string, string> = {};
      if (filters?.start_date) params.start_date = filters.start_date;
      if (filters?.end_date) params.end_date = filters.end_date;
      if (filters?.country) params.country = filters.country;
      if (filters?.stock_code) params.stock_code = filters.stock_code;
      const response = await apiClient.get<SalesOverview>('/analytics/overview', { params });
      return response.data;
    });
  },

  async exportExecutiveReport(params: {
    format: 'csv' | 'xlsx' | 'pdf';
    start_date?: string;
    end_date?: string;
    country?: string;
    stock_code?: string;
    currency_code: string;
    exchange_rate: number;
  }): Promise<{ blob: Blob; filename: string }> {
    const response = await apiClient.get('/analytics/export', {
      params,
      responseType: 'blob',
      timeout: 60000,
    });
    const cd = response.headers['content-disposition'] || '';
    const match = /filename="?([^"]+)"?/i.exec(cd);
    const filename = match?.[1] || `retail_bi_executive.${params.format}`;
    return { blob: response.data as Blob, filename };
  },

  async getDailyTrends(startDate?: string, endDate?: string, limit: number = 60): Promise<DailySalesResponse> {
    return cachedGet(`analytics/daily:${startDate || ''}:${endDate || ''}:${limit}`, async () => {
      const params: Record<string, any> = { limit };
      if (startDate) params.start_date = startDate;
      if (endDate) params.end_date = endDate;
      const response = await apiClient.get<DailySalesResponse>('/analytics/daily', { params });
      return response.data;
    });
  },

  async getMonthlyTrends(limit: number = 36): Promise<MonthlySalesResponse> {
    return cachedGet(`analytics/monthly:${limit}`, async () => {
      const response = await apiClient.get<MonthlySalesResponse>('/analytics/monthly', {
        params: { limit },
      });
      return response.data;
    });
  },

  async getProducts(
    limit: number = 50,
    sortBy: 'net_revenue' | 'total_quantity_sold' | 'average_selling_price' = 'net_revenue'
  ): Promise<ProductPerformanceResponse> {
    return cachedGet(`analytics/products:${limit}:${sortBy}`, async () => {
      const response = await apiClient.get<ProductPerformanceResponse>('/analytics/products', {
        params: { limit, sort_by: sortBy },
      });
      return response.data;
    });
  },

  async getCustomers(limit: number = 100, repeatOnly: boolean = false): Promise<CustomerRFMResponse> {
    return cachedGet(`analytics/customers:${limit}:${repeatOnly}`, async () => {
      const response = await apiClient.get<CustomerRFMResponse>('/analytics/customers', {
        params: { limit, repeat_only: repeatOnly },
      });
      return response.data;
    });
  },

  async getCountries(limit: number = 50): Promise<CountryPerformanceResponse> {
    return cachedGet(`analytics/countries:${limit}`, async () => {
      const response = await apiClient.get<CountryPerformanceResponse>('/analytics/countries', {
        params: { limit },
      });
      return response.data;
    });
  },

  async getCancellations(limit: number = 50): Promise<CancellationChurnResponse> {
    return cachedGet(`analytics/cancellations:${limit}`, async () => {
      const response = await apiClient.get<CancellationChurnResponse>('/analytics/cancellations', {
        params: { limit },
      });
      return response.data;
    });
  },

  async getDataQuality(datasetId?: string): Promise<DataQualityResponse> {
    return cachedGet(`analytics/data-quality:${datasetId || ''}`, async () => {
      const params: Record<string, any> = {};
      if (datasetId) params.dataset_id = datasetId;
      const response = await apiClient.get<DataQualityResponse>('/analytics/data-quality', {
        params,
      });
      return response.data;
    });
  },

  // Dataset Lifecycle Endpoints (Phase 1)
  async getActiveDataset(datasetId: string = 'ONLINE_RETAIL'): Promise<ActiveVersionResponse> {
    const response = await apiClient.get<ActiveVersionResponse>('/datasets/active', {
      params: { dataset_id: datasetId },
    });
    return response.data;
  },

  async getManifests(datasetId: string = 'ONLINE_RETAIL'): Promise<ManifestListResponse> {
    const response = await apiClient.get<ManifestListResponse>('/datasets/manifests', {
      params: { dataset_id: datasetId },
    });
    return response.data;
  },

  async uploadDataset(
    file: File,
    datasetId: string = 'ONLINE_RETAIL',
    onProgress?: (percentCompleted: number) => void
  ): Promise<DatasetUploadResponse> {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('dataset_id', datasetId);

    const response = await apiClient.post<DatasetUploadResponse>('/datasets/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
      onUploadProgress: (progressEvent) => {
        if (progressEvent.total && onProgress) {
          const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total);
          onProgress(percent);
        }
      },
    });
    return response.data;
  },

  async extractHandwrittenDataset(file: File): Promise<HandwrittenExtractResponse> {
    const formData = new FormData();
    formData.append('file', file);
    const response = await apiClient.post<HandwrittenExtractResponse>(
      '/datasets/extract-handwritten',
      formData,
      {
        headers: {
          'Content-Type': 'multipart/form-data',
        },
      }
    );
    return response.data;
  },

  async processDataset(
    uploadId: string,
    fencingToken: number,
    datasetId: string = 'ONLINE_RETAIL'
  ): Promise<DatasetProcessResponse> {
    const response = await apiClient.post<DatasetProcessResponse>(
      '/datasets/process',
      {
        upload_id: uploadId,
        fencing_token: fencingToken,
        dataset_id: datasetId,
      },
      { timeout: 600000 }
    );
    return response.data;
  },

  async activateDataset(
    uploadId: string,
    fencingToken: number,
    datasetId: string = 'ONLINE_RETAIL'
  ): Promise<DatasetActivateResponse> {
    const response = await apiClient.post<DatasetActivateResponse>(
      '/datasets/activate',
      {
        upload_id: uploadId,
        fencing_token: fencingToken,
        dataset_id: datasetId,
      },
      { timeout: 600000 } // Allow large dataset Gold summary rebuilds without HTTP timeout
    );
    clearClientAnalyticsCache();
    return response.data;
  },

  // Analytics Endpoints: Affinity & Quarantined Exceptions (Phase 3)
  async getAffinity(limit: number = 20, offset: number = 0): Promise<ProductAffinityResponse> {
    const response = await apiClient.get<ProductAffinityResponse>('/analytics/affinity', {
      params: { limit, offset },
      timeout: 30000,
    });
    return response.data;
  },

  async getExceptions(limit: number = 50): Promise<DataQualityExceptionResponse> {
    const response = await apiClient.get<DataQualityExceptionResponse>('/analytics/exceptions', {
      params: { limit },
    });
    return response.data;
  },

  // Machine Learning Readiness Endpoints (Phase 2, tenant-cached)
  async getSegmentation(limit: number = 50): Promise<CustomerSegmentationResponse> {
    return cachedGet(`ml/segmentation:${limit}`, async () => {
      const response = await apiClient.get<CustomerSegmentationResponse>('/ml/segmentation', {
        params: { limit },
      });
      return response.data;
    });
  },

  async getForecast(horizonDays: number = 30): Promise<SalesForecastResponse> {
    return cachedGet(`ml/forecast:${horizonDays}`, async () => {
      const response = await apiClient.get<SalesForecastResponse>('/ml/forecast', {
        params: { horizon_days: horizonDays },
      });
      return response.data;
    });
  },

  async getPurchasePrediction(customerId: number): Promise<PurchasePredictionResponse> {
    const response = await apiClient.post<PurchasePredictionResponse>('/ml/purchase-prediction', {
      customer_id: customerId,
    });
    return response.data;
  },

  async getRecommendations(
    stockCode?: string,
    customerId?: number,
    topN: number = 5
  ): Promise<ProductRecommendationResponse> {
    return cachedGet(`ml/recommendations:${stockCode || ''}:${customerId || ''}:${topN}`, async () => {
      const params: Record<string, any> = { top_n: topN };
      if (stockCode) params.stock_code = stockCode;
      if (customerId) params.customer_id = customerId;

      const response = await apiClient.get<ProductRecommendationResponse>('/ml/recommendations', {
        params,
      });
      return response.data;
    });
  },

  // Milestone 11 Persistence Endpoints: User, Activity, Preferences, Settings
  async registerUser(payload: UserRegisterRequest): Promise<UserSummaryItem> {
    const response = await apiClient.post<UserSummaryItem>('/auth/register', payload);
    return response.data;
  },

  async getUsers(): Promise<UserListResponse> {
    const response = await apiClient.get<UserListResponse>('/auth/users');
    return response.data;
  },

  async updateUser(userId: string, payload: { role?: string; is_active?: boolean }): Promise<UserSummaryItem> {
    const response = await apiClient.patch<UserSummaryItem>(`/auth/users/${userId}`, payload);
    return response.data;
  },

  async getLoginHistory(limit: number = 50): Promise<LoginHistoryResponse> {
    const response = await apiClient.get<LoginHistoryResponse>('/auth/login-history', { params: { limit } });
    return response.data;
  },

  async getActivityLogs(limit: number = 50, actionType?: string): Promise<ActivityLogResponse> {
    const params: Record<string, any> = { limit };
    if (actionType) params.action_type = actionType;
    const response = await apiClient.get<ActivityLogResponse>('/auth/activity', { params });
    return response.data;
  },

  async getUserPreferences(): Promise<UserPreferences> {
    const response = await apiClient.get<UserPreferences>('/auth/preferences');
    return response.data;
  },

  async saveUserPreferences(payload: UserPreferences): Promise<UserPreferences> {
    const response = await apiClient.put<UserPreferences>('/auth/preferences', payload);
    return response.data;
  },

  async getTenantSettings(): Promise<TenantSettings> {
    const response = await apiClient.get<TenantSettings>('/auth/tenant-settings');
    return response.data;
  },

  async updateTenantSettings(payload: TenantSettings): Promise<TenantSettings> {
    const response = await apiClient.put<TenantSettings>('/auth/tenant-settings', payload);
    return response.data;
  },

  // Milestone 11 Persistence Endpoints: Dataset Upload & Archive Recovery
  async getDatasetHistory(datasetId?: string): Promise<DatasetHistoryResponse> {
    const params: Record<string, any> = {};
    if (datasetId) params.dataset_id = datasetId;
    const response = await apiClient.get<DatasetHistoryResponse>('/datasets/history', { params });
    return response.data;
  },

  async downloadArchivedDataset(uploadId: string, filename: string): Promise<void> {
    const response = await apiClient.get(`/datasets/archive/${encodeURIComponent(uploadId)}/download`, {
      responseType: 'blob',
    });
    const url = window.URL.createObjectURL(new Blob([response.data]));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', filename || `${uploadId}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(url);
  },

  // Milestone 11 Persistence Endpoints: Saved Configs & Generated Reports
  async getSavedConfigs(sectionTab?: string): Promise<SavedAnalyticsConfigListResponse> {
    const params: Record<string, any> = {};
    if (sectionTab) params.section_tab = sectionTab;
    const response = await apiClient.get<SavedAnalyticsConfigListResponse>('/analytics/configs', { params });
    return response.data;
  },

  async saveConfig(payload: {
    config_name: string;
    section_tab: string;
    filters_json: Record<string, any>;
    is_shared?: boolean;
  }): Promise<SavedAnalyticsConfigItem> {
    const response = await apiClient.post<SavedAnalyticsConfigItem>('/analytics/configs', payload);
    return response.data;
  },

  async deleteConfig(configId: number): Promise<void> {
    await apiClient.delete(`/analytics/configs/${configId}`);
  },

  async generateReport(payload: {
    report_type: 'FINANCIAL_STATEMENT' | 'AUDIT_LINEAGE' | 'DATA_QUALITY_SUMMARY' | 'EXECUTIVE_OVERVIEW';
    report_title?: string;
    dataset_id?: string;
    parameters_json?: Record<string, any>;
  }): Promise<GeneratedReportItem> {
    const response = await apiClient.post<GeneratedReportItem>('/analytics/reports/generate', payload);
    return response.data;
  },

  async getGeneratedReports(limit: number = 50): Promise<GeneratedReportListResponse> {
    const response = await apiClient.get<GeneratedReportListResponse>('/analytics/reports', { params: { limit } });
    return response.data;
  },

  async downloadReport(reportId: string): Promise<void> {
    const response = await apiClient.get(`/analytics/reports/${encodeURIComponent(reportId)}/download`, {
      responseType: 'blob',
    });
    const url = window.URL.createObjectURL(new Blob([response.data], { type: 'text/csv' }));
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `${reportId}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    window.URL.revokeObjectURL(url);
  },

  // Milestone 11 Persistence Endpoints: ML Registry, Training & Prediction History
  async getMLModels(): Promise<MLModelRegistryListResponse> {
    const response = await apiClient.get<MLModelRegistryListResponse>('/ml/models');
    return response.data;
  },

  async trainMLModel(payload: MLTrainRequest): Promise<MLTrainResponse> {
    const response = await apiClient.post<MLTrainResponse>('/ml/models/train', payload);
    return response.data;
  },

  async activateMLModel(modelVersionId: string): Promise<MLModelRegistryItem> {
    const response = await apiClient.post<MLModelRegistryItem>(
      `/ml/models/${encodeURIComponent(modelVersionId)}/activate`
    );
    return response.data;
  },

  async getMLPredictionHistory(limit: number = 50): Promise<MLPredictionHistoryResponse> {
    return cachedGet(`ml/predictions/history:${limit}`, async () => {
      const response = await apiClient.get<MLPredictionHistoryResponse>('/ml/predictions/history', {
        params: { limit },
      });
      return response.data;
    });
  },

  // Milestone 13–14 Agentic AI Intelligence Layer Endpoints
  async getAIProviderStatus(): Promise<AIProviderStatusResponse> {
    return cachedGet('agent/provider/status', async () => {
      const response = await apiClient.get<AIProviderStatusResponse>('/agent/provider/status');
      return response.data;
    });
  },

  async askBIAssistant(
    question: string,
    includeMlContext: boolean = true,
    conversationId?: string,
    conversationHistory: ConversationTurn[] = []
  ): Promise<AgentAskResponse> {
    const response = await apiClient.post<AgentAskResponse>('/agent/ask', {
      question,
      include_ml_context: includeMlContext,
      conversation_id: conversationId || undefined,
      conversation_history: conversationHistory,
    }, { timeout: 90000 });
    return response.data;
  },

  async getBusinessAnomalies(includeAcknowledged: boolean = false): Promise<AnomalyDetectionResponse> {
    return cachedGet(`agent/anomalies:${includeAcknowledged}`, async () => {
      const response = await apiClient.get<AnomalyDetectionResponse>('/agent/anomalies', {
        params: { include_acknowledged: includeAcknowledged },
        timeout: 30000,
      });
      return response.data;
    });
  },

  async investigateAnomaly(fingerprint: string): Promise<AnomalyInvestigationResponse> {
    const response = await apiClient.post<AnomalyInvestigationResponse>(
      `/agent/anomalies/${encodeURIComponent(fingerprint)}/investigate`,
      {},
      { timeout: 30000 }
    );
    return response.data;
  },

  async acknowledgeAnomaly(fingerprint: string): Promise<{ fingerprint: string; acknowledged: boolean }> {
    const response = await apiClient.post(`/agent/anomalies/${encodeURIComponent(fingerprint)}/acknowledge`);
    clearClientAnalyticsCache();
    return response.data;
  },

  async getAIRecommendations(): Promise<AIRecommendationsResponse> {
    return cachedGet('agent/recommendations', async () => {
      const response = await apiClient.get<AIRecommendationsResponse>('/agent/recommendations', {
        timeout: 30000,
      });
      return response.data;
    });
  },

  async runAgenticWorkflow(
    objective: string,
    taskScope: 'AUTO' | 'EXECUTIVE_SUMMARY' | 'ANOMALY_AUDIT' | 'RETENTION_STRATEGY' | 'MERCHANDISING_STRATEGY' = 'AUTO',
    includeAnomalies: boolean = true,
    includeMl: boolean = true
  ): Promise<AgentWorkflowRunResponse> {
    const response = await apiClient.post<AgentWorkflowRunResponse>('/agent/workflows/run', {
      objective,
      task_scope: taskScope,
      include_anomalies: includeAnomalies,
      include_ml: includeMl,
    }, { timeout: 90000 });
    return response.data;
  },

  async decideAgentWorkflow(
    runId: string,
    decision: 'APPROVED' | 'REJECTED',
    reviewerNotes?: string
  ): Promise<{ run_id: string; status: string; reviewer_user_id: string; reviewer_notes?: string; reviewed_at: string }> {
    const response = await apiClient.post(`/agent/workflows/${encodeURIComponent(runId)}/decision`, {
      decision,
      reviewer_notes: reviewerNotes || undefined,
    });
    return response.data;
  },

  async getAgentHistory(limit: number = 40): Promise<AgentHistoryResponse> {
    const response = await apiClient.get<AgentHistoryResponse>('/agent/history', {
      params: { limit },
    });
    return response.data;
  },

  async getFxRates(forceRefresh: boolean = false): Promise<FXRatesResponse> {
    const response = await apiClient.get<FXRatesResponse>('/analytics/fx-rates', {
      params: forceRefresh ? { force_refresh: true } : undefined,
      timeout: 15000,
    });
    return response.data;
  },

  // Milestone 17: Private Platform Owner Admin Dashboard APIs (Read-Only, deduplicated + cached)
  async getPlatformAdminOverview(): Promise<any> {
    return cachedGet('admin/overview', async () => {
      const response = await apiClient.get('/admin/appsmith/overview');
      return response.data;
    });
  },

  async getPlatformAdminHealth(): Promise<any> {
    return cachedGet('admin/health', async () => {
      const response = await apiClient.get('/admin/appsmith/health');
      return response.data;
    });
  },

  async getPlatformAdminUsers(params: Record<string, any>): Promise<any> {
    const response = await apiClient.get('/admin/appsmith/users', { params });
    return response.data;
  },

  async getPlatformAdminLoginHistory(params: Record<string, any>): Promise<any> {
    const response = await apiClient.get('/admin/appsmith/login-history', { params });
    return response.data;
  },

  async getPlatformAdminActivity(params: Record<string, any>): Promise<any> {
    const response = await apiClient.get('/admin/appsmith/activity', { params });
    return response.data;
  },

  async getPlatformAdminUploads(params: Record<string, any>): Promise<any> {
    const response = await apiClient.get('/admin/appsmith/uploads', { params });
    return response.data;
  },

  async getPlatformAdminUploadPreview(uploadId: string, limit: number = 25): Promise<any> {
    return cachedGet(`admin/preview:${uploadId}:${limit}`, async () => {
      const response = await apiClient.get(`/admin/appsmith/uploads/${encodeURIComponent(uploadId)}/preview`, {
        params: { limit },
      });
      return response.data;
    });
  },

  async getPlatformAdminAnalytics(tenantId: string = 'TENANT_DEFAULT'): Promise<any> {
    return cachedGet(`admin/analytics:${tenantId}`, async () => {
      const response = await apiClient.get('/admin/appsmith/analytics', {
        params: { tenant_id: tenantId },
      });
      return response.data;
    });
  },

  async getPlatformAdminReports(params: Record<string, any>): Promise<any> {
    const response = await apiClient.get('/admin/appsmith/reports', { params });
    return response.data;
  },

  async getPlatformAdminMLAndAI(params: Record<string, any>): Promise<any> {
    const response = await apiClient.get('/admin/appsmith/ml', { params });
    return response.data;
  },
};

export default apiClient;
