-- ==============================================================================
-- Migration: 002_create_concurrency_registries.sql
-- Description: Three-Level Concurrency & Upload Manifest Registry (L1, L2, L3)
-- Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §3.2
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

-- Level 1 Lock Target: Attempt registry and worker lease tracking
CREATE TABLE IF NOT EXISTS tenant_dataset_upload_registry (
    tenant_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    dataset_id              VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    upload_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    worker_id               VARCHAR(128)    NOT NULL COLLATE utf8mb4_bin,
    current_fencing_token   BIGINT UNSIGNED NOT NULL,
    lease_expires_at        DATETIME(6)     NOT NULL,
    upload_source_type      ENUM('LEGACY_BRONZE', 'DYNAMIC_CSV', 'DYNAMIC_XLSX') NOT NULL,
    source_file_name        VARCHAR(255)    NULL,
    source_file_size_bytes  BIGINT UNSIGNED NULL,
    created_at              DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at              DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id, dataset_id, upload_id),
    KEY idx_registry_lease (lease_expires_at),
    CONSTRAINT fk_reg_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- Level 2 Lock Target: Audit manifest and 3-stage validation results
CREATE TABLE IF NOT EXISTS tenant_dataset_prepared_manifest (
    tenant_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    dataset_id              VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    upload_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    fencing_token           BIGINT UNSIGNED NOT NULL,
    status                  ENUM('INITIALIZING', 'PREPARED', 'COMMITTED', 'ACTIVE', 'SUPERSEDED', 'FAILED', 'PURGED') NOT NULL DEFAULT 'INITIALIZING',
    total_raw_record_count  BIGINT UNSIGNED NOT NULL DEFAULT 0,
    staged_record_count     BIGINT UNSIGNED NOT NULL DEFAULT 0,
    valid_work_record_count BIGINT UNSIGNED NOT NULL DEFAULT 0,
    quarantine_record_count BIGINT UNSIGNED NOT NULL DEFAULT 0,
    invalid_record_count    BIGINT UNSIGNED NOT NULL DEFAULT 0,
    commercial_sale_count   BIGINT UNSIGNED NOT NULL DEFAULT 0,
    credit_note_count       BIGINT UNSIGNED NOT NULL DEFAULT 0,
    bad_debt_count          BIGINT UNSIGNED NOT NULL DEFAULT 0,
    system_adj_count        BIGINT UNSIGNED NOT NULL DEFAULT 0,
    promotional_gift_count  BIGINT UNSIGNED NOT NULL DEFAULT 0,
    stage1_reconciled       BOOLEAN         NOT NULL DEFAULT FALSE,
    stage2_reconciled       BOOLEAN         NOT NULL DEFAULT FALSE,
    stage3_reconciled       BOOLEAN         NOT NULL DEFAULT FALSE,
    reconciliation_notes    TEXT            NULL,
    prepared_at             DATETIME(6)     NULL,
    committed_at            DATETIME(6)     NULL,
    activated_at            DATETIME(6)     NULL,
    superseded_at           DATETIME(6)     NULL,
    purged_at               DATETIME(6)     NULL,
    PRIMARY KEY (tenant_id, dataset_id, upload_id, fencing_token),
    KEY idx_manifest_status (tenant_id, dataset_id, status),
    CONSTRAINT fk_man_registry FOREIGN KEY (tenant_id, dataset_id, upload_id) 
        REFERENCES tenant_dataset_upload_registry (tenant_id, dataset_id, upload_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- Level 3 Lock Target: Active dataset pointer for query routing
CREATE TABLE IF NOT EXISTS tenant_dataset_active_version (
    tenant_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    dataset_id              VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    active_upload_id        VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    active_fencing_token    BIGINT UNSIGNED NOT NULL,
    activated_by_user       VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    activated_at            DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id, dataset_id),
    KEY idx_active_version_pointer (tenant_id, dataset_id, active_upload_id, active_fencing_token),
    CONSTRAINT fk_act_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
