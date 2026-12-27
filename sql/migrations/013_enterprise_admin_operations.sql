-- ==============================================================================
-- Migration: 013_enterprise_admin_operations.sql
-- Description: Milestone 21A — Enterprise Admin Operations Schema
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

-- 1. Admin Operational Alerts
CREATE TABLE IF NOT EXISTS admin_alerts (
    alert_id            VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    severity            ENUM('INFO', 'WARNING', 'CRITICAL') NOT NULL,
    category            ENUM('SECURITY', 'DATA_QUALITY', 'INGESTION', 'PERFORMANCE', 'AI_ML', 'QUOTA') NOT NULL,
    title               VARCHAR(160)  NOT NULL,
    message             TEXT          NOT NULL,
    user_id             VARCHAR(64)   NULL COLLATE utf8mb4_bin,
    tenant_id           VARCHAR(64)   NULL COLLATE utf8mb4_bin,
    dataset_version_id  VARCHAR(64)   NULL COLLATE utf8mb4_bin,
    status              ENUM('OPEN', 'ACKNOWLEDGED', 'RESOLVED') NOT NULL DEFAULT 'OPEN',
    resolved_by_email   VARCHAR(255)  NULL COLLATE utf8mb4_bin,
    created_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    resolved_at         DATETIME(6)   NULL,
    PRIMARY KEY (alert_id),
    KEY idx_aa_status_sev_created (status, severity, created_at DESC)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 2. Hourly Aggregated API Request & Latency Metrics
CREATE TABLE IF NOT EXISTS admin_api_request_metrics_hourly (
    metric_hour         DATETIME      NOT NULL,
    method              VARCHAR(10)   NOT NULL COLLATE utf8mb4_bin,
    route_pattern       VARCHAR(160)  NOT NULL COLLATE utf8mb4_bin,
    request_count       INT UNSIGNED  NOT NULL DEFAULT 0,
    error_4xx_count     INT UNSIGNED  NOT NULL DEFAULT 0,
    error_5xx_count     INT UNSIGNED  NOT NULL DEFAULT 0,
    total_latency_ms    BIGINT UNSIGNED NOT NULL DEFAULT 0,
    max_latency_ms      INT UNSIGNED  NOT NULL DEFAULT 0,
    PRIMARY KEY (metric_hour, method, route_pattern)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 3. Granular User Action Telemetry Events
CREATE TABLE IF NOT EXISTS user_action_events (
    event_id            VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    user_id             VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    action_type         ENUM(
        'EXPORT_CSV',
        'EXPORT_XLSX',
        'EXPORT_PDF',
        'AI_QUERY',
        'ML_PREDICT',
        'DATASET_UPLOAD',
        'DATASET_ACTIVATE',
        'DATASET_DELETE',
        'FILTER_APPLY'
    ) NOT NULL,
    target_ref          VARCHAR(160)  NULL COLLATE utf8mb4_bin,
    meta_json           JSON          NULL,
    created_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (event_id),
    KEY idx_uae_user_created (user_id, created_at DESC),
    KEY idx_uae_action_created (action_type, created_at DESC),
    CONSTRAINT fk_uae_user FOREIGN KEY (user_id) REFERENCES app_users (user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_uae_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 4. Per-User Workspace Quotas & Suspension State
CREATE TABLE IF NOT EXISTS admin_workspace_quotas (
    user_id             VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    max_datasets        INT UNSIGNED  NOT NULL DEFAULT 25,
    max_storage_mb      INT UNSIGNED  NOT NULL DEFAULT 500,
    used_storage_mb     DECIMAL(12,2) NOT NULL DEFAULT 0.00,
    daily_ai_limit      INT UNSIGNED  NOT NULL DEFAULT 100,
    is_suspended        BOOLEAN       NOT NULL DEFAULT FALSE,
    suspension_reason   VARCHAR(255)  NULL,
    updated_by_email    VARCHAR(255)  NULL COLLATE utf8mb4_bin,
    updated_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (user_id),
    KEY idx_awq_tenant (tenant_id),
    CONSTRAINT fk_awq_user FOREIGN KEY (user_id) REFERENCES app_users (user_id) ON DELETE RESTRICT,
    CONSTRAINT fk_awq_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 5. Platform-Wide Admin Announcements
CREATE TABLE IF NOT EXISTS admin_announcements (
    announcement_id     VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    title               VARCHAR(160)  NOT NULL,
    body                TEXT          NOT NULL,
    level               ENUM('INFO', 'WARNING', 'MAINTENANCE') NOT NULL DEFAULT 'INFO',
    is_active           BOOLEAN       NOT NULL DEFAULT TRUE,
    starts_at           DATETIME(6)   NULL,
    ends_at             DATETIME(6)   NULL,
    created_by_email    VARCHAR(255)  NOT NULL COLLATE utf8mb4_bin,
    created_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (announcement_id),
    KEY idx_aan_active_window (is_active, starts_at, ends_at)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
