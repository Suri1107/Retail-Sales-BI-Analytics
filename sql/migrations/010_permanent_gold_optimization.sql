-- ==============================================================================
-- Migration: 010_permanent_gold_optimization.sql
-- Milestone: 17D — Permanent Dashboard & Gold Layer Performance Optimization
-- Description:
--   1. Creates tenant-isolated, dataset-versioned pre-aggregated Gold summary
--      tables (gold_agg_*) keyed by (tenant_id, dataset_id, upload_id, fencing_token).
--   2. sp_refresh_tenant_gold_summaries() atomically refreshes the 6 CORE
--      summaries synchronously (sub-second to a few seconds).
--   3. sp_refresh_tenant_affinity_chunk() computes full SKU product affinity
--      as a separate, resumable, chunked background job tracked in
--      gold_agg_affinity_job_status so incomplete affinity is never served.
--   4. View switching is isolated in 010b_switch_gold_views.sql.
--   Requires EXPLICIT USER APPROVAL before live execution on retail_sales_db.
-- ==============================================================================

USE retail_sales_db;

-- ------------------------------------------------------------------------------
-- 1. Versioned Pre-Aggregated Gold Summary Tables
-- ------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS gold_agg_sales_overview (
    tenant_id           VARCHAR(64) NOT NULL,
    dataset_id          VARCHAR(64) NOT NULL,
    upload_id           VARCHAR(64) NOT NULL,
    fencing_token       BIGINT UNSIGNED NOT NULL,
    total_orders        BIGINT NOT NULL DEFAULT 0,
    total_customers     BIGINT NOT NULL DEFAULT 0,
    guest_orders        BIGINT NOT NULL DEFAULT 0,
    total_units_sold    BIGINT NOT NULL DEFAULT 0,
    gross_sales         DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    credit_note_refunds DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    net_sales           DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    average_order_value DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    return_rate_pct     DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    refreshed_at        DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id, dataset_id, upload_id, fencing_token)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS gold_agg_daily_sales (
    tenant_id                VARCHAR(64) NOT NULL,
    dataset_id               VARCHAR(64) NOT NULL,
    upload_id                VARCHAR(64) NOT NULL,
    fencing_token            BIGINT UNSIGNED NOT NULL,
    sales_date               DATE NOT NULL,
    total_invoices           BIGINT NOT NULL DEFAULT 0,
    total_customers          BIGINT NOT NULL DEFAULT 0,
    total_units_sold         BIGINT NOT NULL DEFAULT 0,
    gross_commercial_revenue DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    credit_note_refunds      DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    net_commercial_revenue   DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    average_order_value      DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    PRIMARY KEY (tenant_id, dataset_id, upload_id, fencing_token, sales_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS gold_agg_monthly_trends (
    tenant_id                VARCHAR(64) NOT NULL,
    dataset_id               VARCHAR(64) NOT NULL,
    upload_id                VARCHAR(64) NOT NULL,
    fencing_token            BIGINT UNSIGNED NOT NULL,
    sales_year               INT NOT NULL,
    sales_month              INT NOT NULL,
    year_month_label         VARCHAR(7) NOT NULL,
    total_invoices           BIGINT NOT NULL DEFAULT 0,
    total_customers          BIGINT NOT NULL DEFAULT 0,
    total_units_sold         BIGINT NOT NULL DEFAULT 0,
    gross_commercial_revenue DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    credit_note_refunds      DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    net_commercial_revenue   DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    average_order_value      DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    PRIMARY KEY (tenant_id, dataset_id, upload_id, fencing_token, sales_year, sales_month)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS gold_agg_product_performance (
    tenant_id               VARCHAR(64) NOT NULL,
    dataset_id              VARCHAR(64) NOT NULL,
    upload_id               VARCHAR(64) NOT NULL,
    fencing_token           BIGINT UNSIGNED NOT NULL,
    stock_code              VARCHAR(64) NOT NULL,
    description             VARCHAR(255) NOT NULL DEFAULT '',
    total_quantity_sold     BIGINT NOT NULL DEFAULT 0,
    gross_revenue           DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    total_quantity_refunded BIGINT NOT NULL DEFAULT 0,
    refund_value            DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    net_revenue             DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    orders_count            BIGINT NOT NULL DEFAULT 0,
    average_selling_price   DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    PRIMARY KEY (tenant_id, dataset_id, upload_id, fencing_token, stock_code, description),
    KEY idx_gold_prod_net (tenant_id, dataset_id, upload_id, fencing_token, net_revenue DESC),
    KEY idx_gold_prod_gross (tenant_id, dataset_id, upload_id, fencing_token, gross_revenue DESC),
    KEY idx_gold_prod_qty (tenant_id, dataset_id, upload_id, fencing_token, total_quantity_sold DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS gold_agg_customer_rfm (
    tenant_id             VARCHAR(64) NOT NULL,
    dataset_id            VARCHAR(64) NOT NULL,
    upload_id             VARCHAR(64) NOT NULL,
    fencing_token         BIGINT UNSIGNED NOT NULL,
    customer_key          VARCHAR(64) NOT NULL,
    customer_id           BIGINT NULL,
    first_purchase_date   DATETIME NULL,
    last_purchase_date    DATETIME NULL,
    total_orders          BIGINT NOT NULL DEFAULT 0,
    is_repeat_customer    TINYINT(1) NOT NULL DEFAULT 0,
    total_units_purchased BIGINT NOT NULL DEFAULT 0,
    total_monetary_value  DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    total_refunds         DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    net_monetary_value    DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    return_rate_pct       DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    PRIMARY KEY (tenant_id, dataset_id, upload_id, fencing_token, customer_key),
    KEY idx_gold_cust_net (tenant_id, dataset_id, upload_id, fencing_token, net_monetary_value DESC),
    KEY idx_gold_cust_repeat (tenant_id, dataset_id, upload_id, fencing_token, is_repeat_customer, net_monetary_value DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS gold_agg_country_performance (
    tenant_id           VARCHAR(64) NOT NULL,
    dataset_id          VARCHAR(64) NOT NULL,
    upload_id           VARCHAR(64) NOT NULL,
    fencing_token       BIGINT UNSIGNED NOT NULL,
    country             VARCHAR(128) NOT NULL,
    total_orders        BIGINT NOT NULL DEFAULT 0,
    total_customers     BIGINT NOT NULL DEFAULT 0,
    total_units_sold    BIGINT NOT NULL DEFAULT 0,
    gross_revenue       DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    refund_value        DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    net_revenue         DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    average_order_value DECIMAL(18,2) NOT NULL DEFAULT 0.00,
    PRIMARY KEY (tenant_id, dataset_id, upload_id, fencing_token, country),
    KEY idx_gold_country_gross (tenant_id, dataset_id, upload_id, fencing_token, gross_revenue DESC),
    KEY idx_gold_country_net (tenant_id, dataset_id, upload_id, fencing_token, net_revenue DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS gold_agg_product_affinity (
    tenant_id         VARCHAR(64) NOT NULL,
    dataset_id        VARCHAR(64) NOT NULL,
    upload_id         VARCHAR(64) NOT NULL,
    fencing_token     BIGINT UNSIGNED NOT NULL,
    item_a            VARCHAR(64) NOT NULL,
    item_b            VARCHAR(64) NOT NULL,
    co_purchase_count BIGINT NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant_id, dataset_id, upload_id, fencing_token, item_a, item_b),
    KEY idx_gold_affinity_cnt (tenant_id, dataset_id, upload_id, fencing_token, co_purchase_count DESC)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

CREATE TABLE IF NOT EXISTS gold_agg_affinity_job_status (
    tenant_id          VARCHAR(64) NOT NULL,
    dataset_id         VARCHAR(64) NOT NULL,
    upload_id          VARCHAR(64) NOT NULL,
    fencing_token      BIGINT UNSIGNED NOT NULL,
    status             ENUM('PENDING','RUNNING','COMPLETED','FAILED') NOT NULL DEFAULT 'PENDING',
    total_invoices     BIGINT NOT NULL DEFAULT 0,
    processed_invoices BIGINT NOT NULL DEFAULT 0,
    last_invoice_no    VARCHAR(64) NOT NULL DEFAULT '',
    pairs_upserted     BIGINT NOT NULL DEFAULT 0,
    error_message      VARCHAR(500) NULL,
    started_at         DATETIME(6) NULL,
    completed_at       DATETIME(6) NULL,
    updated_at         DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id, dataset_id, upload_id, fencing_token)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin;

-- ------------------------------------------------------------------------------
-- 2. Synchronous Core Summary Refresh Procedure (6 Core Views Only)
-- ------------------------------------------------------------------------------
DROP PROCEDURE IF EXISTS sp_refresh_tenant_gold_summaries;

DELIMITER $$
CREATE DEFINER = 'gold_view_definer'@'localhost' PROCEDURE sp_refresh_tenant_gold_summaries(
    IN p_tenant_id     VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin,
    IN p_dataset_id    VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin,
    IN p_upload_id     VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin,
    IN p_fencing_token BIGINT UNSIGNED
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_target_upload VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
    DECLARE v_target_token  BIGINT UNSIGNED;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    IF p_tenant_id IS NULL OR p_tenant_id <> (fn_get_effective_tenant() COLLATE utf8mb4_bin) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Tenant mismatch in sp_refresh_tenant_gold_summaries.',
                MYSQL_ERRNO = 45213;
    END IF;

    SET v_target_upload = p_upload_id;
    SET v_target_token  = p_fencing_token;

    IF v_target_upload IS NULL OR v_target_token IS NULL THEN
        SELECT active_upload_id, active_fencing_token
          INTO v_target_upload, v_target_token
          FROM tenant_dataset_active_version
         WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
         LIMIT 1;
    END IF;

    IF v_target_upload IS NOT NULL THEN
        START TRANSACTION;

        DELETE FROM gold_agg_sales_overview
         WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
           AND upload_id = v_target_upload AND fencing_token = v_target_token;

        INSERT INTO gold_agg_sales_overview (
            tenant_id, dataset_id, upload_id, fencing_token,
            total_orders, total_customers, guest_orders, total_units_sold,
            gross_sales, credit_note_refunds, net_sales, average_order_value, return_rate_pct
        )
        SELECT
            sr.tenant_id, p_dataset_id, v_target_upload, v_target_token,
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END),
            COUNT(DISTINCT sr.customer_id),
            COUNT(DISTINCT CASE WHEN sr.is_guest_checkout = TRUE THEN sr.invoice_no END),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END), 0.00),
            CASE WHEN COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) > 0
                 THEN ROUND(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END) / COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END), 2)
                 ELSE 0.00 END,
            CASE WHEN SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END) > 0
                 THEN ROUND(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END) / SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END) * 100.0, 2)
                 ELSE 0.00 END
        FROM silver_retail_transactions sr
        WHERE sr.tenant_id = p_tenant_id
          AND sr.dataset_id = p_dataset_id
          AND sr.upload_id = v_target_upload
          AND sr.fencing_token = v_target_token
        GROUP BY sr.tenant_id;

        DELETE FROM gold_agg_daily_sales
         WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
           AND upload_id = v_target_upload AND fencing_token = v_target_token;

        INSERT INTO gold_agg_daily_sales
        SELECT
            sr.tenant_id, p_dataset_id, v_target_upload, v_target_token,
            DATE(sr.invoice_date),
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END),
            COUNT(DISTINCT sr.customer_id),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END), 0.00),
            CASE WHEN COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) > 0
                 THEN ROUND(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END) / COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END), 2)
                 ELSE 0.00 END
        FROM silver_retail_transactions sr
        WHERE sr.tenant_id = p_tenant_id
          AND sr.dataset_id = p_dataset_id
          AND sr.upload_id = v_target_upload
          AND sr.fencing_token = v_target_token
        GROUP BY sr.tenant_id, DATE(sr.invoice_date);

        DELETE FROM gold_agg_monthly_trends
         WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
           AND upload_id = v_target_upload AND fencing_token = v_target_token;

        INSERT INTO gold_agg_monthly_trends
        SELECT
            sr.tenant_id, p_dataset_id, v_target_upload, v_target_token,
            YEAR(sr.invoice_date),
            MONTH(sr.invoice_date),
            DATE_FORMAT(sr.invoice_date, '%Y-%m'),
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END),
            COUNT(DISTINCT sr.customer_id),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END), 0.00),
            CASE WHEN COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) > 0
                 THEN ROUND(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END) / COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END), 2)
                 ELSE 0.00 END
        FROM silver_retail_transactions sr
        WHERE sr.tenant_id = p_tenant_id
          AND sr.dataset_id = p_dataset_id
          AND sr.upload_id = v_target_upload
          AND sr.fencing_token = v_target_token
        GROUP BY sr.tenant_id, YEAR(sr.invoice_date), MONTH(sr.invoice_date), DATE_FORMAT(sr.invoice_date, '%Y-%m');

        DELETE FROM gold_agg_product_performance
         WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
           AND upload_id = v_target_upload AND fencing_token = v_target_token;

        INSERT INTO gold_agg_product_performance
        SELECT
            sr.tenant_id, p_dataset_id, v_target_upload, v_target_token,
            sr.stock_code,
            LEFT(COALESCE(sr.description, ''), 255),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.quantity) ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END), 0.00),
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END),
            CASE WHEN SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) > 0
                 THEN ROUND(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END) / SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END), 2)
                 ELSE 0.00 END
        FROM silver_retail_transactions sr
        WHERE sr.tenant_id = p_tenant_id
          AND sr.dataset_id = p_dataset_id
          AND sr.upload_id = v_target_upload
          AND sr.fencing_token = v_target_token
        GROUP BY sr.tenant_id, sr.stock_code, LEFT(COALESCE(sr.description, ''), 255);

        DELETE FROM gold_agg_customer_rfm
         WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
           AND upload_id = v_target_upload AND fencing_token = v_target_token;

        INSERT INTO gold_agg_customer_rfm
        SELECT
            sr.tenant_id, p_dataset_id, v_target_upload, v_target_token,
            COALESCE(CAST(sr.customer_id AS CHAR), '__GUEST__'),
            sr.customer_id,
            MIN(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_date END),
            MAX(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_date END),
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END),
            CASE WHEN COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) > 1 THEN 1 ELSE 0 END,
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END), 0.00),
            CASE WHEN SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END) > 0
                 THEN ROUND(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END) / SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END) * 100.0, 2)
                 ELSE 0.00 END
        FROM silver_retail_transactions sr
        WHERE sr.tenant_id = p_tenant_id
          AND sr.dataset_id = p_dataset_id
          AND sr.upload_id = v_target_upload
          AND sr.fencing_token = v_target_token
          AND sr.customer_id IS NOT NULL
        GROUP BY sr.tenant_id, COALESCE(CAST(sr.customer_id AS CHAR), '__GUEST__'), sr.customer_id;

        DELETE FROM gold_agg_country_performance
         WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
           AND upload_id = v_target_upload AND fencing_token = v_target_token;

        INSERT INTO gold_agg_country_performance
        SELECT
            sr.tenant_id, p_dataset_id, v_target_upload, v_target_token,
            sr.country,
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END),
            COUNT(DISTINCT sr.customer_id),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00),
            COALESCE(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END), 0.00),
            CASE WHEN COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) > 0
                 THEN ROUND(SUM(CASE WHEN sr.transaction_type IN ('COMMERCIAL_SALE', 'CREDIT_NOTE') THEN sr.total_amount ELSE 0.00 END) / COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END), 2)
                 ELSE 0.00 END
        FROM silver_retail_transactions sr
        WHERE sr.tenant_id = p_tenant_id
          AND sr.dataset_id = p_dataset_id
          AND sr.upload_id = v_target_upload
          AND sr.fencing_token = v_target_token
        GROUP BY sr.tenant_id, sr.country;

        -- Mark affinity job PENDING for this version (computed asynchronously by sp_refresh_tenant_affinity_chunk)
        INSERT INTO gold_agg_affinity_job_status (
            tenant_id, dataset_id, upload_id, fencing_token, status, total_invoices, processed_invoices, last_invoice_no, pairs_upserted, error_message, started_at, completed_at
        ) VALUES (
            p_tenant_id, p_dataset_id, v_target_upload, v_target_token, 'PENDING', 0, 0, '', 0, NULL, NULL, NULL
        )
        ON DUPLICATE KEY UPDATE
            status = 'PENDING',
            total_invoices = 0,
            processed_invoices = 0,
            last_invoice_no = '',
            pairs_upserted = 0,
            error_message = NULL,
            started_at = NULL,
            completed_at = NULL;

        COMMIT;
    END IF;
END$$
DELIMITER ;

-- ------------------------------------------------------------------------------
-- 3. Resumable Chunked Product Affinity Background Procedure
-- ------------------------------------------------------------------------------
DROP PROCEDURE IF EXISTS sp_refresh_tenant_affinity_chunk;

DELIMITER $$
CREATE DEFINER = 'gold_view_definer'@'localhost' PROCEDURE sp_refresh_tenant_affinity_chunk(
    IN  p_tenant_id     VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin,
    IN  p_dataset_id    VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin,
    IN  p_upload_id     VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin,
    IN  p_fencing_token BIGINT UNSIGNED,
    IN  p_batch_size    INT UNSIGNED,
    OUT p_done          TINYINT(1)
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_last_inv   VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT '';
    DECLARE v_max_inv    VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL;
    DECLARE v_batch_cnt  INT DEFAULT 0;
    DECLARE v_total_inv  BIGINT DEFAULT 0;
    DECLARE v_pair_rows  BIGINT DEFAULT 0;
    DECLARE v_status     VARCHAR(16) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT 'PENDING';
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        DROP TEMPORARY TABLE IF EXISTS tmp_m17d_inv_chunk;
        DROP TEMPORARY TABLE IF EXISTS tmp_m17d_chunk_a;
        DROP TEMPORARY TABLE IF EXISTS tmp_m17d_chunk_b;
        UPDATE gold_agg_affinity_job_status
           SET status = 'FAILED', error_message = 'Chunk execution error in sp_refresh_tenant_affinity_chunk'
         WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
           AND upload_id = p_upload_id AND fencing_token = p_fencing_token;
        RESIGNAL;
    END;

    IF p_tenant_id IS NULL OR p_tenant_id <> (fn_get_effective_tenant() COLLATE utf8mb4_bin) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Tenant mismatch in sp_refresh_tenant_affinity_chunk.',
                MYSQL_ERRNO = 45213;
    END IF;

    IF p_batch_size IS NULL OR p_batch_size < 1 THEN
        SET p_batch_size = 500;
    END IF;

    -- Initialize job status row on first chunk
    INSERT IGNORE INTO gold_agg_affinity_job_status (
        tenant_id, dataset_id, upload_id, fencing_token, status, total_invoices, processed_invoices, last_invoice_no, pairs_upserted, started_at
    ) VALUES (
        p_tenant_id, p_dataset_id, p_upload_id, p_fencing_token, 'PENDING', 0, 0, '', 0, CURRENT_TIMESTAMP(6)
    );

    SELECT status, last_invoice_no, total_invoices
      INTO v_status, v_last_inv, v_total_inv
      FROM gold_agg_affinity_job_status
     WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
       AND upload_id = p_upload_id AND fencing_token = p_fencing_token
     LIMIT 1;

    IF v_status = 'COMPLETED' THEN
        SET p_done = 1;
    ELSE
        IF v_last_inv = '' THEN
            SELECT COUNT(DISTINCT sr.invoice_no) INTO v_total_inv
            FROM silver_retail_transactions sr
            WHERE sr.tenant_id = p_tenant_id AND sr.dataset_id = p_dataset_id
              AND sr.upload_id = p_upload_id AND sr.fencing_token = p_fencing_token
              AND sr.transaction_type = 'COMMERCIAL_SALE';

            DELETE FROM gold_agg_product_affinity
             WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
               AND upload_id = p_upload_id AND fencing_token = p_fencing_token;

            UPDATE gold_agg_affinity_job_status
               SET status = 'RUNNING', total_invoices = v_total_inv, processed_invoices = 0,
                   pairs_upserted = 0, error_message = NULL, started_at = COALESCE(started_at, CURRENT_TIMESTAMP(6))
             WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
               AND upload_id = p_upload_id AND fencing_token = p_fencing_token;
        ELSE
            UPDATE gold_agg_affinity_job_status
               SET status = 'RUNNING', error_message = NULL
             WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
               AND upload_id = p_upload_id AND fencing_token = p_fencing_token;
        END IF;

        DROP TEMPORARY TABLE IF EXISTS tmp_m17d_inv_chunk;
        DROP TEMPORARY TABLE IF EXISTS tmp_m17d_chunk_a;
        DROP TEMPORARY TABLE IF EXISTS tmp_m17d_chunk_b;

        CREATE TEMPORARY TABLE tmp_m17d_inv_chunk (
            invoice_no VARCHAR(64) COLLATE utf8mb4_bin NOT NULL PRIMARY KEY
        ) ENGINE=InnoDB;

        INSERT INTO tmp_m17d_inv_chunk (invoice_no)
        SELECT DISTINCT sr.invoice_no
        FROM silver_retail_transactions sr
        WHERE sr.tenant_id = p_tenant_id AND sr.dataset_id = p_dataset_id
          AND sr.upload_id = p_upload_id AND sr.fencing_token = p_fencing_token
          AND sr.transaction_type = 'COMMERCIAL_SALE'
          AND sr.invoice_no > v_last_inv
        ORDER BY sr.invoice_no
        LIMIT p_batch_size;

        SELECT COUNT(*), MAX(invoice_no) INTO v_batch_cnt, v_max_inv FROM tmp_m17d_inv_chunk;

        IF v_batch_cnt = 0 OR v_max_inv IS NULL THEN
            UPDATE gold_agg_affinity_job_status
               SET status = 'COMPLETED', completed_at = CURRENT_TIMESTAMP(6)
             WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
               AND upload_id = p_upload_id AND fencing_token = p_fencing_token;
            SET p_done = 1;
        ELSE
            CREATE TEMPORARY TABLE tmp_m17d_chunk_a (
                invoice_no VARCHAR(64) COLLATE utf8mb4_bin NOT NULL,
                stock_code VARCHAR(64) COLLATE utf8mb4_bin NOT NULL,
                PRIMARY KEY (invoice_no, stock_code)
            ) ENGINE=InnoDB;

            INSERT IGNORE INTO tmp_m17d_chunk_a (invoice_no, stock_code)
            SELECT sr.invoice_no, sr.stock_code
            FROM silver_retail_transactions sr
            JOIN tmp_m17d_inv_chunk c ON c.invoice_no = sr.invoice_no
            WHERE sr.tenant_id = p_tenant_id AND sr.dataset_id = p_dataset_id
              AND sr.upload_id = p_upload_id AND sr.fencing_token = p_fencing_token
              AND sr.transaction_type = 'COMMERCIAL_SALE';

            CREATE TEMPORARY TABLE tmp_m17d_chunk_b (
                invoice_no VARCHAR(64) COLLATE utf8mb4_bin NOT NULL,
                stock_code VARCHAR(64) COLLATE utf8mb4_bin NOT NULL,
                PRIMARY KEY (invoice_no, stock_code)
            ) ENGINE=InnoDB;

            INSERT INTO tmp_m17d_chunk_b (invoice_no, stock_code)
            SELECT invoice_no, stock_code FROM tmp_m17d_chunk_a;

            START TRANSACTION;

            INSERT INTO gold_agg_product_affinity (tenant_id, dataset_id, upload_id, fencing_token, item_a, item_b, co_purchase_count)
            SELECT p_tenant_id, p_dataset_id, p_upload_id, p_fencing_token,
                   a.stock_code, b.stock_code, COUNT(*) AS co_cnt
            FROM tmp_m17d_chunk_a a
            JOIN tmp_m17d_chunk_b b
              ON a.invoice_no = b.invoice_no
             AND a.stock_code < b.stock_code
            GROUP BY a.stock_code, b.stock_code
            ON DUPLICATE KEY UPDATE
                co_purchase_count = co_purchase_count + VALUES(co_purchase_count);

            SET v_pair_rows = ROW_COUNT();

            UPDATE gold_agg_affinity_job_status
               SET processed_invoices = processed_invoices + v_batch_cnt,
                   last_invoice_no = v_max_inv,
                   pairs_upserted = pairs_upserted + v_pair_rows,
                   status = IF(v_batch_cnt < p_batch_size, 'COMPLETED', 'RUNNING'),
                   completed_at = IF(v_batch_cnt < p_batch_size, CURRENT_TIMESTAMP(6), NULL)
             WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
               AND upload_id = p_upload_id AND fencing_token = p_fencing_token;

            COMMIT;

            SET p_done = IF(v_batch_cnt < p_batch_size, 1, 0);
        END IF;

        DROP TEMPORARY TABLE IF EXISTS tmp_m17d_inv_chunk;
        DROP TEMPORARY TABLE IF EXISTS tmp_m17d_chunk_a;
        DROP TEMPORARY TABLE IF EXISTS tmp_m17d_chunk_b;
    END IF;
END$$
DELIMITER ;

GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_gold_summaries TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_gold_summaries TO 'gold_view_definer'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_affinity_chunk TO 'fastapi_app'@'localhost';
GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_affinity_chunk TO 'gold_view_definer'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_sales_overview TO 'gold_view_definer'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_daily_sales TO 'gold_view_definer'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_monthly_trends TO 'gold_view_definer'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_product_performance TO 'gold_view_definer'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_customer_rfm TO 'gold_view_definer'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_country_performance TO 'gold_view_definer'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_product_affinity TO 'gold_view_definer'@'localhost';
GRANT SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.gold_agg_affinity_job_status TO 'gold_view_definer'@'localhost';
GRANT SELECT ON retail_sales_db.gold_agg_affinity_job_status TO 'fastapi_app'@'localhost';
GRANT CREATE TEMPORARY TABLES ON retail_sales_db.* TO 'gold_view_definer'@'localhost';

-- Note: v_gold_* view switching is isolated in 010b_switch_gold_views.sql so
-- existing active datasets are backfilled BEFORE live views switch.
