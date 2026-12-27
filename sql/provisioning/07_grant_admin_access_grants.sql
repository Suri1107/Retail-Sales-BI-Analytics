-- ==============================================================================
-- Provisioning Script: 07_grant_admin_access_grants.sql
-- Description: Least-Privilege Grants for Milestone 20D Admin Access Grants
-- Target Database: retail_sales_db
-- ==============================================================================

USE retail_sales_db;

GRANT SELECT, INSERT, UPDATE ON retail_sales_db.admin_access_grants TO 'fastapi_app'@'localhost';

FLUSH PRIVILEGES;
