-- ==============================================================================
-- Migration: 008_create_ml_temporal_views.sql
-- Description: Additive Tenant-Isolated Read-Only ML Temporal & Basket Views
-- Scope: retail_sales_db ONLY (preserves Bronze 541,909, Silver 541,877, and 10 baseline v_gold_* views)
-- Security: DEFINER = 'gold_view_definer'@'localhost' + SQL SECURITY DEFINER + fn_get_effective_tenant()
-- ==============================================================================

USE retail_sales_db;

-- ------------------------------------------------------------------------------
-- View 11: Customer Daily Commercial & Return Activity (Temporal Cutoff Snapshots)
-- Enables leakage-free observation cutoffs T_c and future 30-day windows (T_c, T_c + 30d]
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_ml_customer_daily_activity AS
SELECT
    sr.tenant_id,
    sr.customer_id,
    DATE(sr.invoice_date) AS sales_date,
    COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) AS commercial_orders,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00) AS gross_spend,
    COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00) AS refund_amount,
    COALESCE(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END), 0.00) AS net_spend,
    SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) AS units_purchased
FROM silver_retail_transactions sr
JOIN tenant_dataset_active_version av
  ON av.tenant_id = sr.tenant_id
 AND av.dataset_id = sr.dataset_id
 AND av.active_upload_id = sr.upload_id
 AND av.active_fencing_token = sr.fencing_token
WHERE sr.tenant_id = fn_get_effective_tenant()
  AND sr.customer_id IS NOT NULL
  AND sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE')
GROUP BY sr.tenant_id, sr.customer_id, DATE(sr.invoice_date);


-- ------------------------------------------------------------------------------
-- View 12: Commercial Invoice Baskets (No Expensive Self-Join)
-- Enables chronological held-out Precision@K, Recall@K, NDCG@K & Item-Item CF
-- ------------------------------------------------------------------------------
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_ml_invoice_baskets AS
SELECT
    sr.tenant_id,
    sr.invoice_no,
    DATE(MIN(sr.invoice_date)) AS sales_date,
    sr.customer_id,
    sr.stock_code,
    SUM(sr.quantity) AS item_quantity,
    SUM(sr.total_amount) AS item_net_revenue
FROM silver_retail_transactions sr
JOIN tenant_dataset_active_version av
  ON av.tenant_id = sr.tenant_id
 AND av.dataset_id = sr.dataset_id
 AND av.active_upload_id = sr.upload_id
 AND av.active_fencing_token = sr.fencing_token
WHERE sr.tenant_id = fn_get_effective_tenant()
  AND sr.transaction_type = 'COMMERCIAL_SALE'
GROUP BY sr.tenant_id, sr.invoice_no, sr.customer_id, sr.stock_code;
