-- ==============================================================================
-- Provisioning: 05_grant_ml_temporal_views.sql
-- Description: Least-privilege read-only SELECT grants on additive ML views
-- ==============================================================================

USE retail_sales_db;

GRANT SELECT ON retail_sales_db.v_gold_ml_customer_daily_activity TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.v_gold_ml_invoice_baskets TO 'fastapi_app'@'localhost';
FLUSH PRIVILEGES;
