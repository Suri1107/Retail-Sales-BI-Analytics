-- ==============================================================================
-- Provisioning Script: 06_grant_admin_user_360_telemetry.sql
-- Description: Least-Privilege Grants for Milestone 20A/20B Telemetry Tables
-- Target Database: retail_sales_db
-- ==============================================================================

USE retail_sales_db;

GRANT SELECT, INSERT, UPDATE ON retail_sales_db.user_auth_sessions TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.user_tab_activity_daily TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.user_dataset_output_snapshots TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.admin_telemetry_audit TO 'fastapi_app'@'localhost';

FLUSH PRIVILEGES;
