-- ==============================================================================
-- Script: scripts/set_root_admin_only.sql
-- Purpose: Remove admin privileges from surajkrishnagowda2007@gmail.com and
--          ensure only surajkrishnagowda1107@gmail.com holds ADMIN role.
-- Target Database: retail_sales_db (MySQL 8.4 LTS)
-- ==============================================================================

USE retail_sales_db;

-- 1. Demote surajkrishnagowda2007@gmail.com in app_users to standard ANALYST
UPDATE app_users
SET user_role = 'ANALYST'
WHERE LOWER(email) = 'surajkrishnagowda2007@gmail.com';

-- 2. Revoke any active delegated admin grant for surajkrishnagowda2007@gmail.com
UPDATE admin_access_grants
SET status = 'REVOKED',
    revoked_at = NOW(),
    revoked_by_email = 'surajkrishnagowda1107@gmail.com'
WHERE LOWER(email) = 'surajkrishnagowda2007@gmail.com'
  AND status = 'ACTIVE';

-- 3. Promote surajkrishnagowda1107@gmail.com to ADMIN on TENANT_DEFAULT (if row exists)
UPDATE app_users
SET user_role = 'ADMIN',
    tenant_id = 'TENANT_DEFAULT',
    is_active = TRUE
WHERE LOWER(email) = 'surajkrishnagowda1107@gmail.com';
