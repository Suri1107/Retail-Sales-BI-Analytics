-- ==============================================================================
-- Migration: 011_admin_user_360_telemetry.sql
-- Description: Milestone 20A — Admin User 360° Telemetry Additive Schema
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

-- 1. User Authentication Session Telemetry
CREATE TABLE IF NOT EXISTS user_auth_sessions (
    session_id          VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    user_id             VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    workspace_id        VARCHAR(64)   NULL COLLATE utf8mb4_bin,
    signed_in_at        DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    signed_out_at       DATETIME(6)   NULL,
    last_seen_at        DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    logout_reason       ENUM('MANUAL', 'EXPIRED', 'REVOKED', 'UNKNOWN') NOT NULL DEFAULT 'UNKNOWN',
    ip_prefix           VARCHAR(64)   NULL,
    user_agent          VARCHAR(512)  NULL,
    PRIMARY KEY (session_id),
    KEY idx_uas_user_signed_in (user_id, signed_in_at DESC),
    KEY idx_uas_tenant_signed_in (tenant_id, signed_in_at DESC),
    CONSTRAINT fk_uas_user FOREIGN KEY (user_id) REFERENCES app_users (user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_uas_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 2. Daily Aggregated User Tab & Sub-Tab Activity Telemetry
CREATE TABLE IF NOT EXISTS user_tab_activity_daily (
    activity_date       DATE          NOT NULL,
    user_id             VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    tab_key             VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    subtab_key          VARCHAR(64)   NOT NULL DEFAULT '' COLLATE utf8mb4_bin,
    open_count          INT UNSIGNED  NOT NULL DEFAULT 1,
    total_dwell_ms      BIGINT UNSIGNED NOT NULL DEFAULT 0,
    last_opened_at      DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (activity_date, user_id, tenant_id, tab_key, subtab_key),
    KEY idx_utad_user_date (user_id, activity_date DESC),
    CONSTRAINT fk_utad_user FOREIGN KEY (user_id) REFERENCES app_users (user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_utad_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 3. User Dataset Output & Analytics Snapshots
CREATE TABLE IF NOT EXISTS user_dataset_output_snapshots (
    snapshot_id         VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    user_id             VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    dataset_version_id  VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    upload_id           VARCHAR(64)   NULL COLLATE utf8mb4_bin,
    filename            VARCHAR(255)  NOT NULL,
    file_format         VARCHAR(32)   NOT NULL,
    file_size_bytes     BIGINT UNSIGNED NULL,
    raw_row_count       BIGINT UNSIGNED NOT NULL DEFAULT 0,
    silver_row_count    BIGINT UNSIGNED NOT NULL DEFAULT 0,
    quarantine_row_count BIGINT UNSIGNED NOT NULL DEFAULT 0,
    date_range_start    DATE          NULL,
    date_range_end      DATE          NULL,
    total_revenue_gbp   DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    schema_json         JSON          NULL,
    sample_rows_json    JSON          NULL,
    kpi_summary_json    JSON          NULL,
    chart_payload_json  JSON          NULL,
    captured_at         DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (snapshot_id),
    UNIQUE KEY uq_user_dataset_version (user_id, dataset_version_id),
    KEY idx_udos_tenant_captured (tenant_id, captured_at DESC),
    CONSTRAINT fk_udos_user FOREIGN KEY (user_id) REFERENCES app_users (user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_udos_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 4. Administrative Telemetry Inspection Audit Log
CREATE TABLE IF NOT EXISTS admin_telemetry_audit (
    event_id            VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    admin_user_id       VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    target_user_id      VARCHAR(64)   NULL COLLATE utf8mb4_bin,
    action              VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    meta_json           JSON          NULL,
    created_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (event_id),
    KEY idx_ata_admin_created (admin_user_id, created_at DESC),
    KEY idx_ata_target_created (target_user_id, created_at DESC),
    CONSTRAINT fk_ata_admin_user FOREIGN KEY (admin_user_id) REFERENCES app_users (user_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
