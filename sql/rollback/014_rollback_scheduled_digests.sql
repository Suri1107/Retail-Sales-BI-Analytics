-- ==============================================================================
-- Rollback: 014_rollback_scheduled_digests.sql
-- Description: Milestone 22B — Safely drops scheduled_report_digests
-- RDBMS: MySQL 8.4 LTS
-- ==============================================================================

USE retail_sales_db;

DROP TABLE IF EXISTS scheduled_report_digests;
