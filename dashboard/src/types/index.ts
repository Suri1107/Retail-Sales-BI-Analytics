export interface User {
  user_id: string;
  email: string;
  tenant_id: string;
  role: string;
  is_platform_owner?: boolean;
  mfa_verified?: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_seconds: number;
  tenant_id: string;
  user_id: string;
  email: string;
  role: string;
  is_platform_owner?: boolean;
  mfa_verified?: boolean;
}

export type PortalRole = 'ADMIN' | 'OPERATOR' | 'ANALYST' | 'AUDITOR';

export interface PublicSignupRequest {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
  tenant_id: string;
  requested_role?: PortalRole;
}

export interface TenantDirectoryItem {
  tenant_id: string;
  tenant_name: string;
  region?: string | null;
  is_active: boolean;
}

export interface TenantDirectoryResponse {
  items: TenantDirectoryItem[];
  total_count: number;
}

export interface SalesOverview {
  tenant_id: string;
  total_orders: number;
  total_customers: number;
  guest_orders: number;
  total_units_sold: number;
  gross_sales: number;
  credit_note_refunds: number;
  net_sales: number;
  average_order_value: number;
  return_rate_pct: number;
}

export interface DailySalesMetric {
  tenant_id: string;
  sales_date: string;
  total_invoices: number;
  total_customers: number;
  total_units_sold: number;
  gross_commercial_revenue: number;
  credit_note_refunds: number;
  net_commercial_revenue: number;
  average_order_value: number;
}

export interface DailySalesResponse {
  items: DailySalesMetric[];
  total_count: number;
}

export interface MonthlySalesMetric {
  tenant_id: string;
  sales_year: number;
  sales_month: number;
  year_month_label: string;
  total_invoices: number;
  total_customers: number;
  total_units_sold: number;
  gross_commercial_revenue: number;
  credit_note_refunds: number;
  net_commercial_revenue: number;
  average_order_value: number;
}

export interface MonthlySalesResponse {
  items: MonthlySalesMetric[];
  total_count: number;
}

export interface ProductPerformanceMetric {
  tenant_id: string;
  stock_code: string;
  description: string | null;
  total_quantity_sold: number;
  gross_revenue: number;
  total_quantity_refunded: number;
  refund_value: number;
  net_revenue: number;
  orders_count: number;
  average_selling_price: number;
}

export interface ProductPerformanceResponse {
  items: ProductPerformanceMetric[];
  total_count: number;
}

export interface CustomerRFMMetric {
  tenant_id: string;
  customer_id: number | null;
  first_purchase_date: string | null;
  last_purchase_date: string | null;
  total_orders: number;
  is_repeat_customer: boolean;
  total_units_purchased: number;
  total_monetary_value: number;
  total_refunds: number;
  net_monetary_value: number;
  return_rate_pct: number;
}

export interface CustomerRFMResponse {
  items: CustomerRFMMetric[];
  total_count: number;
}

export interface CountryPerformanceMetric {
  tenant_id: string;
  country: string;
  total_orders: number;
  total_customers: number;
  total_units_sold: number;
  gross_revenue: number;
  refund_value: number;
  net_revenue: number;
  average_order_value: number;
}

export interface CountryPerformanceResponse {
  items: CountryPerformanceMetric[];
  total_count: number;
}

export interface CancellationChurnMetric {
  tenant_id: string;
  customer_id: number | null;
  return_year: number;
  return_month: number;
  return_value: number;
  return_invoice_count: number | null;
  sale_value: number | null;
  sale_invoice_count: number | null;
  return_rate_pct: number | null;
  adjustment_type_note: string;
}

export interface CancellationChurnResponse {
  items: CancellationChurnMetric[];
  total_count: number;
}

export interface DataQualityMetric {
  tenant_id: string;
  dataset_id: string;
  upload_id: string;
  total_staged_records: number;
  quarantined_records_count: number;
  missing_customer_id_count: number;
  missing_description_count: number;
  zero_unit_price_count: number;
  negative_quantity_count: number;
}

export interface DataQualityResponse {
  items: DataQualityMetric[];
  total_count: number;
}

// Navigation Tab Identifier Types matching Reference Hierarchy
export type DashboardTab = 
  | 'overview' 
  | 'trends' 
  | 'products' 
  | 'customers' 
  | 'geography' 
  | 'cancellations' 
  | 'data-quality'
  | 'growth-lab';

export type SectionType = 
  | 'dashboard'
  | 'sales'
  | 'products'
  | 'customers'
  | 'data-management'
  | 'reports'
  | 'administration'
  | 'machine-learning'
  | 'agentic-ai';

export type SubTabType =
  // Dashboard Subtabs (7 original)
  | DashboardTab
  // Sales Subtabs
  | 'sales-orders'
  | 'sales-revenue'
  // Products Subtabs
  | 'products-catalog'
  | 'products-inventory'
  // Customers Subtabs
  | 'customers-directory'
  | 'customers-cohorts'
  // Data Management Subtabs
  | 'data-uploads'
  | 'data-versions'
  // Reports Subtabs
  | 'reports-financial'
  | 'reports-audit'
  // Administration Subtabs
  | 'admin-tenants'
  | 'admin-security'
  | 'admin-activity'
  | 'admin-settings'
  // Machine Learning Subtabs
  | 'ml-dashboard'
  | 'ml-forecast'
  | 'ml-segmentation'
  | 'ml-propensity'
  | 'ml-recommendations'
  | 'ml-registry'
  // Agentic AI Subtabs (Milestone 13)
  | 'agent-assistant'
  | 'agent-anomalies'
  | 'agent-recommendations'
  | 'agent-workflows'
  | 'agent-history';

// ==============================================================================
// Dataset Management Interfaces
// ==============================================================================
export interface DatasetUploadResponse {
  upload_id: string;
  dataset_id: string;
  fencing_token: number;
  file_name: string;
  file_size_bytes: number;
  rows_staged_raw: number;
  status: string;
  message: string;
}

export interface DatasetProcessRequest {
  dataset_id: string;
  upload_id: string;
  fencing_token: number;
}

export interface DatasetProcessResponse {
  tenant_id: string;
  dataset_id: string;
  upload_id: string;
  fencing_token: number;
  status: string;
  staged_record_count: number;
  valid_work_record_count: number;
  quarantine_record_count: number;
  stage1_reconciled: boolean;
  stage2_reconciled: boolean;
  stage3_reconciled: boolean;
  reconciliation_notes: string | null;
}

export interface DatasetActivateRequest {
  dataset_id: string;
  upload_id: string;
  fencing_token: number;
}

export interface DatasetActivateResponse {
  tenant_id: string;
  dataset_id: string;
  active_upload_id: string;
  active_fencing_token: number;
  activated_by_user: string;
  activated_at: string;
  status: string;
  message: string;
}

export interface ManifestItem {
  tenant_id: string;
  dataset_id: string;
  upload_id: string;
  fencing_token: number;
  status: string;
  staged_record_count: number;
  valid_work_record_count: number;
  quarantine_record_count: number;
  prepared_at: string | null;
  activated_at: string | null;
}

export interface ManifestListResponse {
  items: ManifestItem[];
  total_count: number;
}

export interface ActiveVersionResponse {
  tenant_id: string;
  dataset_id: string;
  active_upload_id: string;
  active_fencing_token: number;
  activated_by_user: string;
  activated_at: string;
}

// ==============================================================================
// Analytics Interfaces (Affinity & Quarantined Exceptions)
// ==============================================================================
export interface ProductAffinityMetric {
  tenant_id: string;
  item_a: string;
  item_b: string;
  co_purchase_count: number;
}

export interface ProductAffinityResponse {
  items: ProductAffinityMetric[];
  total_count: number;
}

export interface DataQualityExceptionMetric {
  tenant_id: string;
  dataset_id: string;
  upload_id: string;
  staging_row_id: number;
  source_row_index: number;
  raw_invoice_no: string | null;
  raw_stock_code: string | null;
  raw_description: string | null;
  raw_quantity: string | null;
  raw_unit_price: string | null;
  raw_customer_id: string | null;
  is_quarantined: boolean;
  quarantine_reason: string | null;
  staged_at: string;
}

export interface DataQualityExceptionResponse {
  items: DataQualityExceptionMetric[];
  total_count: number;
}

// ==============================================================================
// Machine Learning Dashboard & Agentic Advisory Interfaces
// ==============================================================================
export interface AdvisoryAction {
  action_code: string;
  title: string;
  rationale: string;
  priority: 'LOW' | 'MEDIUM' | 'HIGH';
  target_entity?: string | null;
  advisory_only: boolean;
}

export interface AgenticModelMetadata {
  model_name?: string | null;
  model_version_id?: string | null;
  model_algorithm?: string | null;
  is_heuristic?: boolean;
  prediction_id?: string | null;
  prediction_timestamp?: string | null;
  dataset_upload_id?: string | null;
  dataset_fencing_token?: number | null;
  confidence_score?: number | null;
  confidence_note?: string | null;
  model_limitations?: string[];
  explainable_insights?: string[];
  suggested_actions?: AdvisoryAction[];
  evaluation_summary?: Record<string, any> | null;
}

export interface CustomerSegmentItem {
  customer_id: number;
  country?: string;
  total_orders: number;
  net_monetary_value: number;
  recency_days: number;
  return_rate_pct: number;
  segment_label: string;
  recommended_action: string;
  cluster_confidence?: number | null;
}

export interface SegmentationSummary {
  total_customers_segmented: number;
  segment_counts: Record<string, number>;
}

export interface CustomerSegmentationResponse extends AgenticModelMetadata {
  summary: SegmentationSummary;
  items: CustomerSegmentItem[];
}

export interface ForecastPoint {
  forecast_date: string;
  predicted_revenue: number;
  lower_bound: number;
  upper_bound: number;
  confidence_interval: number;
}

export interface SalesForecastResponse extends AgenticModelMetadata {
  tenant_id: string;
  forecast_horizon_days: number;
  historical_baseline_daily_avg: number;
  trend_direction: string;
  forecast_points: ForecastPoint[];
}

export interface PurchasePredictionRequest {
  customer_id: number;
}

export interface PurchasePredictionResponse extends AgenticModelMetadata {
  tenant_id: string;
  customer_id: number;
  purchase_propensity_score: number;
  churn_risk_score: number;
  risk_tier: string;
  predicted_order_value_next_30d: number;
  key_drivers: string[];
}

export interface RecommendedProduct {
  stock_code: string;
  description: string;
  affinity_score: number;
  recommendation_basis: string;
}

export interface ProductRecommendationResponse extends AgenticModelMetadata {
  tenant_id: string;
  query_stock_code: string | null;
  query_customer_id: number | null;
  recommendations: RecommendedProduct[];
  total_recommendations: number;
}

// ==============================================================================
// Milestone 11 Persistence Interfaces
// ==============================================================================
export interface UserRegisterRequest {
  email: string;
  password: string;
  full_name: string;
  role: 'ADMIN' | 'ANALYST' | 'AUDITOR' | 'OPERATOR';
}

export interface UserSummaryItem {
  user_id: string;
  tenant_id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface UserListResponse {
  items: UserSummaryItem[];
  total_count: number;
}

export interface LoginHistoryItem {
  login_id: number;
  tenant_id: string;
  user_id: string | null;
  email: string;
  login_status: string;
  failure_reason: string | null;
  ip_address: string | null;
  user_agent: string | null;
  logged_at: string;
}

export interface LoginHistoryResponse {
  items: LoginHistoryItem[];
  total_count: number;
}

export interface ActivityLogItem {
  activity_id: number;
  tenant_id: string;
  user_id: string;
  user_role: string;
  action_type: string;
  resource_type: string;
  resource_id: string | null;
  details_json: Record<string, any> | null;
  ip_address: string | null;
  created_at: string;
}

export interface ActivityLogResponse {
  items: ActivityLogItem[];
  total_count: number;
}

export interface UserPreferences {
  tenant_id?: string;
  user_id?: string;
  default_tab: string;
  default_date_range: string;
  default_sort_by: string;
  filters_json: Record<string, any>;
  ui_settings_json: Record<string, any>;
  updated_at?: string | null;
}

export interface TenantSettings {
  tenant_id?: string;
  default_currency: string;
  timezone: string;
  retention_days: number;
  max_upload_mb: number;
  settings_json: Record<string, any>;
  updated_by_user?: string | null;
  updated_at?: string | null;
}

export interface DatasetHistoryItem {
  tenant_id: string;
  dataset_id: string;
  upload_id: string;
  fencing_token: number;
  upload_source_type: string;
  source_file_name: string | null;
  source_file_size_bytes: number | null;
  status: string | null;
  staged_record_count: number;
  valid_work_record_count: number;
  quarantine_record_count: number;
  archive_available: boolean;
  file_sha256: string | null;
  uploaded_by_user: string | null;
  created_at: string | null;
  activated_at: string | null;
}

export interface DatasetHistoryResponse {
  items: DatasetHistoryItem[];
  total_count: number;
}

export interface SavedAnalyticsConfigItem {
  config_id: number;
  tenant_id: string;
  user_id: string;
  config_name: string;
  section_tab: string;
  filters_json: Record<string, any>;
  is_shared: boolean;
  created_at: string;
  updated_at: string;
}

export interface SavedAnalyticsConfigListResponse {
  items: SavedAnalyticsConfigItem[];
  total_count: number;
}

export interface GeneratedReportItem {
  report_id: string;
  tenant_id: string;
  dataset_id: string;
  active_upload_id: string | null;
  active_fencing_token: number | null;
  generated_by_user: string;
  report_type: string;
  report_title: string;
  parameters_json: Record<string, any> | null;
  snapshot_metrics_json: Record<string, any>;
  file_sha256: string | null;
  download_available: boolean;
  generated_at: string;
}

export interface GeneratedReportListResponse {
  items: GeneratedReportItem[];
  total_count: number;
}

export interface MLModelRegistryItem {
  model_version_id: string;
  tenant_id: string;
  model_name: string;
  version_tag: string;
  algorithm: string;
  is_heuristic: boolean;
  artifact_relative_path: string | null;
  artifact_sha256: string | null;
  training_dataset_upload_id: string | null;
  training_fencing_token: number | null;
  hyperparameters_json: Record<string, any> | null;
  evaluation_metrics_json: Record<string, any> | null;
  training_notes: string | null;
  training_status: string;
  is_active: boolean;
  trained_by_user: string;
  trained_at: string;
}

export interface MLModelRegistryListResponse {
  items: MLModelRegistryItem[];
  total_count: number;
}

export interface MLTrainRequest {
  model_name: 'CUSTOMER_SEGMENTATION' | 'SALES_FORECAST' | 'PURCHASE_PROPENSITY' | 'PRODUCT_RECOMMENDATION';
  version_tag?: string;
  activate?: boolean;
  random_seed?: number;
  n_clusters?: number;
}

export interface MLTrainResponse {
  model: MLModelRegistryItem;
  message: string;
}

export interface MLPredictionHistoryItem {
  prediction_id: string;
  tenant_id: string;
  model_version_id: string;
  model_name: string | null;
  version_tag: string | null;
  is_heuristic: boolean | null;
  requested_by_user: string;
  prediction_type: string;
  input_params_json: Record<string, any> | null;
  output_summary_json: Record<string, any>;
  latency_ms: number | null;
  dataset_upload_id: string | null;
  dataset_fencing_token: number | null;
  created_at: string;
}

export interface MLPredictionHistoryResponse {
  items: MLPredictionHistoryItem[];
  total_count: number;
}

// ==============================================================================
// Milestone 13 Agentic AI Intelligence Layer Interfaces
// ==============================================================================
export interface AgentEvidenceMetric {
  label: string;
  value: string;
  source: string;
}

export interface ConversationTurn {
  role: 'user' | 'assistant';
  content: string;
}

export interface ExplainableInsightItem {
  model_name: string;
  model_version_id: string;
  is_heuristic: boolean;
  confidence_score: number | null;
  key_drivers: string[];
  limitation: string;
  summary: string;
}

export interface SuggestedBusinessAction {
  action_id: string;
  title: string;
  rationale: string;
  priority: 'LOW' | 'MEDIUM' | 'HIGH';
  requires_human_approval: boolean;
  recommended_workflow_scope: 'EXECUTIVE_SUMMARY' | 'ANOMALY_AUDIT' | 'RETENTION_STRATEGY' | 'MERCHANDISING_STRATEGY';
}

export interface AIResponseEvaluation {
  grounding_score: number;
  eval_status: 'GROUNDED' | 'PARTIAL_EVIDENCE' | 'UNAVAILABLE' | 'FALLBACK_DETERMINISTIC';
  matched_evidence_count: number;
  total_evidence_count: number;
  provider_latency_ms: number;
  total_latency_ms: number;
  fallback_triggered: boolean;
  fallback_reason: string | null;
}

export interface AIProviderStatusResponse {
  configured_preference: string;
  active_provider_mode: string;
  active_model_id: string | null;
  gemini_configured: boolean;
  openai_configured: boolean;
  timeout_seconds: number;
  fallback_mode: string;
}

export interface AgentAskResponse {
  tenant_id: string;
  conversation_id: string | null;
  question: string;
  detected_intent: string;
  provider_mode: string;
  provider_disclaimer: string;
  analysis_period: string | null;
  data_available: boolean;
  answer: string;
  evidence_metrics: AgentEvidenceMetric[];
  ml_models_consulted: string[];
  reasoning_steps: string[];
  explainable_insights: ExplainableInsightItem[];
  suggested_actions: SuggestedBusinessAction[];
  evaluation: AIResponseEvaluation | null;
  advisory_only: boolean;
  generated_at: string;
}

export interface AnomalyItem {
  fingerprint: string;
  category: 'SALES_SPIKE' | 'SALES_DROP' | 'PRODUCT_REFUND_ANOMALY' | 'CUSTOMER_BEHAVIOR_SHIFT';
  severity: 'LOW' | 'MEDIUM' | 'HIGH';
  title: string;
  entity_id: string | null;
  metric_name: string;
  observed_value: number;
  baseline_value: number;
  deviation_score: number;
  explanation: string;
  period_or_date: string | null;
  acknowledged: boolean;
}

export interface AnomalyDetectionResponse {
  tenant_id: string;
  scanned_at: string;
  analysis_period: string | null;
  total_detected: number;
  suppressed_duplicates_count: number;
  anomalies: AnomalyItem[];
}

export interface AnomalyRootCauseHypothesis {
  driver: string;
  impact_summary: string;
  confidence: 'LOW' | 'MODERATE' | 'HIGH';
  supporting_metric: string;
}

export interface AnomalyInvestigationResponse {
  tenant_id: string;
  fingerprint: string;
  anomaly_title: string;
  severity: 'LOW' | 'MEDIUM' | 'HIGH';
  provider_mode: string;
  root_cause_narrative: string;
  hypotheses: AnomalyRootCauseHypothesis[];
  correlated_evidence: AgentEvidenceMetric[];
  recommended_actions: SuggestedBusinessAction[];
  evaluation: AIResponseEvaluation | null;
  advisory_only: boolean;
  investigated_at: string;
}

export interface AIRecommendationItem {
  recommendation_id: string;
  category: 'REVENUE_OPTIMIZATION' | 'RETENTION_RISK' | 'MERCHANDISING' | 'QUALITY_MITIGATION';
  priority: 'LOW' | 'MEDIUM' | 'HIGH';
  confidence_level: 'LOW' | 'MODERATE' | 'HIGH';
  confidence_score: number | null;
  title: string;
  summary: string;
  reasoning: string;
  supporting_evidence: AgentEvidenceMetric[];
  source_model_version_id: string | null;
  source_model_is_heuristic: boolean | null;
  outcome_disclaimer: string;
  advisory_only: boolean;
}

export interface AIRecommendationsResponse {
  tenant_id: string;
  generated_at: string;
  provider_mode: string;
  recommendations: AIRecommendationItem[];
  total_count: number;
}

export interface AgentWorkflowStep {
  step_number: number;
  step_name: string;
  status: 'COMPLETED' | 'SKIPPED' | 'FAILED';
  duration_ms: number;
  detail: string;
}

export interface AgentWorkflowRunResponse {
  run_id: string;
  tenant_id: string;
  requested_by_user: string;
  objective: string;
  detected_intent: string;
  provider_mode: string;
  status: 'PENDING_REVIEW' | 'APPROVED' | 'REJECTED';
  advisory_only: boolean;
  steps: AgentWorkflowStep[];
  executive_explanation: string;
  evidence_metrics: AgentEvidenceMetric[];
  anomalies_detected: AnomalyItem[];
  recommendations: AIRecommendationItem[];
  ml_models_consulted: string[];
  reviewer_user_id: string | null;
  reviewer_notes: string | null;
  reviewed_at: string | null;
  evaluation: AIResponseEvaluation | null;
  created_at: string;
}

export interface AgentHistoryItem {
  activity_id: number;
  run_id: string | null;
  action_type: string;
  user_id: string;
  user_role: string;
  objective_or_question: string;
  detected_intent: string | null;
  provider_mode: string | null;
  approval_status: string | null;
  reviewer_notes: string | null;
  created_at: string;
}

export interface AgentHistoryResponse {
  tenant_id: string;
  items: AgentHistoryItem[];
  total_count: number;
}

export interface FXRatesResponse {
  base_currency: string;
  rates: Record<string, number>;
  is_live: boolean;
  source: string;
  fetched_at: string;
  provider_updated_at: string;
  cache_ttl_seconds: number;
}

export interface AdminMFAStatusResponse {
  mfa_required: boolean;
  mfa_configured: boolean;
}

