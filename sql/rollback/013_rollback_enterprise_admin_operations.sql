-- ==============================================================================
-- Rollback: 013_rollback_enterprise_admin_operations.sql
-- Description: Milestone 21A — Safely drops only the 5 Enterprise Admin Ops tables
-- RDBMS: MySQL 8.4 LTS
-- ==============================================================================

USE retail_sales_db;

DROP TABLE IF EXISTS admin_announcements;
DROP TABLE IF EXISTS admin_workspace_quotas;
DROP TABLE IF EXISTS user_action_events;
DROP TABLE IF EXISTS admin_api_request_metrics_hourly;
DROP TABLE IF EXISTS admin_alerts;
