-- ==============================================================================
-- Rollback: 012_rollback_admin_access_grants.sql
-- Description: Milestone 20D — Safely drops admin_access_grants
-- RDBMS: MySQL 8.4 LTS
-- ==============================================================================

USE retail_sales_db;

DROP TABLE IF EXISTS admin_access_grants;
