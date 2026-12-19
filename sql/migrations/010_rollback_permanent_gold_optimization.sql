-- ==============================================================================
-- Rollback Script: 010_rollback_permanent_gold_optimization.sql
-- Description: Restores baseline Migration 006 v_gold_* view definitions and
--              removes additive gold_agg_* tables & summary/affinity procedures.
-- ==============================================================================

USE retail_sales_db;

REVOKE EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_gold_summaries FROM 'fastapi_app'@'localhost';
REVOKE EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_gold_summaries FROM 'gold_view_definer'@'localhost';
REVOKE EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_affinity_chunk FROM 'fastapi_app'@'localhost';
REVOKE EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_affinity_chunk FROM 'gold_view_definer'@'localhost';
REVOKE SELECT ON retail_sales_db.gold_agg_affinity_job_status FROM 'fastapi_app'@'localhost';
REVOKE SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_sales_overview FROM 'gold_view_definer'@'localhost';
REVOKE SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_daily_sales FROM 'gold_view_definer'@'localhost';
REVOKE SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_monthly_trends FROM 'gold_view_definer'@'localhost';
REVOKE SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_product_performance FROM 'gold_view_definer'@'localhost';
REVOKE SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_customer_rfm FROM 'gold_view_definer'@'localhost';
REVOKE SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_country_performance FROM 'gold_view_definer'@'localhost';
REVOKE SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_product_affinity FROM 'gold_view_definer'@'localhost';
REVOKE SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_affinity_job_status FROM 'gold_view_definer'@'localhost';
REVOKE CREATE TEMPORARY TABLES ON retail_sales_db.* FROM 'gold_view_definer'@'localhost';

DROP PROCEDURE IF EXISTS sp_refresh_tenant_affinity_chunk;
DROP PROCEDURE IF EXISTS sp_refresh_tenant_gold_summaries;

-- Restore baseline Migration 006 views via source script:
-- SOURCE sql/migrations/006_create_gold_analytical_views.sql;

DROP TABLE IF EXISTS gold_agg_affinity_job_status;
DROP TABLE IF EXISTS gold_agg_product_affinity;
DROP TABLE IF EXISTS gold_agg_cancellation_churn;
DROP TABLE IF EXISTS gold_agg_country_performance;
DROP TABLE IF EXISTS gold_agg_customer_rfm;
DROP TABLE IF EXISTS gold_agg_product_performance;
DROP TABLE IF EXISTS gold_agg_monthly_trends;
DROP TABLE IF EXISTS gold_agg_daily_sales;
DROP TABLE IF EXISTS gold_agg_sales_overview;
