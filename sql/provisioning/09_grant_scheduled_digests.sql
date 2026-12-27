-- ==============================================================================
-- Provisioning Script: 09_grant_scheduled_digests.sql
-- Description: Least-Privilege Grants for Milestone 22B Scheduled Digests Table
-- Target Database: retail_sales_db
-- ==============================================================================

USE retail_sales_db;

GRANT SELECT, INSERT, UPDATE ON retail_sales_db.scheduled_report_digests TO 'fastapi_app'@'localhost';

FLUSH PRIVILEGES;
