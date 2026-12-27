-- ==============================================================================
-- Provisioning Script: 08_grant_enterprise_admin_operations.sql
-- Description: Least-Privilege Grants for Milestone 21A Enterprise Admin Ops Tables
-- Target Database: retail_sales_db
-- ==============================================================================

USE retail_sales_db;

GRANT SELECT, INSERT, UPDATE ON retail_sales_db.admin_alerts TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.admin_api_request_metrics_hourly TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.user_action_events TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.admin_workspace_quotas TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.admin_announcements TO 'fastapi_app'@'localhost';

FLUSH PRIVILEGES;
