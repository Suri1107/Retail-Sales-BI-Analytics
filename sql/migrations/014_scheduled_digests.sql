-- ==============================================================================
-- Migration: 014_scheduled_digests.sql
-- Description: Milestone 22B — Scheduled Executive/Admin Report Digests
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

CREATE TABLE IF NOT EXISTS scheduled_report_digests (
    digest_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    owner_user_id       VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    title               VARCHAR(160)  NOT NULL,
    digest_type         ENUM('EXECUTIVE_BI', 'ADMIN_OPS') NOT NULL,
    frequency           ENUM('DAILY', 'WEEKLY', 'MONTHLY') NOT NULL,
    file_format         ENUM('PDF', 'XLSX', 'CSV') NOT NULL DEFAULT 'CSV',
    recipient_email     VARCHAR(255)  NOT NULL COLLATE utf8mb4_bin,
    is_active           BOOLEAN       NOT NULL DEFAULT TRUE,
    last_run_at         DATETIME(6)   NULL,
    next_run_at         DATETIME(6)   NULL,
    created_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (digest_id),
    KEY idx_srd_owner_active (owner_user_id, is_active),
    CONSTRAINT fk_srd_owner_user FOREIGN KEY (owner_user_id) REFERENCES app_users (user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_srd_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
