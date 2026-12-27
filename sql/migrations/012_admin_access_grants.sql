-- ==============================================================================
-- Migration: 012_admin_access_grants.sql
-- Description: Milestone 20D — Root Admin & Delegated Admin Access Grants
-- RDBMS: MySQL 8.4 LTS
-- Status: PENDING EXPLICIT USER APPROVAL BEFORE RUNTIME EXECUTION
-- ==============================================================================

USE retail_sales_db;

CREATE TABLE IF NOT EXISTS admin_access_grants (
    grant_id            VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    email               VARCHAR(255)  NOT NULL COLLATE utf8mb4_bin,
    duration_tier       ENUM('1_WEEK', '4_WEEKS', '6_WEEKS', 'PERMANENT') NOT NULL,
    granted_by_email    VARCHAR(255)  NOT NULL COLLATE utf8mb4_bin,
    granted_at          DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at          DATETIME      NULL,
    revoked_at          DATETIME      NULL,
    revoked_by_email    VARCHAR(255)  NULL COLLATE utf8mb4_bin,
    status              ENUM('ACTIVE', 'EXPIRED', 'REVOKED') NOT NULL DEFAULT 'ACTIVE',
    notes               VARCHAR(255)  NULL,
    PRIMARY KEY (grant_id),
    KEY idx_aag_email_status_exp (email, status, expires_at)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
