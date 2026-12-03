-- ==============================================================================
-- Migration: 003_create_pipeline_tables.sql
-- Description: Medallion Pipeline Storage: Raw Ingestion, Staging, Work, Silver
-- Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §3.3 - §3.6
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

-- 1. Dynamic File Ingestion Raw Store (Preserves 1-based source line numbers)
CREATE TABLE IF NOT EXISTS raw_dataset_uploads (
    raw_row_id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    dataset_id              VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    upload_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    source_line_no          BIGINT UNSIGNED NOT NULL, -- Physical line number in uploaded CSV/XLSX
    raw_invoice_no          VARCHAR(64)     NULL,
    raw_stock_code          VARCHAR(64)     NULL,
    raw_description         VARCHAR(500)    NULL,
    raw_quantity            VARCHAR(32)     NULL,
    raw_invoice_date        VARCHAR(32)     NULL,
    raw_unit_price          VARCHAR(32)     NULL,
    raw_customer_id         VARCHAR(32)     NULL,
    raw_country             VARCHAR(100)    NULL,
    inserted_at             DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (raw_row_id),
    UNIQUE KEY uq_raw_source_line (tenant_id, dataset_id, upload_id, source_line_no),
    KEY idx_raw_scope (tenant_id, dataset_id, upload_id)
) ENGINE=InnoDB
  ROW_FORMAT=COMPRESSED
  CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 2. Staging Table (Preserves all 5,268 duplicates via source_row_index scoping)
CREATE TABLE IF NOT EXISTS stg_retail_transactions (
    staging_row_id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    source_row_index        BIGINT UNSIGNED NOT NULL, -- Stable source occurrence index
    tenant_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    dataset_id              VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    upload_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    fencing_token           BIGINT UNSIGNED NOT NULL,
    raw_invoice_no          VARCHAR(64)     NULL,
    raw_stock_code          VARCHAR(64)     NULL,
    raw_description         VARCHAR(500)    NULL,
    raw_quantity            VARCHAR(32)     NULL,
    raw_invoice_date        VARCHAR(32)     NULL,
    raw_unit_price          VARCHAR(32)     NULL,
    raw_customer_id         VARCHAR(32)     NULL,
    raw_country             VARCHAR(100)    NULL,
    row_fingerprint         CHAR(64)        NOT NULL COLLATE utf8mb4_bin,
    is_quarantined          BOOLEAN         NOT NULL DEFAULT FALSE,
    quarantine_reason       VARCHAR(128)    NULL,
    staged_at               DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (staging_row_id),
    UNIQUE KEY uq_stg_attempt_occurrence (tenant_id, dataset_id, upload_id, source_row_index),
    KEY idx_stg_fingerprint (tenant_id, dataset_id, upload_id, row_fingerprint),
    KEY idx_stg_scope (tenant_id, dataset_id, upload_id, fencing_token),
    KEY idx_stg_quarantine (tenant_id, upload_id, is_quarantined)
) ENGINE=InnoDB
  ROW_FORMAT=COMPRESSED
  CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 3. Work Transformation Table (Bitmask validation & business domain classification)
CREATE TABLE IF NOT EXISTS work_retail_transactions (
    work_row_id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    staging_row_id          BIGINT UNSIGNED NOT NULL, -- Surrogate FK to Staging
    source_row_index        BIGINT UNSIGNED NOT NULL,
    tenant_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    dataset_id              VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    upload_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    fencing_token           BIGINT UNSIGNED NOT NULL,
    -- Conformed Parsed Data Fields
    invoice_no              VARCHAR(64)     NOT NULL,
    stock_code              VARCHAR(64)     NOT NULL,
    description             VARCHAR(500)    NULL,
    quantity                INT             NOT NULL,
    invoice_date            DATETIME        NOT NULL,
    unit_price              DECIMAL(10,2)   NOT NULL,
    customer_id             INT             NULL,     -- NULL for Guest Checkouts
    country                 VARCHAR(100)    NOT NULL,
    row_fingerprint         CHAR(64)        NOT NULL COLLATE utf8mb4_bin,
    -- Audit Classification & Masking
    transaction_type        ENUM('COMMERCIAL_SALE', 'CREDIT_NOTE', 'BAD_DEBT_ADJUSTMENT', 'SYSTEM_ADJUSTMENT', 'PROMOTIONAL_GIFT', 'INVALID_RECORD') NOT NULL,
    validation_bitmask      INT UNSIGNED    NOT NULL DEFAULT 0,
    is_valid                BOOLEAN         NOT NULL DEFAULT TRUE,
    is_guest_checkout       BOOLEAN         NOT NULL DEFAULT FALSE,
    transformed_at          DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (work_row_id),
    UNIQUE KEY uq_work_staging_link (staging_row_id),
    KEY idx_work_scope (tenant_id, dataset_id, upload_id, fencing_token),
    KEY idx_work_type (tenant_id, transaction_type),
    KEY idx_work_fingerprint (tenant_id, row_fingerprint)
) ENGINE=InnoDB
  ROW_FORMAT=COMPRESSED
  CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 4. Silver Historical Ledger Table (Immutable audited transactions)
CREATE TABLE IF NOT EXISTS silver_retail_transactions (
    silver_row_id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    tenant_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    dataset_id              VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    upload_id               VARCHAR(64)     NOT NULL COLLATE utf8mb4_bin,
    fencing_token           BIGINT UNSIGNED NOT NULL,
    source_row_index        BIGINT UNSIGNED NOT NULL,
    staging_row_id          BIGINT UNSIGNED NOT NULL,
    invoice_no              VARCHAR(64)     NOT NULL,
    stock_code              VARCHAR(64)     NOT NULL,
    description             VARCHAR(500)    NULL,
    quantity                INT             NOT NULL,
    invoice_date            DATETIME        NOT NULL,
    unit_price              DECIMAL(10,2)   NOT NULL,
    total_amount            DECIMAL(12,2)   GENERATED ALWAYS AS (quantity * unit_price) STORED,
    customer_id             INT             NULL,
    country                 VARCHAR(100)    NOT NULL,
    transaction_type        ENUM('COMMERCIAL_SALE', 'CREDIT_NOTE', 'BAD_DEBT_ADJUSTMENT', 'SYSTEM_ADJUSTMENT', 'PROMOTIONAL_GIFT') NOT NULL,
    validation_bitmask      INT UNSIGNED    NOT NULL,
    is_guest_checkout       BOOLEAN         NOT NULL DEFAULT FALSE,
    row_fingerprint         CHAR(64)        NOT NULL COLLATE utf8mb4_bin,
    committed_at            DATETIME(6)     NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (silver_row_id, tenant_id),
    KEY idx_silver_active_join (tenant_id, dataset_id, upload_id, fencing_token),
    KEY idx_silver_analytics (tenant_id, transaction_type, invoice_date),
    KEY idx_silver_customer (tenant_id, customer_id, invoice_date),
    KEY idx_silver_stock (tenant_id, stock_code)
) ENGINE=InnoDB
  ROW_FORMAT=COMPRESSED
  CHARACTER SET utf8mb4 COLLATE utf8mb4_bin
  PARTITION BY KEY (tenant_id);
