-- ==============================================================================
-- Migration: 007_create_persistence_architecture.sql
-- Description: Milestone 11 Complete Data Persistence Architecture
--   - User login history, activity audit logs, user preferences, tenant settings
--   - Original uploaded dataset file archive metadata
--   - Saved analytics configurations & generated report snapshots
--   - ML model registry & ML prediction history
-- RDBMS: MySQL 8.4 LTS
-- Safeguards: Strictly additive. Never modifies retail_transactions,
--             silver_retail_transactions, or baseline v_gold_* views.
-- ==============================================================================

USE retail_sales_db;

-- 1. User Login History
CREATE TABLE IF NOT EXISTS app_user_login_history (
    login_id        BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id       VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    user_id         VARCHAR(64)     NULL COLLATE utf8mb4_bin,
    email           VARCHAR(255)    NOT NULL COLLATE utf8mb4_bin,
    login_status    ENUM('SUCCESS', 'FAILED_CREDENTIALS', 'ACCOUNT_DISABLED', 'TENANT_DISABLED') NOT NULL,
    failure_reason  VARCHAR(255)    NULL,
    ip_address      VARCHAR(64)     NULL,
    user_agent      VARCHAR(512)    NULL,
    logged_at       DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (login_id),
    KEY idx_login_hist_tenant_time (tenant_id, logged_at),
    KEY idx_login_hist_user (user_id, logged_at),
    CONSTRAINT fk_lh_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 2. User Activity Audit Logs (Append-only)
CREATE TABLE IF NOT EXISTS app_user_activity_logs (
    activity_id     BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id       VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    user_id         VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    user_role       VARCHAR(32)     NOT NULL COLLATE utf8mb4_bin,
    action_type     VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    resource_type   VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    resource_id     VARCHAR(128)    NULL COLLATE utf8mb4_bin,
    details_json    JSON            NULL,
    ip_address      VARCHAR(64)     NULL,
    created_at      DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (activity_id),
    KEY idx_act_tenant_time (tenant_id, created_at),
    KEY idx_act_user_time (tenant_id, user_id, created_at),
    KEY idx_act_type (tenant_id, action_type),
    CONSTRAINT fk_act_log_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 3. User-Specific Dashboard Preferences
CREATE TABLE IF NOT EXISTS app_user_preferences (
    tenant_id           VARCHAR(64) NOT NULL COLLATE utf8mb4_bin,
    user_id             VARCHAR(64) NOT NULL COLLATE utf8mb4_bin,
    default_tab         VARCHAR(64) NOT NULL DEFAULT 'overview',
    default_date_range  VARCHAR(64) NOT NULL DEFAULT 'LAST_30_DAYS',
    default_sort_by     VARCHAR(64) NOT NULL DEFAULT 'net_revenue',
    filters_json        JSON        NULL,
    ui_settings_json    JSON        NULL,
    updated_at          DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id, user_id),
    CONSTRAINT fk_pref_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_pref_user FOREIGN KEY (user_id) REFERENCES app_users (user_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 4. Tenant-Specific Settings
CREATE TABLE IF NOT EXISTS app_tenant_settings (
    tenant_id           VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    default_currency    VARCHAR(16)     NOT NULL DEFAULT 'GBP',
    timezone            VARCHAR(64)     NOT NULL DEFAULT 'UTC',
    retention_days      INT UNSIGNED    NOT NULL DEFAULT 365,
    max_upload_mb       INT UNSIGNED    NOT NULL DEFAULT 50,
    settings_json       JSON            NULL,
    updated_by_user     VARCHAR(64)     NULL COLLATE utf8mb4_bin,
    updated_at          DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id),
    CONSTRAINT fk_tset_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 5. Dataset Original File Archive Metadata (Physical files stored under storage/uploads/ outside Git)
CREATE TABLE IF NOT EXISTS tenant_dataset_file_archive (
    archive_id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    dataset_id              VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    upload_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    fencing_token           BIGINT UNSIGNED NOT NULL,
    original_file_name      VARCHAR(255)    NOT NULL,
    storage_relative_path   VARCHAR(512)    NOT NULL,
    file_sha256             CHAR(64)        NOT NULL COLLATE utf8mb4_bin,
    file_size_bytes         BIGINT UNSIGNED NOT NULL,
    mime_type               VARCHAR(128)    NULL,
    uploaded_by_user        VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    archived_at             DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (archive_id),
    UNIQUE KEY uq_archive_upload_token (tenant_id, dataset_id, upload_id, fencing_token),
    KEY idx_archive_sha (tenant_id, file_sha256),
    CONSTRAINT fk_arch_registry FOREIGN KEY (tenant_id, dataset_id, upload_id)
        REFERENCES tenant_dataset_upload_registry (tenant_id, dataset_id, upload_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 6. Saved Analytics Configurations
CREATE TABLE IF NOT EXISTS analytics_saved_configs (
    config_id       BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id       VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    user_id         VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    config_name     VARCHAR(128)    NOT NULL,
    section_tab     VARCHAR(64)     NOT NULL,
    filters_json    JSON            NOT NULL,
    is_shared       BOOLEAN         NOT NULL DEFAULT FALSE,
    created_at      DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at      DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (config_id),
    UNIQUE KEY uq_saved_cfg_name (tenant_id, user_id, config_name),
    KEY idx_saved_cfg_tenant (tenant_id, section_tab),
    CONSTRAINT fk_cfg_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_cfg_user FOREIGN KEY (user_id) REFERENCES app_users (user_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 7. Generated Reports History & Snapshots
CREATE TABLE IF NOT EXISTS analytics_generated_reports (
    report_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    tenant_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    dataset_id              VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    active_upload_id        VARCHAR(64)     NULL COLLATE utf8mb4_bin,
    active_fencing_token    BIGINT UNSIGNED NULL,
    generated_by_user       VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    report_type             ENUM('FINANCIAL_STATEMENT', 'AUDIT_LINEAGE', 'DATA_QUALITY_SUMMARY', 'EXECUTIVE_OVERVIEW') NOT NULL,
    report_title            VARCHAR(255)    NOT NULL,
    parameters_json         JSON            NULL,
    snapshot_metrics_json   JSON            NOT NULL,
    storage_relative_path   VARCHAR(512)    NULL,
    file_sha256             CHAR(64)        NULL COLLATE utf8mb4_bin,
    generated_at            DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (report_id),
    KEY idx_rpt_tenant_time (tenant_id, generated_at),
    KEY idx_rpt_user (tenant_id, generated_by_user),
    CONSTRAINT fk_rpt_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 8. Machine Learning Model Registry & Training Metadata
CREATE TABLE IF NOT EXISTS ml_model_registry (
    model_version_id            VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    tenant_id                   VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    model_name                  ENUM('CUSTOMER_SEGMENTATION', 'SALES_FORECAST', 'PURCHASE_PROPENSITY', 'PRODUCT_RECOMMENDATION') NOT NULL,
    version_tag                 VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    algorithm                   VARCHAR(128)    NOT NULL,
    is_heuristic                BOOLEAN         NOT NULL DEFAULT FALSE,
    artifact_relative_path      VARCHAR(512)    NULL,
    artifact_sha256             CHAR(64)        NULL COLLATE utf8mb4_bin,
    training_dataset_upload_id  VARCHAR(64)     NULL COLLATE utf8mb4_bin,
    training_fencing_token      BIGINT UNSIGNED NULL,
    hyperparameters_json        JSON            NULL,
    evaluation_metrics_json     JSON            NULL,
    training_notes              TEXT            NULL,
    training_status             ENUM('REGISTERED', 'ACTIVE', 'ARCHIVED', 'FAILED') NOT NULL DEFAULT 'REGISTERED',
    is_active                   BOOLEAN         NOT NULL DEFAULT FALSE,
    trained_by_user             VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    trained_at                  DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (model_version_id),
    UNIQUE KEY uq_ml_ver (tenant_id, model_name, version_tag),
    KEY idx_ml_active (tenant_id, model_name, is_active),
    CONSTRAINT fk_ml_reg_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 9. Machine Learning Prediction History
CREATE TABLE IF NOT EXISTS ml_prediction_history (
    prediction_id           VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    tenant_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    model_version_id        VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    requested_by_user       VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    prediction_type         ENUM('SEGMENTATION', 'FORECAST', 'PURCHASE_PREDICTION', 'RECOMMENDATIONS') NOT NULL,
    input_params_json       JSON            NULL,
    output_summary_json     JSON            NOT NULL,
    latency_ms              DECIMAL(10,2)   NULL,
    dataset_upload_id       VARCHAR(64)     NULL COLLATE utf8mb4_bin,
    dataset_fencing_token   BIGINT UNSIGNED NULL,
    created_at              DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (prediction_id),
    KEY idx_pred_tenant_time (tenant_id, created_at),
    KEY idx_pred_model (model_version_id),
    CONSTRAINT fk_pred_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_pred_model FOREIGN KEY (model_version_id) REFERENCES ml_model_registry (model_version_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- Seed default tenant settings for TENANT_DEFAULT if absent
INSERT INTO app_tenant_settings (tenant_id, default_currency, timezone, retention_days, max_upload_mb, settings_json)
SELECT 'TENANT_DEFAULT', 'GBP', 'UTC', 365, 50, JSON_OBJECT('auto_archive_uploads', TRUE, 'enforce_3stage_audit', TRUE)
WHERE EXISTS (SELECT 1 FROM app_tenants WHERE tenant_id = 'TENANT_DEFAULT')
  AND NOT EXISTS (SELECT 1 FROM app_tenant_settings WHERE tenant_id = 'TENANT_DEFAULT');

-- Seed baseline heuristic model versions in registry for full prediction provenance
INSERT IGNORE INTO ml_model_registry (
    model_version_id, tenant_id, model_name, version_tag, algorithm, is_heuristic,
    training_dataset_upload_id, training_fencing_token, hyperparameters_json, evaluation_metrics_json,
    training_notes, training_status, is_active, trained_by_user
) VALUES
(
    'MDL_SEG_HEURISTIC_V1', 'TENANT_DEFAULT', 'CUSTOMER_SEGMENTATION', 'v1.0.0-heuristic',
    'Rule-Based RFM Threshold Clustering', TRUE, 'UPL_LEGACY_BRONZE_001', 1,
    JSON_OBJECT('anchor_date', '2011-12-10', 'clusters', 6),
    JSON_OBJECT('note', 'Preliminary deterministic heuristic baseline; not a trained ML model'),
    'Preliminary RFM heuristic segmentation baseline', 'ACTIVE', TRUE, 'SYSTEM_SEED'
),
(
    'MDL_FC_HEURISTIC_V1', 'TENANT_DEFAULT', 'SALES_FORECAST', 'v1.0.0-heuristic',
    'Rolling 60-Day Moving Average & Weekday Seasonality Heuristic', TRUE, 'UPL_LEGACY_BRONZE_001', 1,
    JSON_OBJECT('lookback_days', 60, 'sunday_factor', 0.70, 'weekday_factor', 1.05, 'ci_band_pct', 0.15),
    JSON_OBJECT('note', 'Preliminary statistical heuristic baseline; not a trained ML model'),
    'Preliminary sales forecast heuristic baseline', 'ACTIVE', TRUE, 'SYSTEM_SEED'
),
(
    'MDL_PROP_HEURISTIC_V1', 'TENANT_DEFAULT', 'PURCHASE_PROPENSITY', 'v1.0.0-heuristic',
    'Additive RFM Propensity & Churn Risk Heuristic', TRUE, 'UPL_LEGACY_BRONZE_001', 1,
    JSON_OBJECT('base_score', 0.50, 'anchor_date', '2011-12-10'),
    JSON_OBJECT('note', 'Preliminary deterministic propensity heuristic; not a trained ML model'),
    'Preliminary purchase propensity heuristic baseline', 'ACTIVE', TRUE, 'SYSTEM_SEED'
),
(
    'MDL_REC_HEURISTIC_V1', 'TENANT_DEFAULT', 'PRODUCT_RECOMMENDATION', 'v1.0.0-heuristic',
    'Co-Purchase Affinity Lookup with Top-Seller Velocity Fallback', TRUE, 'UPL_LEGACY_BRONZE_001', 1,
    JSON_OBJECT('max_execution_time_ms', 2000, 'fallback', 'TOP_SELLER_VELOCITY'),
    JSON_OBJECT('note', 'Preliminary affinity/velocity heuristic; not a trained ML model'),
    'Preliminary recommendation heuristic baseline', 'ACTIVE', TRUE, 'SYSTEM_SEED'
);
