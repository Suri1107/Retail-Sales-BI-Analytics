-- ==============================================================================
-- Provisioning Script: 03_initialize_default_tenant.sql
-- Description: Conditional Initialization of Primary Tenant (TENANT_DEFAULT)
-- Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §3.1
-- Target Database: retail_sales_db
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- Safety Invariant: Creates TENANT_DEFAULT strictly if it does not already exist.
--                   Never updates, renames, or reactivates existing records.
--                   Touches zero other database tables or records.
-- ==============================================================================

USE retail_sales_db;

-- 1. Register Primary Commercial Tenant (TENANT_DEFAULT) strictly if not present
INSERT INTO app_tenants (
    tenant_id,
    tenant_name,
    company_registration,
    is_active
)
SELECT 
    'TENANT_DEFAULT',
    'Primary Commercial Retail Tenant',
    'REG-CORP-2026-001',
    TRUE
WHERE NOT EXISTS (
    SELECT 1 
    FROM app_tenants 
    WHERE tenant_id = 'TENANT_DEFAULT'
);
