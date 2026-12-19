-- ==============================================================================
-- Migration: 010b_switch_gold_views.sql
-- Milestone: 17D — Permanent Dashboard & Gold Layer Performance Optimization
-- Description:
--   Switches the 7 v_gold_* views (SQL SECURITY DEFINER) to read from
--   versioned gold_agg_* tables joined against tenant_dataset_active_version.
--   MUST ONLY be executed AFTER 010_permanent_gold_optimization.sql AND after
--   all existing active datasets in tenant_dataset_active_version have been
--   backfilled via sp_refresh_tenant_gold_summaries().
--   Requires EXPLICIT USER APPROVAL before live execution on retail_sales_db.
-- ==============================================================================

USE retail_sales_db;

CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_sales_overview AS
SELECT g.tenant_id, g.total_orders, g.total_customers, g.guest_orders, g.total_units_sold,
       g.gross_sales, g.credit_note_refunds, g.net_sales, g.average_order_value, g.return_rate_pct
FROM tenant_dataset_active_version av
JOIN gold_agg_sales_overview g
  ON g.tenant_id = av.tenant_id
 AND g.dataset_id = av.dataset_id
 AND g.upload_id = av.active_upload_id
 AND g.fencing_token = av.active_fencing_token
WHERE av.tenant_id = (SELECT fn_get_effective_tenant() COLLATE utf8mb4_bin);

CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_executive_daily_sales AS
SELECT g.tenant_id, g.sales_date, g.total_invoices, g.total_customers, g.total_units_sold,
       g.gross_commercial_revenue, g.credit_note_refunds, g.net_commercial_revenue, g.average_order_value
FROM tenant_dataset_active_version av
JOIN gold_agg_daily_sales g
  ON g.tenant_id = av.tenant_id
 AND g.dataset_id = av.dataset_id
 AND g.upload_id = av.active_upload_id
 AND g.fencing_token = av.active_fencing_token
WHERE av.tenant_id = (SELECT fn_get_effective_tenant() COLLATE utf8mb4_bin);

CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_monthly_sales_trends AS
SELECT g.tenant_id, g.sales_year, g.sales_month, g.year_month_label, g.total_invoices, g.total_customers,
       g.total_units_sold, g.gross_commercial_revenue, g.credit_note_refunds, g.net_commercial_revenue, g.average_order_value
FROM tenant_dataset_active_version av
JOIN gold_agg_monthly_trends g
  ON g.tenant_id = av.tenant_id
 AND g.dataset_id = av.dataset_id
 AND g.upload_id = av.active_upload_id
 AND g.fencing_token = av.active_fencing_token
WHERE av.tenant_id = (SELECT fn_get_effective_tenant() COLLATE utf8mb4_bin);

CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_product_performance AS
SELECT g.tenant_id, g.stock_code, NULLIF(g.description, '') AS description, g.total_quantity_sold,
       g.gross_revenue, g.total_quantity_refunded, g.refund_value, g.net_revenue, g.orders_count, g.average_selling_price
FROM tenant_dataset_active_version av
JOIN gold_agg_product_performance g
  ON g.tenant_id = av.tenant_id
 AND g.dataset_id = av.dataset_id
 AND g.upload_id = av.active_upload_id
 AND g.fencing_token = av.active_fencing_token
WHERE av.tenant_id = (SELECT fn_get_effective_tenant() COLLATE utf8mb4_bin);

CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_customer_rfm_segmentation AS
SELECT g.tenant_id, g.customer_id, g.first_purchase_date, g.last_purchase_date, g.total_orders,
       g.is_repeat_customer, g.total_units_purchased, g.total_monetary_value, g.total_refunds,
       g.net_monetary_value, g.return_rate_pct
FROM tenant_dataset_active_version av
JOIN gold_agg_customer_rfm g
  ON g.tenant_id = av.tenant_id
 AND g.dataset_id = av.dataset_id
 AND g.upload_id = av.active_upload_id
 AND g.fencing_token = av.active_fencing_token
WHERE av.tenant_id = (SELECT fn_get_effective_tenant() COLLATE utf8mb4_bin);

CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_country_performance AS
SELECT g.tenant_id, g.country, g.total_orders, g.total_customers, g.total_units_sold,
       g.gross_revenue, g.refund_value, g.net_revenue, g.average_order_value
FROM tenant_dataset_active_version av
JOIN gold_agg_country_performance g
  ON g.tenant_id = av.tenant_id
 AND g.dataset_id = av.dataset_id
 AND g.upload_id = av.active_upload_id
 AND g.fencing_token = av.active_fencing_token
WHERE av.tenant_id = (SELECT fn_get_effective_tenant() COLLATE utf8mb4_bin);

CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_product_affinity AS
SELECT g.tenant_id, g.item_a, g.item_b, g.co_purchase_count
FROM tenant_dataset_active_version av
JOIN gold_agg_affinity_job_status js
  ON js.tenant_id = av.tenant_id
 AND js.dataset_id = av.dataset_id
 AND js.upload_id = av.active_upload_id
 AND js.fencing_token = av.active_fencing_token
 AND js.status = 'COMPLETED'
JOIN gold_agg_product_affinity g
  ON g.tenant_id = av.tenant_id
 AND g.dataset_id = av.dataset_id
 AND g.upload_id = av.active_upload_id
 AND g.fencing_token = av.active_fencing_token
WHERE av.tenant_id = (SELECT fn_get_effective_tenant() COLLATE utf8mb4_bin);
