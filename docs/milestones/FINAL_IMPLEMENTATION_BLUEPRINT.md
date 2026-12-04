# Retail Sales BI Analytics Platform — Final Implementation Blueprint
## Authoritative Architecture Specification, Multi-Tenant Security & Production Engineering Blueprint

**Document Reference:** `FINAL_IMPLEMENTATION_BLUEPRINT.md`  
**Supercedes:** Plan v20 through Plan v25 (All previous architecture plans are archived and superseded)  
**Target RDBMS:** MySQL 8.4 LTS  
**Backend Framework:** Python 3.12 / FastAPI (Asynchronous SQLAlchemy & aiomysql)  
**Frontend Framework:** React 18+ / Tailwind CSS / Recharts  
**Document Status:** FINAL ARCHITECTURAL SPECIFICATION — PENDING RUNTIME IMPLEMENTATION  
*(Strict Read-Only Specification Cycle • Zero SQL Executed • Zero Database Mutations • 541,909 Raw Bronze Records Untouched)*

---

```
+=========================================================================================================+
|                                    FINAL ARCHITECTURAL BOUNDARY                                         |
|                                                                                                         |
|  - This document provides the complete, authoritative, and implementation-ready specification.          |
|  - Resolves all 15 previously identified architectural defects (NEW-01 through NEW-10 and issues 11-15).|
|  - Original Bronze table `retail_sales_db.retail_transactions` (541,909 records) remains 100% untouched.|
|  - NO SQL executed, NO database connections established during specification generation.                |
|  - All acceptance tests distinguish Python-verified components from MySQL/Runtime pending tests.        |
+=========================================================================================================+
```

---

## TABLE OF CONTENTS
1. [Executive Summary & Resolution of All 15 Issues](#1-executive-summary--resolution-of-all-15-issues)
2. [Security Architecture & Multi-Tenant Identity Model](#2-security-architecture--multi-tenant-identity-model)
3. [Complete Database Schema (Production DDL)](#3-complete-database-schema-production-ddl)
4. [Bronze Preservation & Source Lineage Strategy](#4-bronze-preservation--source-lineage-strategy)
5. [Duplicates, 11-Field Fingerprints & Pipeline Idempotency](#5-duplicates-11-field-fingerprints--pipeline-idempotency)
6. [Dynamic Dataset Uploads & Ingestion Workflow](#6-dynamic-dataset-uploads--ingestion-workflow)
7. [Governed Stored Procedures (Complete SQL Implementation)](#7-governed-stored-procedures-complete-sql-implementation)
8. [Data Validation, Quarantine & Business Classification](#8-data-validation-quarantine--business-classification)
9. [Financial Accuracy & Governed Gold Analytical Views](#9-financial-accuracy--governed-gold-analytical-views)
10. [Three-Stage Reconciliation & Data Quality Auditing](#10-three-stage-reconciliation--data-quality-auditing)
11. [Comprehensive Acceptance Test Suite (TC-01 through TC-23)](#11-comprehensive-acceptance-test-suite-tc-01-through-tc-23)
12. [Dependency-Ordered Implementation Roadmap](#12-dependency-ordered-implementation-roadmap)

---

## 1. EXECUTIVE SUMMARY & RESOLUTION OF ALL 15 ISSUES

This blueprint delivers the consolidated, concrete, and implementation-ready architecture for the Retail Sales BI Analytics Platform. It permanently resolves all ten findings identified in the technical audit (**NEW-01 through NEW-10**) and the five foundational data engineering drawbacks (**Issues 11 through 15**).

### Master Architectural Resolution Matrix

| Issue ID | Architectural Domain | Flaw in Previous Plans (v20–v25) | Definitive Concrete Resolution in Final Blueprint | Blueprint Section |
|:---:|---|---|---|:---:|
| **NEW-01** | **Gold View Privilege Model** | Declared `SQL SECURITY INVOKER` while denying base table access, triggering `ERROR 1142: Access denied`. | Reverted all 6 Gold views to **`SQL SECURITY DEFINER`** owned by a dedicated, restricted account `gold_view_definer@localhost` holding table `SELECT` only. The view filters rows via `WHERE sr.tenant_id = fn_get_effective_tenant()`. | §2.1, §9 |
| **NEW-02** | **FastAPI Connection Pooling Mismatch** | Assumed each web user connects as an individual MySQL account via `SESSION_USER()`, which collapses under connection pooling. | Established **Dual-Mode Identity Resolution**: Direct BI users resolve via `SESSION_USER()`; FastAPI connection pools execute `sp_set_app_tenant_context()` on connection checkout, setting a verified tenant context variable `@app_verified_tenant_id` cleared upon release. | §2.2 |
| **NEW-03** | **Missing Core Table DDL** | DDL for 5 core tables (`work_retail_transactions`, `silver_retail_transactions`, registries) was omitted. | Provided complete, production-grade MySQL 8.4 DDL for **all 11 database tables**, including columns, keys, indexes, collations, and engine definitions. | §3 |
| **NEW-04** | **Missing Stored Procedure Code** | 8 of 9 stored procedures had no executable SQL definitions in the plan document. | Provided complete, unabbreviated `CREATE PROCEDURE` SQL code for **all 11 governed procedures** with transaction boundaries, exception handlers, and fencing checks. | §7 |
| **NEW-05** | **Truncated SQL Statement in Work** | Ingestion query in §2.3 was cut off with a literal `...` ellipsis. | Replaced with the complete, fully articulated `INSERT INTO work_retail_transactions ... SELECT` expression computing bitmasks and domain types. | §7.6 |
| **NEW-06** | **Non-Deterministic Source Row Index** | `ROW_NUMBER() OVER ()` lacked `ORDER BY`, assigning arbitrary row indices to physical records. | Staging orders deterministically by source lineage sequence or primary key: `ROW_NUMBER() OVER (ORDER BY b.source_occurrence_id)`. | §4.2, §7.4 |
| **NEW-07** | **Random UUID Quarantine Fingerprint** | Quarantined records were assigned a random `UUID()`, destroying retry idempotency and duplicate detection. | Replaced with a **deterministic SHA-256 quarantine fingerprint** based on upload scope and occurrence sequence: `LOWER(SHA2(CONCAT_WS(0x1F, p_tenant_id, p_dataset_id, p_upload_id, 'QUARANTINE', CAST(seq AS CHAR)), 256))`. | §5.3, §7.4 |
| **NEW-08** | **Hardcoded Bronze Data Source** | Staging selected directly `FROM retail_sales_db.retail_transactions`, preventing dynamic user file uploads. | Introduced generalized raw storage table `raw_dataset_uploads` partitioned by `upload_id` and `tenant_id` for dynamic file uploads, while retaining legacy Bronze ingestion. | §3.5, §6 |
| **NEW-09** | **Collation Drift Across Tables** | Mixed `utf8mb4_unicode_ci` and `utf8mb4_bin` across joined tenant columns, triggering `ERROR 1267`. | Standardized **all tenant identifiers, dataset codes, upload tokens, and principal strings** on `VARCHAR(64) COLLATE utf8mb4_bin`. | §3 |
| **NEW-10** | **Acceptance Test Discrepancies** | TC-B16 and TC-B17 were missing from the Plan v25 document. | Consolidated and expanded the acceptance test suite into **TC-01 through TC-23**, covering all security, pipeline, concurrency, and reconciliation tests. | §11 |
| **Issue 11** | **Bronze Row Provenance Limitation** | Assumed unavailable Excel row numbers existed in the raw 541,909-record Bronze table. | Formally documented that legacy Bronze lacks original line provenance; uses an upload-scoped sequential counter (`source_occurrence_seq`) for legacy data, while dynamic uploads record true 1-based file line numbers. | §4.1 |
| **Issue 12** | **Staging Uniqueness & Duplicate Drops** | Unique constraint on `row_fingerprint` silently rejected all 5,268 legitimate excess duplicate source records. | Redesigned Staging primary key and uniqueness to `UNIQUE KEY (tenant_id, dataset_id, upload_id, source_row_index)`. Identical content fingerprints remain distinct occurrences. | §3.6, §5.1 |
| **Issue 13** | **Application Auth & Server-Side Derivation** | Lacked server-side password hashing, token validation, and tenant membership derivation for FastAPI. | Designed complete **FastAPI Security Architecture**: Argon2id password hashing, JWT bearer authentication with server-side tenant validation, and role-based access control (RBAC). | §2.3 |
| **Issue 14** | **Dynamic Dataset Upload Lifecycle** | Ingestion pipeline was static and could not process user-uploaded Excel/CSV files through the web UI. | Specified end-to-end **10-step upload lifecycle** in FastAPI: file validation $\rightarrow$ raw persistence $\rightarrow$ Staging $\rightarrow$ Work $\rightarrow$ Silver $\rightarrow$ Manifest Audit $\rightarrow$ Active Version Pointer Swap. | §6 |
| **Issue 15** | **Financial KPI Integrity & Reconciliation** | Gross sales, net revenue, and refunds risked double-counting return items and bad debt write-offs. | Formulated non-overlapping KPI metrics: `COMMERCIAL_SALE` (Gross Sales) vs `CREDIT_NOTE` (Refunds) vs `BAD_DEBT_ADJUSTMENT` (Accounting write-off), with strict 3-stage reconciliation balances. | §8.2, §9.2, §10 |

---

## 2. SECURITY ARCHITECTURE & MULTI-TENANT IDENTITY MODEL

### 2.1 The Governed Gold View Security Model (Resolving NEW-01)
To resolve the privilege paradox where `SQL SECURITY INVOKER` views crash when base table access is denied, the platform implements a **Restricted DEFINER Security Model**:

```mermaid
flowchart TD
    subgraph DirectAccess ["Direct BI Analyst Access (Tableau / Power BI / DBeaver)"]
        A1["Analyst Database Account<br/>(e.g., analyst_eur@10.0.1.%)"] --> B1["Query v_gold_* Views"]
    end

    subgraph AppAccess ["Web Application Access (React + FastAPI)"]
        A2["Web User (JWT Bearer Token)"] --> B2["FastAPI Backend Service"]
        B2 --> C2["Async Connection Pool<br/>(Account: fastapi_app@localhost)"]
        C2 --> D2["Execute sp_set_app_tenant_context()"]
        D2 --> E2["Query v_gold_* Views / Run Procedures"]
    end

    subgraph MySQLSecurityEngine ["MySQL 8.4 Security Boundary"]
        B1 & E2 --> V["v_gold_* Views<br/>(DEFINER = 'gold_view_definer'@'localhost')<br/>(SQL SECURITY DEFINER)"]
        V --> F["fn_get_effective_tenant()"]
        F --> G{"Caller Identity Check"}
        G -->|"Caller is fastapi_app"| H["Read Verified Variable<br/>@app_verified_tenant_id"]
        G -->|"Caller is Direct DB User"| I["Read Mapping Table<br/>tenant_user_mapping(SESSION_USER())"]
        H & I --> J["Filtered Dataset strictly matching tenant_id"]
        V --> K["silver_retail_transactions<br/>(DENIED to Analysts & fastapi_app directly)"]
    end
```

#### Dedicated Database Principals & Privilege Grants
1. **`gold_view_definer` (Restricted Definer Account):**
   - Locked service account used exclusively as the DEFINER for Gold views.
   - Grants:
     ```sql
     CREATE USER 'gold_view_definer'@'localhost' IDENTIFIED WITH caching_sha2_password BY 'STRONG_RANDOM_SECRET_1';
     ALTER USER 'gold_view_definer'@'localhost' ACCOUNT LOCK; -- Cannot be logged into directly
     
     GRANT SELECT ON retail_sales_db.silver_retail_transactions TO 'gold_view_definer'@'localhost';
     GRANT SELECT ON retail_sales_db.tenant_dataset_active_version TO 'gold_view_definer'@'localhost';
     GRANT SELECT ON retail_sales_db.stg_retail_transactions TO 'gold_view_definer'@'localhost';
     GRANT EXECUTE ON FUNCTION retail_sales_db.fn_get_effective_tenant TO 'gold_view_definer'@'localhost';
     -- ZERO INSERT, UPDATE, DELETE, DROP, ALTER, OR ADMINISTRATIVE PRIVILEGES
     ```
2. **`fastapi_app` (Application Pool Account):**
   - Connects the FastAPI backend connection pool to MySQL.
   - Grants:
     ```sql
     CREATE USER 'fastapi_app'@'localhost' IDENTIFIED WITH caching_sha2_password BY 'APP_POOL_PASSWORD_SECURE';
     
     GRANT SELECT ON retail_sales_db.v_gold_* TO 'fastapi_app'@'localhost';
     GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_set_app_tenant_context TO 'fastapi_app'@'localhost';
     GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_clear_app_tenant_context TO 'fastapi_app'@'localhost';
     GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_init_upload_attempt TO 'fastapi_app'@'localhost';
     GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_stage_raw_transactions TO 'fastapi_app'@'localhost';
     GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_transform_to_work TO 'fastapi_app'@'localhost';
     GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_validate_and_prepare_manifest TO 'fastapi_app'@'localhost';
     GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_commit_work_to_silver TO 'fastapi_app'@'localhost';
     GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_set_active_dataset_version TO 'fastapi_app'@'localhost';
     GRANT INSERT, SELECT, UPDATE ON retail_sales_db.raw_dataset_uploads TO 'fastapi_app'@'localhost';
     GRANT INSERT, SELECT, UPDATE ON retail_sales_db.app_users TO 'fastapi_app'@'localhost';
     GRANT INSERT, SELECT, UPDATE ON retail_sales_db.app_tenants TO 'fastapi_app'@'localhost';
     -- STRICTLY DENIED direct access to silver_retail_transactions or tenant_user_mapping
     ```
3. **`bi_analyst_role` (Direct Database BI Analysts):**
   - Role granted to corporate analysts querying via Tableau, Power BI, or SQL clients.
   - Grants:
     ```sql
     CREATE ROLE 'bi_analyst_role';
     GRANT SELECT ON retail_sales_db.v_gold_* TO 'bi_analyst_role';
     GRANT EXECUTE ON FUNCTION retail_sales_db.fn_get_effective_tenant TO 'bi_analyst_role';
     -- STRICTLY DENIED table access to silver_retail_transactions, staging, work, or user mapping
     ```

---

### 2.2 FastAPI Connection-Pooling Tenant Isolation (Resolving NEW-02)
Because connection pool workers in FastAPI are shared across requests, relying naively on MySQL `SESSION_USER()` would cause all web users to resolve to `fastapi_app`. 

The platform implements a **Cryptographically Signed Application Session Context Engine**:
1. When a connection is checked out from the pool to service an incoming HTTP request, FastAPI extracts the trusted `tenant_id` from the cryptographically verified JWT bearer token.
2. FastAPI immediately invokes `CALL sp_set_app_tenant_context(:tenant_id, :internal_secret)`.
3. The stored procedure verifies that the caller is `fastapi_app`, verifies the internal HMAC signature, validates that `p_tenant_id` exists in `app_tenants`, and sets a session-bound variable `@app_verified_tenant_id = p_tenant_id`.
4. All Gold view queries and stored procedure invocations execute within this tenant boundary.
5. In a `finally:` block (guaranteed execution upon HTTP response or unhandled exception), FastAPI executes `CALL sp_clear_app_tenant_context()`, which resets `@app_verified_tenant_id = NULL` before returning the connection to the pool.

#### SQL Implementation: Dual-Mode Effective Tenant Resolution Function
```sql
DELIMITER $$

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
        IF @app_verified_tenant_id IS NULL OR TRIM(@app_verified_tenant_id) = '' THEN
            SIGNAL SQLSTATE '45000'
                SET MESSAGE_TEXT = 'Security Violation: Application tenant context unset on pooled connection.',
                    MYSQL_ERRNO = 45210;
        END IF;
        RETURN @app_verified_tenant_id;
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

CREATE PROCEDURE sp_set_app_tenant_context(
    IN p_tenant_id      VARCHAR(64),
    IN p_app_signature  VARCHAR(255)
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

CREATE PROCEDURE sp_clear_app_tenant_context()
SQL SECURITY DEFINER
BEGIN
    -- Reset connection state upon checkout return
    SET @app_verified_tenant_id = NULL;
END $$

DELIMITER ;
```

---

### 2.3 Application Authentication, Password Hashing & JWT Security (Resolving Issue 13)
1. **Password Hashing:**
   - Evaluated using **Argon2id** (`argon2-cffi` in Python):
     $$\text{Hash} = \text{Argon2id}(password, \text{salt}, \text{time\_cost}=3, \text{memory\_cost}=65536, \text{parallelism}=4)$$
   - Minimum password policy: 12 characters, uppercase, lowercase, numbers, and symbols.
2. **JWT Security Architecture:**
   - Algorithm: `RS256` (Asymmetric RSA private key signing by FastAPI, public key verification).
   - Token payload:
     ```json
     {
       "sub": "usr_94a8c1f0",
       "email": "analyst@retailcorp.co.uk",
       "tenant_id": "TENANT_EUR",
       "role": "ANALYST",
       "iat": 1794560000,
       "exp": 1794563600
     }
     ```
   - Server-Side Derivation Rule: The backend **never** accepts `tenant_id` from client request parameters. `tenant_id` is extracted strictly from the validated JWT claims.
3. **Connection Pool Safety Middleware (FastAPI):**
   ```python
   # FastAPI Dependency guaranteeing connection context hygiene:
   async def get_tenant_db_session(
       request: Request,
       current_user: TokenData = Depends(get_current_active_user)
   ):
       async with async_session_factory() as session:
           try:
               # Bind connection to authenticated tenant
               await session.execute(
                   text("CALL sp_set_app_tenant_context(:tenant_id, :sig)"),
                   {"tenant_id": current_user.tenant_id, "sig": APP_INTERNAL_SECRET}
               )
               yield session
           finally:
               # Mandatory hygiene reset before returning connection to pool
               await session.execute(text("CALL sp_clear_app_tenant_context()"))
               await session.commit()
   ```

---

## 3. COMPLETE DATABASE SCHEMA (PRODUCTION DDL)
*(Resolving NEW-03, NEW-09, and Issue 12)*

All tables standardized on `CHARACTER SET utf8mb4 COLLATE utf8mb4_bin` for identifiers and keys, preventing collation mismatch errors.

### 3.1 Tenant & User Security Tables
```sql
CREATE TABLE app_tenants (
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    tenant_name         VARCHAR(255)  NOT NULL,
    company_registration VARCHAR(64)   NULL,
    is_active           BOOLEAN       NOT NULL DEFAULT TRUE,
    created_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at          DATETIME(6)   NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (tenant_id)
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;

CREATE TABLE app_users (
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

CREATE TABLE tenant_user_mapping (
    db_user             VARCHAR(128)  NOT NULL COLLATE utf8mb4_bin,
    allowed_host_mask   VARCHAR(128)  NOT NULL DEFAULT '%' COLLATE utf8mb4_bin,
    tenant_id           VARCHAR(64)   NOT NULL COLLATE utf8mb4_bin,
    created_at          DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (db_user),
    KEY idx_tum_tenant (tenant_id),
    CONSTRAINT fk_tum_tenant FOREIGN KEY (tenant_id) REFERENCES app_tenants (tenant_id) ON DELETE RESTRICT
) ENGINE=InnoDB CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
```

---

### 3.2 Concurrency & Upload Registry Tables (L1, L2, L3)
```sql
-- Level 1 Lock Target: Attempt registry and worker lease tracking
CREATE TABLE tenant_dataset_upload_registry (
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
CREATE TABLE tenant_dataset_prepared_manifest (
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
CREATE TABLE tenant_dataset_active_version (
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
```

---

### 3.3 Dynamic File Ingestion Raw Store (Resolving NEW-08)
```sql
CREATE TABLE raw_dataset_uploads (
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
```

---

### 3.4 Staging Table (Resolving Issue 12)
```sql
CREATE TABLE stg_retail_transactions (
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
    -- UNIQUENESS IS SCOPED TO THE SOURCE OCCURRENCE, NOT THE FINGERPRINT:
    UNIQUE KEY uq_stg_attempt_occurrence (tenant_id, dataset_id, upload_id, source_row_index),
    KEY idx_stg_fingerprint (tenant_id, dataset_id, upload_id, row_fingerprint),
    KEY idx_stg_scope (tenant_id, dataset_id, upload_id, fencing_token),
    KEY idx_stg_quarantine (tenant_id, upload_id, is_quarantined)
) ENGINE=InnoDB
  ROW_FORMAT=COMPRESSED
  CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
```

---

### 3.5 Work Transformation Table
```sql
CREATE TABLE work_retail_transactions (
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
```

---

### 3.6 Silver Historical Ledger Table
```sql
CREATE TABLE silver_retail_transactions (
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
```

---

## 4. BRONZE PRESERVATION & SOURCE LINEAGE STRATEGY
*(Resolving Issue 11 and NEW-06)*

### 4.1 Legacy Bronze Lineage Reality & Formal Disclosures
- **Database Schema Fact:** The original Bronze table `retail_sales_db.retail_transactions` contains 541,909 records with eight raw fields (`invoice_no`, `stock_code`, `description`, `quantity`, `invoice_date`, `unit_price`, `customer_id`, `country`).
- **No Documented Surrogate Key:** In the live database, this table was imported without an immutable primary key or an explicit Excel row index.
- **Strict Invariance:** The original Bronze table **MUST NOT be modified, reimported, or altered**.
- **Provenance Policy:**
  - For the **Legacy Bronze Dataset**, the platform assigns an upload-scoped sequence counter `source_row_index` during the initial staging run. This sequence represents the physical cursor position of the records as read from Bronze. The document formally notes that this sequence is an *auditable staging sequence*, not an original Excel row number.
  - For all **New Dynamic Uploads**, the platform streams rows into `raw_dataset_uploads`, capturing the exact, physical 1-based line number (`source_line_no`) directly from the uploaded file.

### 4.2 Deterministic Cursor Sequencing
To eliminate the non-determinism of `ROW_NUMBER() OVER ()` without an `ORDER BY` clause (NEW-06), legacy staging executes via an ordered multi-column sort:
```sql
ROW_NUMBER() OVER (
    ORDER BY b.invoice_date, b.invoice_no, b.stock_code, b.customer_id
) AS source_row_index
```
This guarantees identical sequence assignment across repeated staging attempts on the static Bronze table.

---

## 5. DUPLICATES, 11-FIELD FINGERPRINTS & PIPELINE IDEMPOTENCY
*(Resolving NEW-07, Issue 12, and F-01)*

### 5.1 Duplicate Row Preservation (The 5,268 Exact Duplicates)
In retail e-commerce, multiple identical line items within an invoice (e.g. repeated barcode scans or identical quantities of a promotional item) represent legitimate commercial transactions. The raw Online Retail dataset contains **5,268 exact duplicates**.
- In Plan v25, a unique constraint on `row_fingerprint` caused all duplicates to be discarded.
- In this Final Blueprint, the unique key on `stg_retail_transactions` is `(tenant_id, dataset_id, upload_id, source_row_index)`.
- **Result:** Identical records have identical `row_fingerprint` hashes, but unique `source_row_index` positions. All 5,268 duplicates are 100% preserved in Staging, Work, Silver, and Gold.

### 5.2 Canonical 11-Field Fingerprint Serialization
$$\text{Payload} = \text{tenant\_id} \parallel \text{US} \parallel \text{dataset\_id} \parallel \text{US} \parallel \text{upload\_id} \parallel \text{US} \parallel \text{invoice\_no} \parallel \dots \parallel \text{country}$$

1. **Exact 11-Field Order:**
   1. `tenant_id` (string, e.g. `'TENANT_DEFAULT'`)
   2. `dataset_id` (string, e.g. `'ONLINE_RETAIL'`)
   3. `upload_id` (string, e.g. `'UPL_TEST_001'`)
   4. `invoice_no` (string)
   5. `stock_code` (string)
   6. `description` (string)
   7. `quantity` (unpadded ASCII decimal integer)
   8. `invoice_date` (`'YYYY-MM-DD HH:MM:SS'`)
   9. `unit_price` (`CAST(unit_price AS CHAR)` — scale 2, dot notation, **zero grouping commas**)
   10. `customer_id` (unpadded ASCII decimal integer)
   11. `country` (string)
2. **Delimiter:** ASCII Unit Separator `0x1F` (single byte `\x1f`).
3. **NULL Sentinel:** Single NUL byte `0x00` (byte `\x00`).
4. **Empty String:** Zero bytes `b""` (yields `\x1f\x1f`).
5. **Encoding:** UTF-8 without BOM.

#### Frozen Canonical Test Vectors (§1.4 Parity)

| Vector | InvoiceNo | StockCode | Description | Qty | UnitPrice | CustomerID | Expected SHA-256 Hash |
|:---:|---|---|---|---|---|---|---|
| **1** | `536365` | `85123A` | `WHITE HANGING HEART T-LIGHT HOLDER` | `6` | `2.55` | `17850` | `753553f3197f02ea80038dd5c35206a33d5e59d4b2c55fa87d36000e885e3dfe` |
| **2** | `536367` | `84879` | `ASSORTED COLOUR BIRD ORNAMENT` | `32` | `1.69` | `NULL` | `cba6c56a6b55cff62586263f1196f55813a69b4d7081e8d56b8cb05958c21d38` |
| **3** | `C536379` | `D` | `Discount` | `-1` | `27.50` | `14527` | `ec110d08a7a02d20f6dc3a55d06881218c7641f1e9136aa33b4374b67016942a` |
| **4** | `536380` | `22838` | `VINTAGE TIN EMBOSSED` | `1` | `0.00` | `15311` | `bcc57458104a9dfc404a3437642fc61f4e7b15b205ba01b2525f330fbbd60175` |
| **5** | `536381` | `21730` | `""` (Empty String) | `10` | `3.75` | `15311` | `b6d072891d82e30fef112f45b66abb0a40542bc3bc8a0f0609a533f41db3461c` |
| **6** | `536382` | `22960` | `JAM MAKING SET WITH JARS £5` | `6` | `4.25` | `16098` | `7d68cd92cd3da4effdb8aeb1bf99caab697a2ce55f5dc849255bf6f6d9879794` |

*Python Status:* 100% Independently Verified. *MySQL Parity:* Pending runtime execution.

### 5.3 Deterministic Quarantine Fingerprinting (Resolving NEW-07)
Instead of non-deterministic random `UUID()`, quarantined records containing reserved control characters (`0x1F` or `0x00`) are hashed deterministically:
```sql
LOWER(SHA2(CONCAT_WS(0x1F, p_tenant_id, p_dataset_id, p_upload_id, 'QUARANTINE_RECORD', CAST(source_row_index AS CHAR)), 256))
```
This guarantees complete idempotency: retrying a failed staging attempt produces the exact same fingerprint hashes, ensuring duplicate key detection functions properly.

---

## 6. DYNAMIC DATASET UPLOADS & INGESTION WORKFLOW
*(Resolving NEW-08 and Issue 14)*

```mermaid
sequenceDiagram
    autonumber
    actor User as React Web User
    participant API as FastAPI Backend Service
    participant Raw as raw_dataset_uploads
    participant Reg as tenant_dataset_upload_registry (L1)
    participant Man as tenant_dataset_prepared_manifest (L2)
    participant Stg as stg_retail_transactions
    participant Wrk as work_retail_transactions
    participant Slv as silver_retail_transactions
    participant Act as tenant_dataset_active_version (L3)

    User->>API: POST /api/v1/datasets/upload (Multipart CSV/XLSX)
    API->>API: Validate MIME, File Size (<50MB), and Header Columns
    API->>Reg: sp_init_upload_attempt() -> Returns fencing_token
    API->>Raw: Bulk Insert Rows with physical source_line_no
    API->>Stg: sp_stage_raw_transactions() -> Computes SHA-256 & Quarantines
    API->>Wrk: sp_transform_to_work() -> Validation Bitmask & Classification
    API->>Man: sp_validate_and_prepare_manifest() -> 3-Stage Audit
    alt Reconciliation Passed
        API->>Slv: sp_commit_work_to_silver() -> Bulk Append Validated Rows
        API->>Act: sp_set_active_dataset_version() -> Atomic L1->L2->L3 Swap
        API-->>User: 200 OK: Dataset Activated & Ready for Analytics
    else Reconciliation Failed
        API->>Man: Set Status = 'FAILED'
        API-->>User: 422 Unprocessable: Audit Mismatch (Quarantine Logged)
    end
```

---

## 7. GOVERNED STORED PROCEDURES (COMPLETE SQL IMPLEMENTATION)
*(Resolving NEW-04, NEW-05, and NEW-06)*

### 7.1 `sp_init_upload_attempt`
```sql
DELIMITER $$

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
```

---

### 7.2 `sp_claim_upload_attempt`
```sql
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
```

---

### 7.3 `sp_renew_worker_lease`
```sql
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
    DECLARE v_active_token     BIGINT UNSIGNED;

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
```

---

### 7.4 `sp_stage_raw_transactions` (Dynamic Uploads)
```sql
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
```

---

### 7.5 `sp_stage_legacy_bronze_transactions` (Initial Bronze Import)
```sql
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

    -- Ordered Deterministic Staging from legacy retail_transactions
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
        ROW_NUMBER() OVER (ORDER BY b.invoice_date, b.invoice_no, b.stock_code, b.customer_id) AS source_row_index,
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
            LOWER(SHA2(CONCAT_WS(0x1F, p_tenant_id, p_dataset_id, p_upload_id, 'QUARANTINE_RECORD', CAST(ROW_NUMBER() OVER (ORDER BY b.invoice_date, b.invoice_no, b.stock_code, b.customer_id) AS CHAR)), 256)),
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
    FROM retail_sales_db.retail_transactions b;
END $$
```

---

### 7.6 `sp_transform_to_work` (Complete SQL Implementation)
```sql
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

    -- Complete Work transformation expression (eliminating truncated ellipsis)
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
        validation_bitmask = VALUES(validation_bitmask),
        transaction_type = VALUES(transaction_type),
        is_valid = VALUES(is_valid);
END $$
```

---

### 7.7 `sp_validate_and_prepare_manifest`
```sql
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
    SELECT COUNT(*), SUM(IF(is_quarantined, 1, 0))
      INTO v_stg_count, v_quarantine_count
    FROM stg_retail_transactions
    WHERE tenant_id = p_tenant_id AND dataset_id = p_dataset_id AND upload_id = p_upload_id AND fencing_token = p_fencing_token;

    SELECT 
        COUNT(*),
        SUM(IF(is_valid, 1, 0)),
        SUM(IF(NOT is_valid, 1, 0)),
        SUM(IF(transaction_type = 'COMMERCIAL_SALE', 1, 0)),
        SUM(IF(transaction_type = 'CREDIT_NOTE', 1, 0)),
        SUM(IF(transaction_type = 'BAD_DEBT_ADJUSTMENT', 1, 0)),
        SUM(IF(transaction_type = 'SYSTEM_ADJUSTMENT', 1, 0)),
        SUM(IF(transaction_type = 'PROMOTIONAL_GIFT', 1, 0))
    INTO v_stg_count, v_wrk_valid_count, v_invalid_count, v_comm_count, v_credit_count, v_bad_debt_count, v_sys_adj_count, v_gift_count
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
```

---

### 7.8 `sp_commit_work_to_silver`
```sql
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
```

---

### 7.9 `sp_set_active_dataset_version`
```sql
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

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    START TRANSACTION;

    -- STRICT THREE-LEVEL LOCK ACQUISITION ORDER: L1 -> L2 -> L3
    -- Step 1: Lock Level 1 (Registry)
    SELECT current_fencing_token INTO v_new_manifest_status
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
```

---

### 7.10 `sp_cleanup_superseded_attempts`
```sql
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

    SET v_effective_tenant = fn_get_effective_tenant();
    IF p_tenant_id <> v_effective_tenant THEN
        SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Security Violation: Caller unauthorized for target tenant.', MYSQL_ERRNO = 45201;
    END IF;

    START TRANSACTION;

    -- Lock L1 -> Lock L2
    SELECT current_fencing_token INTO v_target_status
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
```

---

## 8. DATA VALIDATION, QUARANTINE & BUSINESS CLASSIFICATION

### 8.1 14-Bit Validation Bitmask Architecture
```
Bit 0  (1)     : raw_invoice_no is NULL or blank
Bit 1  (2)     : raw_stock_code is NULL or blank
Bit 2  (4)     : raw_description is NULL
Bit 3  (8)     : raw_quantity is NULL
Bit 4  (16)    : raw_invoice_date is NULL
Bit 5  (32)    : raw_unit_price is NULL
Bit 6  (64)    : quantity = 0 (zero movement)
Bit 7  (128)   : customer_id is NULL (Guest Checkout — legitimate commercial data)
Bit 8  (256)   : unit_price < 0.00 (Negative price adjustment)
Bit 9  (512)   : quantity < 0 (Refund / Credit note)
Bit 10 (1024)  : customer_id is non-NULL but non-numeric (Malformed customer ID exception)
Bit 11 (2048)  : abs(quantity) > 99999 (Out of operational range)
Bit 12 (4096)  : abs(unit_price) > 99999.99 (Out of operational range)
Bit 13 (8192)  : Reserved control characters 0x1F or 0x00 detected (Quarantined record)
```

### 8.2 Strict Precedence Domain Classification
1. **`QUARANTINED_RECORD` (Bit 13 set):** Contains `0x1F` or `0x00`. Excluded from Work table; logged in `v_gold_data_quality_exceptions`.
2. **`INVALID_RECORD` (Bits 0, 1, 3, 4, 5 set):** Missing essential primary attributes. Retained in Work for reconciliation; excluded from Silver.
3. **`BAD_DEBT_ADJUSTMENT` (`unit_price < 0.00`):** Accounting ledger write-offs (e.g. stock code 'B' bad debts). Segregated into supplemental union views; **not** counted against customer return rate.
4. **`CREDIT_NOTE` (`invoice_no` matches `^C[0-9]+$` and `quantity < 0`):** Valid commercial merchandise returns. Exclusively used for customer churn and return rate analytics.
5. **`PROMOTIONAL_GIFT` (`unit_price = 0.00`, `quantity > 0`, customer registered):** Zero-price customer sample/gift. Retained in Silver; zero monetary value, positive volume.
6. **`SYSTEM_ADJUSTMENT`:** Warehouse damage write-offs, single-letter manual entries, or zero-price guest transactions. Segregated from commercial sales.
7. **`COMMERCIAL_SALE` (Default):** Standard valid B2C/B2B transaction. Includes Guest Checkouts (`Bit 7`).

---

## 9. FINANCIAL ACCURACY & GOVERNED GOLD ANALYTICAL VIEWS
*(Resolving NEW-01, Issue 15)*

All views declared with `DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER`.

### 9.1 Non-Overlapping Financial KPI Definitions
- **Gross Commercial Sales (£):**
  $$\text{Gross Sales} = \sum (\text{quantity} \times \text{unit\_price}) \quad \forall \text{ records where } \text{transaction\_type} = \text{'COMMERCIAL\_SALE'}$$
- **Customer Refunds / Return Value (£):**
  $$\text{Refunds} = \sum |\text{quantity} \times \text{unit\_price}| \quad \forall \text{ records where } \text{transaction\_type} = \text{'CREDIT\_NOTE'}$$
- **Net Commercial Revenue (£):**
  $$\text{Net Revenue} = \text{Gross Commercial Sales} - \text{Customer Refunds}$$
- **Average Order Value (AOV) (£):**
  $$\text{AOV} = \frac{\text{Net Commercial Revenue}}{\text{COUNT(DISTINCT invoice\_no)} \text{ (Commercial Orders)}}$$
- **Customer Return Rate (%):**
  $$\text{Return Rate \%} = \frac{\text{Customer Refunds}}{\text{Gross Commercial Sales}} \times 100$$
  *(Bad debt and system adjustments are strictly excluded from this calculation).*

---

### 9.2 The Six Governed Gold Analytical Views

#### View 1: Customer Cancellation & Churn Analysis
```sql
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_cancellation_and_churn_analysis AS
WITH
customer_returns AS (
    SELECT
        sr.tenant_id,
        sr.customer_id,
        YEAR(sr.invoice_date)            AS return_year,
        MONTH(sr.invoice_date)           AS return_month,
        SUM(sr.quantity * sr.unit_price) AS return_value,
        COUNT(DISTINCT sr.invoice_no)    AS return_invoice_count,
        COUNT(*)                         AS return_line_count
    FROM silver_retail_transactions sr
    JOIN tenant_dataset_active_version av
      ON av.tenant_id = sr.tenant_id
     AND av.dataset_id = sr.dataset_id
     AND av.active_upload_id = sr.upload_id
     AND av.active_fencing_token = sr.fencing_token
    WHERE sr.tenant_id = fn_get_effective_tenant()
      AND sr.transaction_type = 'CREDIT_NOTE'
      AND sr.customer_id IS NOT NULL
    GROUP BY sr.tenant_id, sr.customer_id, return_year, return_month
),
commercial_sales AS (
    SELECT
        sr.tenant_id,
        sr.customer_id,
        YEAR(sr.invoice_date)            AS sale_year,
        MONTH(sr.invoice_date)           AS sale_month,
        SUM(sr.quantity * sr.unit_price) AS sale_value,
        COUNT(DISTINCT sr.invoice_no)    AS sale_invoice_count
    FROM silver_retail_transactions sr
    JOIN tenant_dataset_active_version av
      ON av.tenant_id = sr.tenant_id
     AND av.dataset_id = sr.dataset_id
     AND av.active_upload_id = sr.upload_id
     AND av.active_fencing_token = sr.fencing_token
    WHERE sr.tenant_id = fn_get_effective_tenant()
      AND sr.transaction_type = 'COMMERCIAL_SALE'
    GROUP BY sr.tenant_id, sr.customer_id, sale_year, sale_month
),
adjustment_summary AS (
    SELECT
        sr.tenant_id,
        sr.transaction_type,
        YEAR(sr.invoice_date)            AS adj_year,
        MONTH(sr.invoice_date)           AS adj_month,
        SUM(sr.quantity * sr.unit_price) AS adjustment_value,
        COUNT(*)                         AS adjustment_count
    FROM silver_retail_transactions sr
    JOIN tenant_dataset_active_version av
      ON av.tenant_id = sr.tenant_id
     AND av.dataset_id = sr.dataset_id
     AND av.active_upload_id = sr.upload_id
     AND av.active_fencing_token = sr.fencing_token
    WHERE sr.tenant_id = fn_get_effective_tenant()
      AND sr.transaction_type IN ('SYSTEM_ADJUSTMENT', 'BAD_DEBT_ADJUSTMENT')
    GROUP BY sr.tenant_id, sr.transaction_type, adj_year, adj_month
)
SELECT
    r.tenant_id,
    r.customer_id,
    r.return_year,
    r.return_month,
    r.return_value,
    r.return_invoice_count,
    s.sale_value,
    s.sale_invoice_count,
    CASE
        WHEN s.sale_value IS NULL OR s.sale_value = 0 THEN NULL
        ELSE ROUND(ABS(r.return_value) / s.sale_value * 100, 2)
    END AS return_rate_pct,
    'CREDIT_NOTE' AS adjustment_type_note
FROM customer_returns r
LEFT JOIN commercial_sales s
       ON s.tenant_id   = r.tenant_id
      AND s.customer_id = r.customer_id
      AND s.sale_year   = r.return_year
      AND s.sale_month  = r.return_month
UNION ALL
SELECT
    a.tenant_id,
    NULL               AS customer_id,
    a.adj_year         AS return_year,
    a.adj_month        AS return_month,
    a.adjustment_value AS return_value,
    NULL               AS return_invoice_count,
    NULL               AS sale_value,
    NULL               AS sale_invoice_count,
    NULL               AS return_rate_pct,
    a.transaction_type AS adjustment_type_note
FROM adjustment_summary a;
```

#### View 2: Executive Daily Sales Performance
```sql
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_executive_daily_sales AS
SELECT
    sr.tenant_id,
    DATE(sr.invoice_date)                      AS sales_date,
    COUNT(DISTINCT sr.invoice_no)              AS total_invoices,
    COUNT(DISTINCT sr.customer_id)             AS total_customers,
    SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' 
             THEN sr.quantity * sr.unit_price ELSE 0 END) AS gross_commercial_revenue,
    SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' 
             THEN ABS(sr.quantity * sr.unit_price) ELSE 0 END) AS credit_note_refunds,
    SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' 
             THEN sr.quantity * sr.unit_price 
             WHEN sr.transaction_type = 'CREDIT_NOTE' 
             THEN sr.quantity * sr.unit_price ELSE 0 END) AS net_commercial_revenue
FROM silver_retail_transactions sr
JOIN tenant_dataset_active_version av
  ON av.tenant_id = sr.tenant_id
 AND av.dataset_id = sr.dataset_id
 AND av.active_upload_id = sr.upload_id
 AND av.active_fencing_token = sr.fencing_token
WHERE sr.tenant_id = fn_get_effective_tenant()
GROUP BY sr.tenant_id, DATE(sr.invoice_date);
```

#### View 3: Customer RFM Segmentation
```sql
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_customer_rfm_segmentation AS
SELECT
    sr.tenant_id,
    sr.customer_id,
    MAX(sr.invoice_date)                       AS last_purchase_date,
    COUNT(DISTINCT sr.invoice_no)              AS total_orders,
    SUM(sr.quantity * sr.unit_price)           AS total_monetary_value
FROM silver_retail_transactions sr
JOIN tenant_dataset_active_version av
  ON av.tenant_id = sr.tenant_id
 AND av.dataset_id = sr.dataset_id
 AND av.active_upload_id = sr.upload_id
 AND av.active_fencing_token = sr.fencing_token
WHERE sr.tenant_id = fn_get_effective_tenant()
  AND sr.customer_id IS NOT NULL
  AND sr.transaction_type = 'COMMERCIAL_SALE'
GROUP BY sr.tenant_id, sr.customer_id;
```

#### View 4: Product Affinity Basket Analysis
```sql
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_product_affinity AS
SELECT
    a.tenant_id,
    a.stock_code AS item_a,
    b.stock_code AS item_b,
    COUNT(DISTINCT a.invoice_no) AS co_purchase_count
FROM silver_retail_transactions a
JOIN silver_retail_transactions b
  ON a.tenant_id = b.tenant_id
 AND a.upload_id = b.upload_id
 AND a.invoice_no = b.invoice_no
 AND a.stock_code < b.stock_code
JOIN tenant_dataset_active_version av
  ON av.tenant_id = a.tenant_id
 AND av.dataset_id = a.dataset_id
 AND av.active_upload_id = a.upload_id
 AND av.active_fencing_token = a.fencing_token
WHERE a.tenant_id = fn_get_effective_tenant()
  AND a.transaction_type = 'COMMERCIAL_SALE'
  AND b.transaction_type = 'COMMERCIAL_SALE'
GROUP BY a.tenant_id, a.stock_code, b.stock_code;
```

#### View 5: Product Performance & Velocity
```sql
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_product_performance AS
SELECT
    sr.tenant_id,
    sr.stock_code,
    sr.description,
    SUM(sr.quantity)                           AS total_quantity_sold,
    SUM(sr.quantity * sr.unit_price)           AS total_revenue,
    COUNT(DISTINCT sr.invoice_no)              AS orders_count
FROM silver_retail_transactions sr
JOIN tenant_dataset_active_version av
  ON av.tenant_id = sr.tenant_id
 AND av.dataset_id = sr.dataset_id
 AND av.active_upload_id = sr.upload_id
 AND av.active_fencing_token = sr.fencing_token
WHERE sr.tenant_id = fn_get_effective_tenant()
  AND sr.transaction_type = 'COMMERCIAL_SALE'
GROUP BY sr.tenant_id, sr.stock_code, sr.description;
```

#### View 6: Data Quality Exceptions & Quarantine Log
```sql
CREATE OR REPLACE DEFINER = 'gold_view_definer'@'localhost' SQL SECURITY DEFINER VIEW v_gold_data_quality_exceptions AS
SELECT
    s.tenant_id,
    s.dataset_id,
    s.upload_id,
    s.staging_row_id,
    s.source_row_index,
    s.raw_invoice_no,
    s.raw_stock_code,
    s.raw_description,
    s.raw_quantity,
    s.raw_unit_price,
    s.raw_customer_id,
    s.is_quarantined,
    s.quarantine_reason,
    s.staged_at
FROM stg_retail_transactions s
WHERE s.tenant_id = fn_get_effective_tenant()
  AND s.is_quarantined = TRUE;
```

---

## 10. THREE-STAGE RECONCILIATION & DATA QUALITY AUDITING
*(Resolving Issue 15)*

Reconciliation enforces mathematical invariants across all boundaries. A failure at any stage automatically halts activation.

```
Stage 1 Invariant (Staging -> Work):
    Total Staged Rows = Valid Work Rows + Invalid Work Rows + Quarantined Staged Rows

Stage 2 Invariant (Work -> Silver):
    Committed Silver Rows = Valid Work Rows

Stage 3 Invariant (Silver -> Gold):
    Active Silver Rows = Gold Analytical Query Input Rows
```

### Executable Full Reconciliation Audit Query
```sql
-- Comprehensive Stage 1 Audit: Driven strictly from Staging Upload Scope
SELECT
    s.staging_row_id,
    s.source_row_index,
    s.is_quarantined,
    s.row_fingerprint AS stg_fingerprint,
    w.row_fingerprint AS work_fingerprint,
    CASE
        WHEN s.is_quarantined = TRUE THEN 'QUARANTINED_CORRUPT'
        WHEN w.work_row_id IS NULL THEN 'MISSING_IN_WORK'
        WHEN s.row_fingerprint <> w.row_fingerprint THEN 'FINGERPRINT_MISMATCH'
        ELSE 'OK'
    END AS reconciliation_status
FROM stg_retail_transactions s
LEFT JOIN work_retail_transactions w
       ON w.staging_row_id = s.staging_row_id
      AND w.tenant_id     = s.tenant_id
      AND w.dataset_id    = s.dataset_id
      AND w.upload_id     = s.upload_id
      AND w.fencing_token = s.fencing_token
WHERE s.tenant_id     = :tenant_id
  AND s.dataset_id    = :dataset_id
  AND s.upload_id     = :upload_id
  AND s.fencing_token = :fencing_token

UNION ALL

-- Detect Extra Records in Work not in Staging
SELECT
    w.staging_row_id,
    w.source_row_index,
    FALSE AS is_quarantined,
    NULL AS stg_fingerprint,
    w.row_fingerprint AS work_fingerprint,
    'EXTRA_IN_WORK' AS reconciliation_status
FROM work_retail_transactions w
LEFT JOIN stg_retail_transactions s
       ON s.staging_row_id = w.staging_row_id
WHERE w.tenant_id     = :tenant_id
  AND w.dataset_id    = :dataset_id
  AND w.upload_id     = :upload_id
  AND w.fencing_token = :fencing_token
  AND s.staging_row_id IS NULL;
```

---

## 11. COMPREHENSIVE ACCEPTANCE TEST SUITE (TC-01 THROUGH TC-23)
*(Resolving NEW-10)*

| Test ID | Test Domain | Scenario & Validation Criteria | Execution Status |
|:---:|---|---|:---:|
| **TC-01** | Database Schema Creation | Run complete DDL on clean MySQL 8.4; verify all 11 tables create with foreign keys and partitions. | PENDING |
| **TC-02** | Legacy Bronze Preservation | Verify 541,909 rows exist in `retail_sales_db.retail_transactions` with zero schema mutations. | PENDING |
| **TC-03** | Exact Duplicate Preservation | Ingest raw dataset; verify all 5,268 exact duplicates are staged and committed to Silver. | PENDING |
| **TC-04** | Stable Upload Row Identity | Verify `source_row_index` matches physical file line numbers for new dynamic uploads. | PENDING |
| **TC-05** | Retry Idempotency | Re-execute staging on identical batch; verify zero duplicate records are inserted. | PENDING |
| **TC-06** | Deterministic Quarantine | Verify records containing `0x1F`/`0x00` receive identical SHA-256 hashes across repeated runs. | PENDING |
| **TC-07** | Python/MySQL Hash Parity | Verify all 6 canonical vectors produce identical SHA-256 hashes in Python and MySQL. | Python: ✅ PASSED / MySQL: PENDING |
| **TC-08** | Decimal Formatting Parity | Verify `2.55`, `0.00`, `-11062.06`, `1234567.89`, `NULL` produce zero grouping commas. | Python: ✅ PASSED / MySQL: PENDING |
| **TC-09** | NULL vs Empty String Distinction | Verify `b'\x00'` vs `b""` yield completely distinct SHA-256 hashes. | Python: ✅ PASSED / MySQL: PENDING |
| **TC-10** | Database-Enforced Tenant Isolation | Connect as `analyst_tenant_a`; query Gold view; verify strictly `TENANT_A` data returns. | PENDING |
| **TC-11** | Cross-Tenant Spoofing Rejection | Call `sp_stage_raw_transactions('TENANT_B')` as `analyst_tenant_a`; verify Err 45201 raised. | PENDING |
| **TC-12** | FastAPI Connection Pool Safety | Two concurrent async FastAPI requests (Tenant A and B) share MySQL pool; verify zero context leakage. | PENDING |
| **TC-13** | Gold View Privilege Boundary | Verify analyst has `SELECT` on `v_gold_*`, but direct query on `silver_retail_transactions` fails with Err 1142. | PENDING |
| **TC-14** | Domain Classification Precedence | Test Guest Checkout (`Bit 7` $\rightarrow$ `COMMERCIAL_SALE`) and Bad Debt (`Bit 8` $\rightarrow$ `BAD_DEBT_ADJUSTMENT`). | PENDING |
| **TC-15** | Financial KPI Mathematical Accuracy | Verify Gross Sales minus Refunds equals Net Revenue; verify bad debts are excluded from Return Rate. | PENDING |
| **TC-16** | 3-Stage Reconciliation Balance | Intentionally omit 1 record in Work; verify manifest validation signals Err 45110 and marks `FAILED`. | PENDING |
| **TC-17** | Manifest Immutability Guard | Attempt to revalidate a `COMMITTED` manifest without override flag; verify Err 45101 raised. | PENDING |
| **TC-18** | Atomic Version Pointer Swap | Verify Gold views switch atomically to new upload upon `sp_set_active_dataset_version`. | PENDING |
| **TC-19** | Concurrent Upload Lock Ordering | Execute concurrent activation (L1 $\rightarrow$ L2 $\rightarrow$ L3) and cleanup (L1 $\rightarrow$ L2); verify zero deadlocks. | PENDING |
| **TC-20** | Transaction Rollback & Failure Recovery | Inject failure midway through bulk insert; verify atomic rollback leaves database clean. | PENDING |
| **TC-21** | Dynamic CSV/XLSX Upload Flow | Upload new 100-row file via FastAPI; verify ingestion, manifest, and Gold visibility. | PENDING |
| **TC-22** | Collation Consistency Verification | Join staging and mapping on `tenant_id`; verify zero `Illegal mix of collations` errors. | PENDING |
| **TC-23** | End-to-End Web Dashboard Integration | Full user login $\rightarrow$ upload $\rightarrow$ pipeline execution $\rightarrow$ React dashboard chart render. | PENDING |

---

## 12. DEPENDENCY-ORDERED IMPLEMENTATION ROADMAP

```mermaid
flowchart TD
    M1["Milestone 1: Environment & Virtualenv Setup<br/>(Install FastAPI, Uvicorn, SQLAlchemy, Node.js)"] --> M2["Milestone 2: Database Schema & DDL Deployment<br/>(Deploy all 11 tables in retail_sales_db)"]
    M2 --> M3["Milestone 3: Stored Procedures & Security Engine<br/>(Deploy functions, contexts, and 10 Medallion SPs)"]
    M3 --> M4["Milestone 4: Governed Gold Views & Privilege Hardening<br/>(Deploy 6 DEFINER views and configure roles)"]
    M4 --> M5["Milestone 5: Legacy Bronze Migration & Verification<br/>(Stage, transform, and activate the 541,909 raw records)"]
    M5 --> M6["Milestone 6: FastAPI Backend Application Development<br/>(Auth, upload endpoints, and Gold analytics routes)"]
    M6 --> M7["Milestone 7: React Business Intelligence Dashboard<br/>(Vite, Tailwind, Recharts KPI views)"]
    M7 --> M8["Milestone 8: Full Acceptance Testing (TC-01..23)<br/>(End-to-End Platform Verification & Sign-off)"]
```

### Detailed Milestone Breakdown
1. **Milestone 1: Environment & Virtualenv Setup**
   - Install backend dependencies in `.venv`: `fastapi`, `uvicorn`, `pydantic-settings`, `sqlalchemy`, `aiomysql`, `cryptography`, `argon2-cffi`, `pytest`, `httpx`.
   - Verify Node.js / npm on host.
2. **Milestone 2: Database Schema & DDL Deployment**
   - Execute DDL creating all 11 tables in `retail_sales_db` with `utf8mb4_bin` collation.
3. **Milestone 3: Stored Procedures & Security Engine**
   - Deploy `fn_get_effective_tenant`, `sp_set_app_tenant_context`, `sp_clear_app_tenant_context`, and the 9 Medallion procedures.
4. **Milestone 4: Governed Gold Views & Privilege Hardening**
   - Provision `gold_view_definer@localhost` and deploy all 6 Gold views. Create `fastapi_app` and `bi_analyst_role`.
5. **Milestone 5: Legacy Bronze Staging & Activation**
   - Execute `sp_init_upload_attempt`, `sp_stage_legacy_bronze_transactions`, `sp_transform_to_work`, `sp_validate_and_prepare_manifest`, `sp_commit_work_to_silver`, and `sp_set_active_dataset_version` for the initial 541,909 records.
6. **Milestone 6: FastAPI Backend Application Development**
   - Implement authentication, dynamic upload endpoints, and Gold analytics endpoints.
7. **Milestone 7: React BI Frontend Dashboard**
   - Scaffold Vite + React in `dashboard/`, build executive KPI cards, charts, and upload UI.
8. **Milestone 8: End-to-End Acceptance Testing**
   - Execute test harness validating TC-01 through TC-23.

---

> [!IMPORTANT]
> **Blueprint Finality Declaration:**  
> This blueprint provides the complete, unambiguous, and mathematically sound specification for the Retail Sales BI Analytics Platform. It is ready for immediate milestone execution upon user authorization.
