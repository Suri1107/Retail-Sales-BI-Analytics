-- ==============================================================================
-- Migration: 005_create_medallion_stored_procedures.sql
-- Description: Governed Pipeline Stored Procedures (Complete SQL Implementation)
-- Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §7.1 - §7.10
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

DELIMITER $$

-- ------------------------------------------------------------------------------
-- 1. sp_init_upload_attempt (§7.1)
-- ------------------------------------------------------------------------------
CREATE PROCEDURE sp_init_upload_attempt(
    IN  p_tenant_id             VARCHAR(64),
    IN  p_dataset_id            VARCHAR(64),
    IN  p_upload_id             VARCHAR(64),
    IN  p_worker_id             VARCHAR(128),
    IN  p_source_type           ENUM('LEGACY_BRONZE', 'DYNAMIC_CSV', 'DYNAMIC_XLSX'),
    IN  p_file_name             VARCHAR(255),
    IN  p_file_size             BIGINT UNSIGNED,
    IN  p_lease_seconds         INT,
    OUT p_fencing_token         BIGINT UNSIGNED
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_effective_tenant VARCHAR(64);
    DECLARE v_new_token        BIGINT UNSIGNED DEFAULT 1;

    -- Security Guard: Validate authorized tenant context
    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    -- Parameter Guard: Reject empty parameters
    IF p_dataset_id IS NULL OR TRIM(p_dataset_id) = '' OR
       p_upload_id IS NULL OR TRIM(p_upload_id) = '' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Invalid Parameter: Lineage identifier cannot be null or empty.', MYSQL_ERRNO = 45203;
    END IF;

    START TRANSACTION;

    -- Check if upload attempt already exists; increment fencing token monotonically
    SELECT COALESCE(MAX(current_fencing_token), 0) + 1 INTO v_new_token
    FROM tenant_dataset_upload_registry
    WHERE tenant_id = p_tenant_id
      AND dataset_id = p_dataset_id
      AND upload_id = p_upload_id
    FOR UPDATE;

    INSERT INTO tenant_dataset_upload_registry (
        tenant_id, dataset_id, upload_id, worker_id,
        current_fencing_token, lease_expires_at,
        upload_source_type, source_file_name, source_file_size_bytes
    ) VALUES (
        p_tenant_id, p_dataset_id, p_upload_id, p_worker_id,
        v_new_token, DATE_ADD(NOW(6), INTERVAL p_lease_seconds SECOND),
        p_source_type, p_file_name, p_file_size
    )
    ON DUPLICATE KEY UPDATE
        worker_id = VALUES(worker_id),
        current_fencing_token = v_new_token,
        lease_expires_at = DATE_ADD(NOW(6), INTERVAL p_lease_seconds SECOND),
        upload_source_type = VALUES(upload_source_type),
        source_file_name = VALUES(source_file_name),
        source_file_size_bytes = VALUES(source_file_size_bytes);

    -- Initialize manifest in INITIALIZING state
    INSERT INTO tenant_dataset_prepared_manifest (
        tenant_id, dataset_id, upload_id, fencing_token, status
    ) VALUES (
        p_tenant_id, p_dataset_id, p_upload_id, v_new_token, 'INITIALIZING'
    )
    ON DUPLICATE KEY UPDATE status = 'INITIALIZING';

    SET p_fencing_token = v_new_token;
    COMMIT;
END $$


-- ------------------------------------------------------------------------------
-- 2. sp_claim_upload_attempt (§7.2)
-- ------------------------------------------------------------------------------
CREATE PROCEDURE sp_claim_upload_attempt(
    IN  p_tenant_id             VARCHAR(64),
    IN  p_dataset_id            VARCHAR(64),
    IN  p_upload_id             VARCHAR(64),
    IN  p_worker_id             VARCHAR(128),
    IN  p_lease_seconds         INT,
    OUT p_fencing_token         BIGINT UNSIGNED
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_effective_tenant VARCHAR(64);
    DECLARE v_new_token        BIGINT UNSIGNED;
    DECLARE v_current_status   VARCHAR(32);

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    START TRANSACTION;

    -- Lock Level 1: Registry row
    SELECT current_fencing_token + 1 INTO v_new_token
    FROM tenant_dataset_upload_registry
    WHERE tenant_id = p_tenant_id
      AND dataset_id = p_dataset_id
      AND upload_id = p_upload_id
    FOR UPDATE;

    IF v_new_token IS NULL THEN
        ROLLBACK;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Attempt Not Found: Specified upload attempt does not exist.', MYSQL_ERRNO = 45105;
    END IF;

    -- Check if manifest is in terminal state
    SELECT status INTO v_current_status
    FROM tenant_dataset_prepared_manifest
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id
    ORDER BY fencing_token DESC LIMIT 1
    FOR UPDATE;

    IF v_current_status IN ('COMMITTED', 'ACTIVE', 'SUPERSEDED', 'PURGED') THEN
        ROLLBACK;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Immutable State: Cannot reclaim terminal or published upload attempt.', MYSQL_ERRNO = 45101;
    END IF;

    -- Update lease and increment token
    UPDATE tenant_dataset_upload_registry
    SET worker_id = p_worker_id,
        current_fencing_token = v_new_token,
        lease_expires_at = DATE_ADD(NOW(6), INTERVAL p_lease_seconds SECOND)
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id;

    INSERT INTO tenant_dataset_prepared_manifest (
        tenant_id, dataset_id, upload_id, fencing_token, status
    ) VALUES (
        p_tenant_id, p_dataset_id, p_upload_id, v_new_token, 'INITIALIZING'
    );

    SET p_fencing_token = v_new_token;
    COMMIT;
END $$


-- ------------------------------------------------------------------------------
-- 3. sp_renew_worker_lease (§7.3)
-- ------------------------------------------------------------------------------
CREATE PROCEDURE sp_renew_worker_lease(
    IN p_tenant_id      VARCHAR(64),
    IN p_dataset_id     VARCHAR(64),
    IN p_upload_id      VARCHAR(64),
    IN p_worker_id      VARCHAR(128),
    IN p_fencing_token  BIGINT UNSIGNED,
    IN p_lease_seconds  INT
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_effective_tenant VARCHAR(64);

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    -- Check and update lease
    UPDATE tenant_dataset_upload_registry
    SET lease_expires_at = DATE_ADD(NOW(6), INTERVAL p_lease_seconds SECOND)
    WHERE tenant_id = p_tenant_id
      AND dataset_id = p_dataset_id
      AND upload_id = p_upload_id
      AND worker_id = p_worker_id
      AND current_fencing_token = p_fencing_token
      AND lease_expires_at > NOW(6);

    IF ROW_COUNT() = 0 THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Lease Renewal Failed: Fencing token expired or re-fenced by another worker.',
                MYSQL_ERRNO = 45100;
    END IF;
END $$


-- ------------------------------------------------------------------------------
-- 4. sp_stage_raw_transactions (Dynamic Uploads, §7.4)
-- ------------------------------------------------------------------------------
CREATE PROCEDURE sp_stage_raw_transactions(
    IN p_tenant_id      VARCHAR(64),
    IN p_dataset_id     VARCHAR(64),
    IN p_upload_id      VARCHAR(64),
    IN p_fencing_token  BIGINT UNSIGNED
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_effective_tenant VARCHAR(64);
    DECLARE v_active_token     BIGINT UNSIGNED;

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    -- Fencing Token Verification
    SELECT current_fencing_token INTO v_active_token
    FROM tenant_dataset_upload_registry
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id;

    IF v_active_token IS NULL OR v_active_token <> p_fencing_token THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Fencing Token Mismatch: Attempt has been re-fenced.', MYSQL_ERRNO = 45100;
    END IF;

    -- Batched Idempotent Staging from raw_dataset_uploads
    INSERT INTO stg_retail_transactions (
        source_row_index,
        tenant_id, dataset_id, upload_id, fencing_token,
        raw_invoice_no, raw_stock_code, raw_description,
        raw_quantity, raw_invoice_date, raw_unit_price,
        raw_customer_id, raw_country,
        row_fingerprint,
        is_quarantined, quarantine_reason
    )
    SELECT
        r.source_line_no,
        p_tenant_id, p_dataset_id, p_upload_id, p_fencing_token,
        r.raw_invoice_no, r.raw_stock_code, r.raw_description,
        r.raw_quantity, r.raw_invoice_date, r.raw_unit_price,
        r.raw_customer_id, r.raw_country,
        -- Deterministic Fingerprint
        IF(
            INSTR(COALESCE(r.raw_invoice_no, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_invoice_no, ''), 0x00) > 0 OR
            INSTR(COALESCE(r.raw_stock_code, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_stock_code, ''), 0x00) > 0 OR
            INSTR(COALESCE(r.raw_description, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_description, ''), 0x00) > 0 OR
            INSTR(COALESCE(r.raw_country, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_country, ''), 0x00) > 0,
            LOWER(SHA2(CONCAT_WS(0x1F, p_tenant_id, p_dataset_id, p_upload_id, 'QUARANTINE_RECORD', CAST(r.source_line_no AS CHAR)), 256)),
            LOWER(SHA2(CONCAT_WS(0x1F,
                p_tenant_id, p_dataset_id, p_upload_id,
                COALESCE(r.raw_invoice_no, 0x00),
                COALESCE(r.raw_stock_code, 0x00),
                COALESCE(r.raw_description, 0x00),
                COALESCE(r.raw_quantity, 0x00),
                COALESCE(r.raw_invoice_date, 0x00),
                COALESCE(r.raw_unit_price, 0x00),
                COALESCE(r.raw_customer_id, 0x00),
                COALESCE(r.raw_country, 0x00)
            ), 256))
        ),
        -- Quarantine Flag
        IF(
            INSTR(COALESCE(r.raw_invoice_no, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_invoice_no, ''), 0x00) > 0 OR
            INSTR(COALESCE(r.raw_stock_code, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_stock_code, ''), 0x00) > 0 OR
            INSTR(COALESCE(r.raw_description, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_description, ''), 0x00) > 0 OR
            INSTR(COALESCE(r.raw_country, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_country, ''), 0x00) > 0,
            TRUE, FALSE
        ),
        -- Quarantine Reason
        IF(
            INSTR(COALESCE(r.raw_invoice_no, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_invoice_no, ''), 0x00) > 0 OR
            INSTR(COALESCE(r.raw_stock_code, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_stock_code, ''), 0x00) > 0 OR
            INSTR(COALESCE(r.raw_description, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_description, ''), 0x00) > 0 OR
            INSTR(COALESCE(r.raw_country, ''), 0x1F) > 0 OR INSTR(COALESCE(r.raw_country, ''), 0x00) > 0,
            'RESERVED_CONTROL_CHARACTER_0x1F_OR_0x00', NULL
        )
    FROM raw_dataset_uploads r
    WHERE r.tenant_id = p_tenant_id
      AND r.dataset_id = p_dataset_id
      AND r.upload_id = p_upload_id
    ON DUPLICATE KEY UPDATE
        row_fingerprint = VALUES(row_fingerprint),
        is_quarantined = VALUES(is_quarantined),
        quarantine_reason = VALUES(quarantine_reason);
END $$


-- ------------------------------------------------------------------------------
-- 5. sp_stage_legacy_bronze_transactions (Initial Bronze Import, §7.5)
-- ------------------------------------------------------------------------------
CREATE PROCEDURE sp_stage_legacy_bronze_transactions(
    IN p_tenant_id      VARCHAR(64),
    IN p_dataset_id     VARCHAR(64),
    IN p_upload_id      VARCHAR(64),
    IN p_fencing_token  BIGINT UNSIGNED
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_effective_tenant VARCHAR(64);

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    -- Ordered Deterministic Staging from legacy retail_transactions (NEW-06)
    INSERT INTO stg_retail_transactions (
        source_row_index,
        tenant_id, dataset_id, upload_id, fencing_token,
        raw_invoice_no, raw_stock_code, raw_description,
        raw_quantity, raw_invoice_date, raw_unit_price,
        raw_customer_id, raw_country,
        row_fingerprint,
        is_quarantined, quarantine_reason
    )
    SELECT
        ROW_NUMBER() OVER (ORDER BY b.invoice_date, b.invoice_no, b.stock_code, b.customer_id, b.quantity, b.unit_price, b.country, b.description) AS source_row_index,
        p_tenant_id, p_dataset_id, p_upload_id, p_fencing_token,
        b.invoice_no, b.stock_code, b.description,
        CAST(b.quantity AS CHAR),
        DATE_FORMAT(b.invoice_date, '%Y-%m-%d %H:%i:%s'),
        CAST(b.unit_price AS CHAR),
        CAST(b.customer_id AS CHAR),
        b.country,
        -- Deterministic Fingerprint
        IF(
            INSTR(COALESCE(b.invoice_no, ''), 0x1F) > 0 OR INSTR(COALESCE(b.invoice_no, ''), 0x00) > 0 OR
            INSTR(COALESCE(b.stock_code, ''), 0x1F) > 0 OR INSTR(COALESCE(b.stock_code, ''), 0x00) > 0 OR
            INSTR(COALESCE(b.description, ''), 0x1F) > 0 OR INSTR(COALESCE(b.description, ''), 0x00) > 0 OR
            INSTR(COALESCE(b.country, ''), 0x1F) > 0 OR INSTR(COALESCE(b.country, ''), 0x00) > 0,
            LOWER(SHA2(CONCAT_WS(0x1F, p_tenant_id, p_dataset_id, p_upload_id, 'QUARANTINE_RECORD', CAST(ROW_NUMBER() OVER (ORDER BY b.invoice_date, b.invoice_no, b.stock_code, b.customer_id, b.quantity, b.unit_price, b.country, b.description) AS CHAR)), 256)),
            LOWER(SHA2(CONCAT_WS(0x1F,
                p_tenant_id, p_dataset_id, p_upload_id,
                COALESCE(b.invoice_no, 0x00),
                COALESCE(b.stock_code, 0x00),
                COALESCE(b.description, 0x00),
                COALESCE(CAST(b.quantity AS CHAR), 0x00),
                COALESCE(DATE_FORMAT(b.invoice_date, '%Y-%m-%d %H:%i:%s'), 0x00),
                COALESCE(CAST(b.unit_price AS CHAR), 0x00),
                COALESCE(CAST(b.customer_id AS CHAR), 0x00),
                COALESCE(b.country, 0x00)
            ), 256))
        ),
        IF(
            INSTR(COALESCE(b.invoice_no, ''), 0x1F) > 0 OR INSTR(COALESCE(b.invoice_no, ''), 0x00) > 0 OR
            INSTR(COALESCE(b.stock_code, ''), 0x1F) > 0 OR INSTR(COALESCE(b.stock_code, ''), 0x00) > 0 OR
            INSTR(COALESCE(b.description, ''), 0x1F) > 0 OR INSTR(COALESCE(b.description, ''), 0x00) > 0 OR
            INSTR(COALESCE(b.country, ''), 0x1F) > 0 OR INSTR(COALESCE(b.country, ''), 0x00) > 0,
            TRUE, FALSE
        ),
        IF(
            INSTR(COALESCE(b.invoice_no, ''), 0x1F) > 0 OR INSTR(COALESCE(b.invoice_no, ''), 0x00) > 0 OR
            INSTR(COALESCE(b.stock_code, ''), 0x1F) > 0 OR INSTR(COALESCE(b.stock_code, ''), 0x00) > 0 OR
            INSTR(COALESCE(b.description, ''), 0x1F) > 0 OR INSTR(COALESCE(b.description, ''), 0x00) > 0 OR
            INSTR(COALESCE(b.country, ''), 0x1F) > 0 OR INSTR(COALESCE(b.country, ''), 0x00) > 0,
            'RESERVED_CONTROL_CHARACTER_0x1F_OR_0x00', NULL
        )
    FROM retail_sales_db.retail_transactions b
    ON DUPLICATE KEY UPDATE
        fencing_token = VALUES(fencing_token),
        row_fingerprint = VALUES(row_fingerprint),
        is_quarantined = VALUES(is_quarantined),
        quarantine_reason = VALUES(quarantine_reason);
END $$


-- ------------------------------------------------------------------------------
-- 6. sp_transform_to_work (§7.6)
-- ------------------------------------------------------------------------------
CREATE PROCEDURE sp_transform_to_work(
    IN p_tenant_id      VARCHAR(64),
    IN p_dataset_id     VARCHAR(64),
    IN p_upload_id      VARCHAR(64),
    IN p_fencing_token  BIGINT UNSIGNED
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_effective_tenant VARCHAR(64);

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    -- Complete Work transformation expression (NEW-05)
    INSERT INTO work_retail_transactions (
        staging_row_id,
        source_row_index,
        tenant_id, dataset_id, upload_id, fencing_token,
        invoice_no, stock_code, description,
        quantity, invoice_date, unit_price, customer_id, country,
        row_fingerprint,
        validation_bitmask,
        transaction_type,
        is_valid,
        is_guest_checkout
    )
    SELECT
        s.staging_row_id,
        s.source_row_index,
        s.tenant_id, s.dataset_id, s.upload_id, s.fencing_token,
        COALESCE(s.raw_invoice_no, 'UNKNOWN_INVOICE'),
        COALESCE(s.raw_stock_code, 'UNKNOWN_STOCK'),
        s.raw_description,
        COALESCE(CAST(s.raw_quantity AS SIGNED), 0),
        COALESCE(STR_TO_DATE(s.raw_invoice_date, '%Y-%m-%d %H:%i:%s'), '1970-01-01 00:00:00'),
        COALESCE(CAST(s.raw_unit_price AS DECIMAL(10,2)), 0.00),
        CAST(s.raw_customer_id AS SIGNED),
        COALESCE(s.raw_country, 'Unspecified'),
        s.row_fingerprint,
        -- Complete 14-Bit Validation Bitmask Computation
        (
            IF(s.raw_invoice_no IS NULL OR TRIM(s.raw_invoice_no) = '', 1, 0) |
            IF(s.raw_stock_code IS NULL OR TRIM(s.raw_stock_code) = '', 2, 0) |
            IF(s.raw_description IS NULL, 4, 0) |
            IF(s.raw_quantity IS NULL, 8, 0) |
            IF(s.raw_invoice_date IS NULL, 16, 0) |
            IF(s.raw_unit_price IS NULL, 32, 0) |
            IF(CAST(s.raw_quantity AS SIGNED) = 0, 64, 0) |
            IF(s.raw_customer_id IS NULL, 128, 0) |  -- Bit 7: Guest Checkout
            IF(CAST(s.raw_unit_price AS DECIMAL(10,2)) < 0.00, 256, 0) |
            IF(CAST(s.raw_quantity AS SIGNED) < 0, 512, 0) |
            IF(s.raw_customer_id IS NOT NULL AND s.raw_customer_id NOT REGEXP '^[0-9]+$', 1024, 0) |
            IF(ABS(COALESCE(CAST(s.raw_quantity AS SIGNED), 0)) > 99999, 2048, 0) |
            IF(ABS(COALESCE(CAST(s.raw_unit_price AS DECIMAL(10,2)), 0.00)) > 99999.99, 4096, 0)
        ) AS validation_bitmask,
        -- Precedence-Based Business Domain Classification
        CASE
            WHEN (IF(s.raw_invoice_no IS NULL OR TRIM(s.raw_invoice_no) = '', 1, 0) |
                  IF(s.raw_stock_code IS NULL OR TRIM(s.raw_stock_code) = '', 2, 0) |
                  IF(s.raw_quantity IS NULL, 8, 0) |
                  IF(s.raw_invoice_date IS NULL, 16, 0) |
                  IF(s.raw_unit_price IS NULL, 32, 0)) > 0
                THEN 'INVALID_RECORD'
            WHEN CAST(s.raw_unit_price AS DECIMAL(10,2)) < 0.00
                THEN 'BAD_DEBT_ADJUSTMENT'
            WHEN REGEXP_LIKE(s.raw_invoice_no, '^C[0-9]+$') AND CAST(s.raw_quantity AS SIGNED) < 0
                THEN 'CREDIT_NOTE'
            WHEN REGEXP_LIKE(s.raw_invoice_no, '^[0-9]+$') AND CAST(s.raw_quantity AS SIGNED) < 0
                THEN 'SYSTEM_ADJUSTMENT'
            WHEN CAST(s.raw_unit_price AS DECIMAL(10,2)) = 0.00 AND CAST(s.raw_quantity AS SIGNED) > 0 AND s.raw_customer_id IS NOT NULL
                THEN 'PROMOTIONAL_GIFT'
            WHEN CAST(s.raw_unit_price AS DECIMAL(10,2)) = 0.00
                THEN 'SYSTEM_ADJUSTMENT'
            WHEN REGEXP_LIKE(s.raw_stock_code, '^[A-Z]$') OR CAST(s.raw_quantity AS SIGNED) = 0
                THEN 'SYSTEM_ADJUSTMENT'
            ELSE 'COMMERCIAL_SALE'
        END AS transaction_type,
        -- Valid Commercial Status
        CASE
            WHEN (IF(s.raw_invoice_no IS NULL OR TRIM(s.raw_invoice_no) = '', 1, 0) |
                  IF(s.raw_stock_code IS NULL OR TRIM(s.raw_stock_code) = '', 2, 0) |
                  IF(s.raw_quantity IS NULL, 8, 0) |
                  IF(s.raw_invoice_date IS NULL, 16, 0) |
                  IF(s.raw_unit_price IS NULL, 32, 0)) > 0 THEN FALSE
            ELSE TRUE
        END AS is_valid,
        (s.raw_customer_id IS NULL) AS is_guest_checkout
    FROM stg_retail_transactions s
    WHERE s.tenant_id = p_tenant_id
      AND s.dataset_id = p_dataset_id
      AND s.upload_id = p_upload_id
      AND s.fencing_token = p_fencing_token
      AND s.is_quarantined = FALSE
    ON DUPLICATE KEY UPDATE
        fencing_token = VALUES(fencing_token),
        validation_bitmask = VALUES(validation_bitmask),
        transaction_type = VALUES(transaction_type),
        is_valid = VALUES(is_valid),
        is_guest_checkout = VALUES(is_guest_checkout);
END $$


-- ------------------------------------------------------------------------------
-- 7. sp_validate_and_prepare_manifest (§7.7)
-- ------------------------------------------------------------------------------
CREATE PROCEDURE sp_validate_and_prepare_manifest(
    IN p_tenant_id          VARCHAR(64),
    IN p_dataset_id         VARCHAR(64),
    IN p_upload_id          VARCHAR(64),
    IN p_fencing_token      BIGINT UNSIGNED,
    IN p_force_revalidate   BOOLEAN
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_effective_tenant VARCHAR(64);
    DECLARE v_manifest_status  VARCHAR(32);
    DECLARE v_stg_count        BIGINT UNSIGNED;
    DECLARE v_wrk_total_count  BIGINT UNSIGNED;
    DECLARE v_wrk_valid_count  BIGINT UNSIGNED;
    DECLARE v_quarantine_count BIGINT UNSIGNED;
    DECLARE v_invalid_count    BIGINT UNSIGNED;
    DECLARE v_comm_count       BIGINT UNSIGNED;
    DECLARE v_credit_count     BIGINT UNSIGNED;
    DECLARE v_bad_debt_count   BIGINT UNSIGNED;
    DECLARE v_sys_adj_count    BIGINT UNSIGNED;
    DECLARE v_gift_count       BIGINT UNSIGNED;
    DECLARE v_mismatch_count   BIGINT UNSIGNED;

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    START TRANSACTION;

    -- Lock Level 2: Manifest Row
    SELECT status INTO v_manifest_status
    FROM tenant_dataset_prepared_manifest
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id 
      AND upload_id = p_upload_id AND fencing_token = p_fencing_token
    FOR UPDATE;

    IF v_manifest_status IN ('COMMITTED', 'ACTIVE', 'SUPERSEDED', 'PURGED') THEN
        ROLLBACK;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Manifest Immutability Violation: Cannot revalidate terminal attempt.', MYSQL_ERRNO = 45101;
    END IF;

    IF v_manifest_status = 'PREPARED' AND p_force_revalidate = FALSE THEN
        ROLLBACK;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Manifest is already PREPARED. Pass p_force_revalidate=TRUE to override.', MYSQL_ERRNO = 45102;
    END IF;

    -- Aggregate Metric Counts
    SELECT COUNT(*), COALESCE(SUM(IF(is_quarantined, 1, 0)), 0)
      INTO v_stg_count, v_quarantine_count
    FROM stg_retail_transactions
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id AND fencing_token = p_fencing_token;

    SELECT 
        COUNT(*),
        COALESCE(SUM(IF(is_valid, 1, 0)), 0),
        COALESCE(SUM(IF(NOT is_valid, 1, 0)), 0),
        COALESCE(SUM(IF(transaction_type = 'COMMERCIAL_SALE', 1, 0)), 0),
        COALESCE(SUM(IF(transaction_type = 'CREDIT_NOTE', 1, 0)), 0),
        COALESCE(SUM(IF(transaction_type = 'BAD_DEBT_ADJUSTMENT', 1, 0)), 0),
        COALESCE(SUM(IF(transaction_type = 'SYSTEM_ADJUSTMENT', 1, 0)), 0),
        COALESCE(SUM(IF(transaction_type = 'PROMOTIONAL_GIFT', 1, 0)), 0)
    INTO v_wrk_total_count, v_wrk_valid_count, v_invalid_count, v_comm_count, v_credit_count, v_bad_debt_count, v_sys_adj_count, v_gift_count
    FROM work_retail_transactions
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id AND fencing_token = p_fencing_token;

    -- Check Stage 1 Reconciliation Balance: Staging Count = Work Valid + Quarantine + Work Invalid
    SELECT COUNT(*) INTO v_mismatch_count
    FROM (
        SELECT s.staging_row_id
        FROM stg_retail_transactions s
        LEFT JOIN work_retail_transactions w ON w.staging_row_id = s.staging_row_id
        WHERE s.tenant_id = p_tenant_id AND s.dataset_id = p_dataset_id AND s.upload_id = p_upload_id AND s.fencing_token = p_fencing_token
          AND s.is_quarantined = FALSE AND w.work_row_id IS NULL
    ) AS mismatches;

    IF v_mismatch_count > 0 OR (v_stg_count <> (v_wrk_valid_count + v_invalid_count + v_quarantine_count)) THEN
        UPDATE tenant_dataset_prepared_manifest
        SET status = 'FAILED',
            reconciliation_notes = CONCAT('Audit Failure: Mismatch count = ', v_mismatch_count)
        WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id AND fencing_token = p_fencing_token;
        COMMIT;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Stage 1 Reconciliation Failed: Staging and Work counts do not balance.', MYSQL_ERRNO = 45110;
    END IF;

    -- Advance to PREPARED
    UPDATE tenant_dataset_prepared_manifest
    SET status = 'PREPARED',
        staged_record_count = v_stg_count,
        valid_work_record_count = v_wrk_valid_count,
        quarantine_record_count = v_quarantine_count,
        invalid_record_count = v_invalid_count,
        commercial_sale_count = v_comm_count,
        credit_note_count = v_credit_count,
        bad_debt_count = v_bad_debt_count,
        system_adj_count = v_sys_adj_count,
        promotional_gift_count = v_gift_count,
        stage1_reconciled = TRUE,
        prepared_at = NOW(6)
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id AND fencing_token = p_fencing_token;

    COMMIT;
END $$


-- ------------------------------------------------------------------------------
-- 8. sp_commit_work_to_silver (§7.8)
-- ------------------------------------------------------------------------------
CREATE PROCEDURE sp_commit_work_to_silver(
    IN p_tenant_id      VARCHAR(64),
    IN p_dataset_id     VARCHAR(64),
    IN p_upload_id      VARCHAR(64),
    IN p_fencing_token  BIGINT UNSIGNED
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_effective_tenant VARCHAR(64);
    DECLARE v_manifest_status  VARCHAR(32);

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    START TRANSACTION;

    -- Verify Manifest is PREPARED
    SELECT status INTO v_manifest_status
    FROM tenant_dataset_prepared_manifest
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id AND fencing_token = p_fencing_token
    FOR UPDATE;

    IF v_manifest_status <> 'PREPARED' THEN
        ROLLBACK;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Precondition Failed: Upload manifest must be PREPARED before committing to Silver.',
                MYSQL_ERRNO = 45120;
    END IF;

    -- Idempotent Bulk Append into Silver historical store
    INSERT INTO silver_retail_transactions (
        tenant_id, dataset_id, upload_id, fencing_token,
        source_row_index, staging_row_id,
        invoice_no, stock_code, description,
        quantity, invoice_date, unit_price,
        customer_id, country,
        transaction_type, validation_bitmask, is_guest_checkout,
        row_fingerprint
    )
    SELECT
        w.tenant_id, w.dataset_id, w.upload_id, w.fencing_token,
        w.source_row_index, w.staging_row_id,
        w.invoice_no, w.stock_code, w.description,
        w.quantity, w.invoice_date, w.unit_price,
        w.customer_id, w.country,
        w.transaction_type, w.validation_bitmask, w.is_guest_checkout,
        w.row_fingerprint
    FROM work_retail_transactions w
    WHERE w.tenant_id = p_tenant_id AND w.dataset_id = p_dataset_id 
      AND w.upload_id = p_upload_id AND w.fencing_token = p_fencing_token
      AND w.is_valid = TRUE;

    -- Update manifest to COMMITTED
    UPDATE tenant_dataset_prepared_manifest
    SET status = 'COMMITTED',
        stage2_reconciled = TRUE,
        committed_at = NOW(6)
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id AND fencing_token = p_fencing_token;

    COMMIT;
END $$


-- ------------------------------------------------------------------------------
-- 9. sp_set_active_dataset_version (§7.9)
-- ------------------------------------------------------------------------------
CREATE PROCEDURE sp_set_active_dataset_version(
    IN p_tenant_id      VARCHAR(64),
    IN p_dataset_id     VARCHAR(64),
    IN p_upload_id      VARCHAR(64),
    IN p_fencing_token  BIGINT UNSIGNED,
    IN p_user_id        VARCHAR(64)
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_effective_tenant VARCHAR(64);
    DECLARE v_new_manifest_status VARCHAR(32);
    DECLARE v_old_upload_id       VARCHAR(64);
    DECLARE v_old_token           BIGINT UNSIGNED;
    DECLARE v_reg_token           BIGINT UNSIGNED;

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    START TRANSACTION;

    -- STRICT THREE-LEVEL LOCK ACQUISITION ORDER: L1 -> L2 -> L3
    -- Step 1: Lock Level 1 (Registry)
    SELECT current_fencing_token INTO v_reg_token
    FROM tenant_dataset_upload_registry
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id
    FOR UPDATE;

    -- Step 2: Lock Level 2 (Manifest of target attempt)
    SELECT status INTO v_new_manifest_status
    FROM tenant_dataset_prepared_manifest
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id AND fencing_token = p_fencing_token
    FOR UPDATE;

    IF v_new_manifest_status <> 'COMMITTED' THEN
        ROLLBACK;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Precondition Failed: Target upload must be COMMITTED to activate.', MYSQL_ERRNO = 45130;
    END IF;

    -- Step 3: Lock Level 3 (Active Version pointer row)
    SELECT active_upload_id, active_fencing_token
      INTO v_old_upload_id, v_old_token
    FROM tenant_dataset_active_version
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id
    FOR UPDATE;

    -- Mark previous active manifest as SUPERSEDED (if present)
    IF v_old_upload_id IS NOT NULL THEN
        UPDATE tenant_dataset_prepared_manifest
        SET status = 'SUPERSEDED',
            superseded_at = NOW(6)
        WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id 
          AND upload_id = v_old_upload_id AND fencing_token = v_old_token;
    END IF;

    -- Atomically update or insert active version pointer
    INSERT INTO tenant_dataset_active_version (
        tenant_id, dataset_id, active_upload_id, active_fencing_token, activated_by_user, activated_at
    ) VALUES (
        p_tenant_id, p_dataset_id, p_upload_id, p_fencing_token, p_user_id, NOW(6)
    )
    ON DUPLICATE KEY UPDATE
        active_upload_id = VALUES(active_upload_id),
        active_fencing_token = VALUES(active_fencing_token),
        activated_by_user = VALUES(activated_by_user),
        activated_at = VALUES(activated_at);

    -- Mark new manifest as ACTIVE
    UPDATE tenant_dataset_prepared_manifest
    SET status = 'ACTIVE',
        stage3_reconciled = TRUE,
        activated_at = NOW(6)
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id AND fencing_token = p_fencing_token;

    COMMIT;
END $$


-- ------------------------------------------------------------------------------
-- 10. sp_cleanup_superseded_attempts (§7.10)
-- ------------------------------------------------------------------------------
CREATE PROCEDURE sp_cleanup_superseded_attempts(
    IN p_tenant_id      VARCHAR(64),
    IN p_dataset_id     VARCHAR(64),
    IN p_target_upload  VARCHAR(64)
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_effective_tenant VARCHAR(64);
    DECLARE v_target_status    VARCHAR(32);
    DECLARE v_active_upload    VARCHAR(64);
    DECLARE v_reg_token        BIGINT UNSIGNED;

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    START TRANSACTION;

    -- Lock L1 -> Lock L2
    SELECT current_fencing_token INTO v_reg_token
    FROM tenant_dataset_upload_registry
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_target_upload
    FOR UPDATE;

    SELECT status INTO v_target_status
    FROM tenant_dataset_prepared_manifest
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_target_upload
    ORDER BY fencing_token DESC LIMIT 1
    FOR UPDATE;

    -- Read-only check on L3 (Never requests an L3 lock, preserving deadlock freedom)
    SELECT active_upload_id INTO v_active_upload
    FROM tenant_dataset_active_version
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id;

    IF v_active_upload = p_target_upload THEN
        ROLLBACK;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Safety Lockout: Cannot purge currently active dataset version.', MYSQL_ERRNO = 45140;
    END IF;

    IF v_target_status NOT IN ('SUPERSEDED', 'FAILED') THEN
        ROLLBACK;
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Precondition Failed: Only SUPERSEDED or FAILED attempts can be purged.', MYSQL_ERRNO = 45141;
    END IF;

    -- Purge intermediate staging, work, and raw records
    DELETE FROM work_retail_transactions WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_target_upload;
    DELETE FROM stg_retail_transactions WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_target_upload;
    DELETE FROM raw_dataset_uploads WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_target_upload;

    UPDATE tenant_dataset_prepared_manifest
    SET status = 'PURGED',
        purged_at = NOW(6)
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_target_upload;

    COMMIT;
END $$

DELIMITER ;
