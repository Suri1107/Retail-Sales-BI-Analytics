-- ==============================================================================
-- Rollback: 008_drop_ml_temporal_views.sql
-- Description: Cleanly removes additive Migration 008 ML views and revokes grants
-- Preserves Bronze, Silver, all 10 baseline v_gold_* views, and Milestone 11 tables
-- ==============================================================================

USE retail_sales_db;

REVOKE SELECT ON retail_sales_db.v_gold_ml_customer_daily_activity FROM 'fastapi_app'@'localhost';
REVOKE SELECT ON retail_sales_db.v_gold_ml_invoice_baskets FROM 'fastapi_app'@'localhost';
DROP VIEW IF EXISTS retail_sales_db.v_gold_ml_customer_daily_activity;
DROP VIEW IF EXISTS retail_sales_db.v_gold_ml_invoice_baskets;
FLUSH PRIVILEGES;
