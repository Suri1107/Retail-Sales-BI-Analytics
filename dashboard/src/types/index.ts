export interface User {
  user_id: string;
  email: string;
  tenant_id: string;
  role: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_seconds: number;
  tenant_id: string;
  user_id: string;
  email: string;
  role: string;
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
  | 'data-quality';

export type SectionType = 
  | 'dashboard'
  | 'sales'
  | 'products'
  | 'customers'
  | 'data-management'
  | 'reports'
  | 'administration'
  | 'machine-learning';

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
  // Machine Learning Subtabs
  | 'ml-dashboard'
  | 'ml-forecast'
  | 'ml-segmentation'
  | 'ml-propensity'
  | 'ml-recommendations';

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
// Machine Learning Dashboard Interfaces (Preliminary / Heuristic)
// ==============================================================================
export interface CustomerSegmentItem {
  customer_id: number;
  country?: string;
  total_orders: number;
  net_monetary_value: number;
  recency_days: number;
  return_rate_pct: number;
  segment_label: string;
  recommended_action: string;
}

export interface SegmentationSummary {
  total_customers_segmented: number;
  segment_counts: Record<string, number>;
}

export interface CustomerSegmentationResponse {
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

export interface SalesForecastResponse {
  tenant_id: string;
  forecast_horizon_days: number;
  historical_baseline_daily_avg: number;
  trend_direction: string;
  forecast_points: ForecastPoint[];
}

export interface PurchasePredictionRequest {
  customer_id: number;
}

export interface PurchasePredictionResponse {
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

export interface ProductRecommendationResponse {
  tenant_id: string;
  query_stock_code: string | null;
  query_customer_id: number | null;
  recommendations: RecommendedProduct[];
  total_recommendations: number;
}
