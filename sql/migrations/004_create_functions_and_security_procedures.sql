-- ==============================================================================
-- Migration: 004_create_functions_and_security_procedures.sql
-- Description: Dual-Mode Multi-Tenant Identity Engine & Session Context Procedures
-- Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §2.2 (Resolving NEW-01, NEW-02)
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

DELIMITER $$

-- 1. Dual-Mode Effective Tenant Resolution Function
CREATE FUNCTION fn_get_effective_tenant()
RETURNS VARCHAR(64)
READS SQL DATA
SQL SECURITY DEFINER
BEGIN
    DECLARE v_db_user   VARCHAR(128);
    DECLARE v_client_ip VARCHAR(128);
    DECLARE v_tenant_id VARCHAR(64) DEFAULT NULL;

    SET v_db_user   = SUBSTRING_INDEX(SESSION_USER(), '@', 1);
    SET v_client_ip = SUBSTRING_INDEX(SESSION_USER(), '@', -1);

    -- Mode 1: Authenticated Application Service Account (FastAPI Connection Pool)
    IF v_db_user = 'fastapi_app' THEN
        -- Fail-closed guard: Connection must have explicit tenant context set
        IF @app_verified_tenant_id IS NULL OR TRIM(@app_verified_tenant_id) = '' THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Security Violation: Application tenant context unset on pooled connection.',
                    MYSQL_ERRNO = 45210;
        END IF;

        -- Server-side validation: Active tenant check in database directory
        SELECT tenant_id INTO v_tenant_id
        FROM app_tenants
        WHERE tenant_id = @app_verified_tenant_id AND is_active = TRUE
        LIMIT 1;

        IF v_tenant_id IS NULL THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Security Violation: Specified tenant is inactive or does not exist.',
                    MYSQL_ERRNO = 45213;
        END IF;

        RETURN v_tenant_id;
    END IF;

    -- Mode 2: Direct Database BI User (Tableau / Power BI / SQL Client)
    SELECT tenant_id INTO v_tenant_id
    FROM tenant_user_mapping
    WHERE db_user = v_db_user
      AND (allowed_host_mask = '%' OR v_client_ip LIKE allowed_host_mask)
    LIMIT 1;

    IF v_tenant_id IS NULL THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Authenticated database account not mapped to an active tenant.',
                MYSQL_ERRNO = 45200;
    END IF;

    RETURN v_tenant_id;
END $$

-- 2. Procedure to Set Application Tenant Context on Connection Checkout
CREATE PROCEDURE sp_set_app_tenant_context(
    IN p_tenant_id VARCHAR(64)
)
SQL SECURITY DEFINER
BEGIN
    DECLARE v_db_user VARCHAR(128);
    SET v_db_user = SUBSTRING_INDEX(SESSION_USER(), '@', 1);

    -- Guard 1: Only the dedicated application pool user may set application context
    IF v_db_user <> 'fastapi_app' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Access Denied: Direct database users cannot invoke sp_set_app_tenant_context.',
                MYSQL_ERRNO = 45211;
    END IF;

    -- Guard 2: Parameter non-empty check
    IF p_tenant_id IS NULL OR TRIM(p_tenant_id) = '' THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Invalid Parameter: p_tenant_id cannot be null or blank.',
                MYSQL_ERRNO = 45203;
    END IF;

    -- Guard 3: Verify tenant exists and is active
    IF NOT EXISTS (SELECT 1 FROM app_tenants WHERE tenant_id = p_tenant_id AND is_active = TRUE) THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Specified tenant is inactive or does not exist.',
                MYSQL_ERRNO = 45213;
    END IF;

    -- Set the connection-bound verified tenant context
    SET @app_verified_tenant_id = p_tenant_id;
END $$

-- 3. Procedure to Clear Application Tenant Context upon Connection Return to Pool
CREATE PROCEDURE sp_clear_app_tenant_context()
SQL SECURITY DEFINER
BEGIN
    -- Reset connection state upon checkout return
    SET @app_verified_tenant_id = NULL;
END $$

DELIMITER ;
