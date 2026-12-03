-- ==============================================================================
-- Provisioning Script: 01_provision_definer.sql (Phase 1: Pre-Migration)
-- Description: Provision Locked View Definer Principal for Gold Analytical Views
-- Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §2.1 & Milestone 4
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

-- 1. Restricted View Definer Principal: 'gold_view_definer'@'localhost'
-- Account is locked against interactive login. Zero plaintext passwords in source control.
CREATE USER IF NOT EXISTS 'gold_view_definer'@'localhost' 
    ACCOUNT LOCK;

-- Definer requires SELECT on underlying Silver & Staging tables and EXECUTE on tenant resolution function
GRANT SELECT ON retail_sales_db.silver_retail_transactions TO 'gold_view_definer'@'localhost';
GRANT SELECT ON retail_sales_db.tenant_dataset_active_version TO 'gold_view_definer'@'localhost';
GRANT SELECT ON retail_sales_db.stg_retail_transactions TO 'gold_view_definer'@'localhost';
GRANT EXECUTE ON FUNCTION retail_sales_db.fn_get_effective_tenant TO 'gold_view_definer'@'localhost';

FLUSH PRIVILEGES;
