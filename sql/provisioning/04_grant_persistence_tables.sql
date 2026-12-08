-- ==============================================================================
-- Provisioning Script: 04_grant_persistence_tables.sql
-- Description: Least-Privilege Grants for Milestone 11 Persistence Tables
-- Target Database: retail_sales_db
-- ==============================================================================

USE retail_sales_db;

GRANT SELECT, INSERT, UPDATE ON retail_sales_db.app_user_login_history TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT ON retail_sales_db.app_user_activity_logs TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.app_user_preferences TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.app_tenant_settings TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.tenant_dataset_file_archive TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.analytics_saved_configs TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.analytics_generated_reports TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT, UPDATE ON retail_sales_db.ml_model_registry TO 'fastapi_app'@'localhost';
GRANT SELECT, INSERT ON retail_sales_db.ml_prediction_history TO 'fastapi_app'@'localhost';

FLUSH PRIVILEGES;
