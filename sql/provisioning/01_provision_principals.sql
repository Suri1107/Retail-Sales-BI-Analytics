-- ==============================================================================
-- Provisioning Script: 01_provision_principals.sql (Consolidated Master)
-- Description: Least-Privilege MySQL Principals & Role Security Provisioning
-- Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §2.1 & Milestone 4
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

-- ------------------------------------------------------------------------------
-- 1. Restricted View Definer Principal: 'gold_view_definer'@'localhost'
-- Used exclusively as the DEFINER for Gold views. Account is locked against interactive login.
-- Zero plaintext passwords in source control.
-- ------------------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'gold_view_definer'@'localhost' 
    ACCOUNT LOCK;

-- Definer requires SELECT on underlying Silver & Staging tables and EXECUTE on tenant resolution function
GRANT SELECT ON retail_sales_db.silver_retail_transactions TO 'gold_view_definer'@'localhost';
GRANT SELECT ON retail_sales_db.tenant_dataset_active_version TO 'gold_view_definer'@'localhost';
GRANT SELECT ON retail_sales_db.stg_retail_transactions TO 'gold_view_definer'@'localhost';
GRANT EXECUTE ON FUNCTION retail_sales_db.fn_get_effective_tenant TO 'gold_view_definer'@'localhost';


-- ------------------------------------------------------------------------------
-- 2. Application Service Account: 'fastapi_app'@'localhost'
-- Connection pool user for FastAPI backend. Accesses analytics strictly via Gold views.
-- Secure password configured at runtime via getpass/environment variable.
-- ------------------------------------------------------------------------------
CREATE USER IF NOT EXISTS 'fastapi_app'@'localhost';

-- A. Access to Gold Analytical Views
GRANT SELECT ON retail_sales_db.v_gold_sales_overview TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.v_gold_executive_daily_sales TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.v_gold_monthly_sales_trends TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.v_gold_product_performance TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.v_gold_customer_rfm_segmentation TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.v_gold_country_performance TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.v_gold_cancellation_and_churn_analysis TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.v_gold_product_affinity TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.v_gold_data_quality_metrics TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.v_gold_data_quality_exceptions TO 'fastapi_app'@'localhost';

-- B. Execution of Session Context & Ingestion Procedures
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_set_app_tenant_context TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_clear_app_tenant_context TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_init_upload_attempt TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_claim_upload_attempt TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_renew_worker_lease TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_stage_raw_transactions TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_stage_legacy_bronze_transactions TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_transform_to_work TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_validate_and_prepare_manifest TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_commit_work_to_silver TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_set_active_dataset_version TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_cleanup_superseded_attempts TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON FUNCTION retail_sales_db.fn_get_effective_tenant TO 'fastapi_app'@'localhost';

-- C. Application Directory & Ingestion Storage Tables
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.raw_dataset_uploads TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.app_users TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.app_tenants TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.tenant_dataset_upload_registry TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.tenant_dataset_prepared_manifest TO 'fastapi_app'@'localhost';
GRANT SELECT ON retail_sales_db.tenant_dataset_active_version TO 'fastapi_app'@'localhost';


-- ------------------------------------------------------------------------------
-- 3. Dedicated BI Analyst Role: 'bi_analyst_role'
-- Granted to direct BI analysts querying via Tableau / Power BI / SQL clients.
-- ------------------------------------------------------------------------------
CREATE ROLE IF NOT EXISTS 'bi_analyst_role';

-- Analysts query exclusively through tenant-filtered Gold views
GRANT SELECT ON retail_sales_db.v_gold_sales_overview TO 'bi_analyst_role';
GRANT SELECT ON retail_sales_db.v_gold_executive_daily_sales TO 'bi_analyst_role';
GRANT SELECT ON retail_sales_db.v_gold_monthly_sales_trends TO 'bi_analyst_role';
GRANT SELECT ON retail_sales_db.v_gold_product_performance TO 'bi_analyst_role';
GRANT SELECT ON retail_sales_db.v_gold_customer_rfm_segmentation TO 'bi_analyst_role';
GRANT SELECT ON retail_sales_db.v_gold_country_performance TO 'bi_analyst_role';
GRANT SELECT ON retail_sales_db.v_gold_cancellation_and_churn_analysis TO 'bi_analyst_role';
GRANT SELECT ON retail_sales_db.v_gold_product_affinity TO 'bi_analyst_role';
GRANT SELECT ON retail_sales_db.v_gold_data_quality_metrics TO 'bi_analyst_role';
GRANT SELECT ON retail_sales_db.v_gold_data_quality_exceptions TO 'bi_analyst_role';
GRANT EXECUTE ON FUNCTION retail_sales_db.fn_get_effective_tenant TO 'bi_analyst_role';

FLUSH PRIVILEGES;
