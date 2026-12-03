-- ==============================================================================
-- Migration: 001_create_tenants_and_users.sql
-- Description: Tenant & User Identity and Authentication Core Tables
-- Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §3.1
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

-- 1. Master Tenants Directory
CREATE TABLE IF NOT EXISTS app_tenants (
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    tenant_name         VARCHAR(255)  NOT NULL,
    company_registration VARCHAR(64)   NULL,
    is_active           BOOLEAN       NOT NULL DEFAULT TRUE,
    created_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 2. Master Application Users Directory (FastAPI Web Users)
CREATE TABLE IF NOT EXISTS app_users (
    user_id             VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    email               VARCHAR(255)  NOT NULL COLLATE utf8mb4_bin,
    password_hash       VARCHAR(255)  NOT NULL,
    full_name           VARCHAR(255)  NOT NULL,
    user_role           ENUM('ADMIN', 'ANALYST', 'AUDITOR', 'OPERATOR') NOT NULL DEFAULT 'ANALYST',
    is_active           BOOLEAN       NOT NULL DEFAULT TRUE,
    created_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    last_login_at       DATETIME(6)   NULL,
    PRIMARY KEY (user_id),
    UNIQUE KEY uq_user_email (email),
    KEY idx_user_tenant (tenant_id),
    CONSTRAINT fk_user_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

-- 3. Direct Database Account Mapping (Tableau / Power BI / SQL Client Users)
CREATE TABLE IF NOT EXISTS tenant_user_mapping (
    db_user             VARCHAR(128)  NOT NULL COLLATE utf8mb4_bin,
    allowed_host_mask   VARCHAR(128)  NOT NULL DEFAULT '%' COLLATE utf8mb4_bin,
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    created_at          DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (db_user),
    KEY idx_tum_tenant (tenant_id),
    CONSTRAINT fk_tum_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
