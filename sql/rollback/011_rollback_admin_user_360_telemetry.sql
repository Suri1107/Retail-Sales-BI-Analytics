-- ==============================================================================
-- Rollback: 011_rollback_admin_user_360_telemetry.sql
-- Description: Milestone 20A — Safely drops only the 4 Admin User 360° Telemetry tables
-- RDBMS: MySQL 8.4 LTS
-- ==============================================================================

USE retail_sales_db;

DROP TABLE IF EXISTS admin_telemetry_audit;
DROP TABLE IF EXISTS user_dataset_output_snapshots;
DROP TABLE IF EXISTS user_tab_activity_daily;
DROP TABLE IF EXISTS user_auth_sessions;
