# Data Storage and Persistence Audit Report

**Audit Date:** 2026-12-03  
**Scope:** Strictly read-only inspection of the codebase (`backend/`, `dashboard/`, `sql/`, `scripts/`, `src/`, `data/`, `reports/`) and live MySQL 8.4.13 schema (`retail_sales_db` only; `surajdb` untouched).  
**Database Integrity:** Unmodified (`541,909` staged, `541,877` valid Silver, `32` quarantined; active version `UPL_LEGACY_BRONZE_001`, token `1`).

---

## Executive Summary Matrix

| # | Information / Action | Persistence Classification | MySQL Database & Table(s) | Physical Storage Path / Location | Backend / Source File Responsible | Survives App Restart? | Survives Computer Restart? |
|---|---|---|---|---|---|---|---|
| 1 | User registrations & account details | **Persisted in MySQL** (CLI-provisioned only; no web signup) | `retail_sales_db.app_users`, `retail_sales_db.app_tenants`, `retail_sales_db.tenant_user_mapping` | `C:\ProgramData\MySQL\MySQL Server 8.4\Data\retail_sales_db\` (`innodb_file_per_table=ON`) | [001_create_tenants_and_users.sql](../../sql/migrations/001_create_tenants_and_users.sql), [create_admin_user.py](../../scripts/create_admin_user.py), [03_initialize_default_tenant.sql](../../sql/provisioning/03_initialize_default_tenant.sql) | **Yes** | **Yes** |
| 2 | Login & authentication state | **Browser `localStorage` + Stateless JWT** (no server login log) | Read-only check on `retail_sales_db.app_users` & `app_tenants` (`last_login_at` remains `NULL`) | Client browser `localStorage` (`retail_bi_token`, `retail_bi_user`, `retail_bi_tenant`); transient MySQL `@app_verified_tenant_id` | [auth.py](../../backend/app/api/v1/endpoints/auth.py), [security.py](../../backend/app/core/security.py), [deps.py](../../backend/app/api/deps.py), [AuthContext.tsx](../../dashboard/src/context/AuthContext.tsx) | **Partial** (JWT in browser `localStorage` valid up to 60 min if `.env` secret unchanged; MySQL login audit: **No**) | **Partial** (same as app restart) |
| 3 | Uploaded CSV / XLSX files | **Binary file NOT saved to disk**; parsed rows persisted in MySQL | `retail_sales_db.raw_dataset_uploads` (0 rows currently) | Web upload binary: **RAM only** (`io.BytesIO`/`StringIO`), discarded after parse. Parsed rows: `C:\ProgramData\MySQL\MySQL Server 8.4\Data\retail_sales_db\`. Legacy static files: [Online Retail.xlsx](../../data/raw/Online%20Retail.xlsx), `data/processed/online_retail_cleaned.csv` | [datasets.py](../../backend/app/api/v1/endpoints/datasets.py), [dataset_service.py](../../backend/app/services/dataset_service.py#L97-L244) | **No** (original file) / **Yes** (parsed rows in `raw_dataset_uploads`) | **No** (original file) / **Yes** (parsed rows in MySQL) |
| 4 | Upload metadata & processing history | **Persisted in MySQL** | `retail_sales_db.tenant_dataset_upload_registry`, `retail_sales_db.tenant_dataset_prepared_manifest`, `retail_sales_db.tenant_dataset_active_version` | `C:\ProgramData\MySQL\MySQL Server 8.4\Data\retail_sales_db\` | [datasets.py](../../backend/app/api/v1/endpoints/datasets.py), [dataset_service.py](../../backend/app/services/dataset_service.py), [002_create_concurrency_registries.sql](../../sql/migrations/002_create_concurrency_registries.sql), [005_create_medallion_stored_procedures.sql](../../sql/migrations/005_create_medallion_stored_procedures.sql) | **Yes** | **Yes** |
| 5 | Bronze, Staging, Work, Silver & Gold data | **Persisted in MySQL** (Bronze–Silver tables; Gold = dynamic SQL Views) | `retail_transactions`, `raw_dataset_uploads`, `stg_retail_transactions`, `work_retail_transactions`, `silver_retail_transactions`, and 10 `v_gold_*` views | `C:\ProgramData\MySQL\MySQL Server 8.4\Data\retail_sales_db\` (views in MySQL data dictionary, no separate `.ibd`) | [import_to_mysql.py](../../src/import_to_mysql.py), [003_create_pipeline_tables.sql](../../sql/migrations/003_create_pipeline_tables.sql), [005_create_medallion_stored_procedures.sql](../../sql/migrations/005_create_medallion_stored_procedures.sql), [006_create_gold_analytical_views.sql](../../sql/migrations/006_create_gold_analytical_views.sql), [analytics.py](../../backend/app/api/v1/endpoints/analytics.py) | **Yes** | **Yes** |
| 6 | Dashboard filters & user preferences after logout | **Mostly Transient (React RAM)**; only `retail_bi_tenant` stays in `localStorage` | None | Browser RAM (`useState`) for filters/tabs; browser `localStorage` (`retail_bi_tenant`) only | [App.tsx](../../dashboard/src/App.tsx), [AuthContext.tsx](../../dashboard/src/context/AuthContext.tsx#L29-L56), [Header.tsx](../../dashboard/src/components/layout/Header.tsx), tab/view components | **No** (filters) / **Yes** (`retail_bi_tenant` in browser only) | **No** (filters) / **Yes** (`retail_bi_tenant` in browser only) |
| 7 | Generated website reports | **Transient (On-Demand Browser Export)** | None (reads `v_gold_sales_overview`) | No server path. Client-side `data:text/csv` URI download (`financial_statement_<tenant_id>.csv`) | [ReportsViews.tsx](../../dashboard/src/components/views/ReportsViews.tsx#L57-L74), [analytics.py](../../backend/app/api/v1/endpoints/analytics.py#L35-L89) | **No** (server/DB) | **No** (server/DB; only client Downloads folder if user saves) |
| 8 | ML predictions | **Transient (Stateless Per-Request Heuristic)** | None (reads Gold views dynamically) | None | [ml.py](../../backend/app/api/v1/endpoints/ml.py), [ml_service.py](../../backend/app/services/ml_service.py) | **No** | **No** |
| 9 | Future trained ML model artifacts | **Not Implemented** | None (no model registry table exists) | None (no `models/` directory or `.pkl`/`.joblib`/`.onnx`/`.pt`/`.h5` files exist) | None ([ml_service.py](../../backend/app/services/ml_service.py) is heuristic-only) | **N/A** | **N/A** |
| 10 | Application logs & audit records | **Split**: Pipeline/DQ audits **Persisted in MySQL**; App/HTTP logs **Console-only**; MySQL engine logs **On disk** | Pipeline/DQ audits in `tenant_dataset_upload_registry`, `tenant_dataset_prepared_manifest`, `tenant_dataset_active_version`, `stg_retail_transactions`, `work_retail_transactions`. No HTTP/user audit table. | App logs: stdout/stderr only. MySQL error/slow logs: `C:\ProgramData\MySQL\MySQL Server 8.4\Data\<hostname>.err` and `<hostname>-slow.log` (`general_log=OFF`) | [main.py](../../backend/app/main.py), [config.py](../../backend/app/core/config.py), [dataset_service.py](../../backend/app/services/dataset_service.py) | App logs: **No** / MySQL & DQ audits: **Yes** | App logs: **No** / MySQL & DQ audits: **Yes** |

---

## Detailed Verification Findings

### 1. User Registrations & Account Details
- **Schema & Live State:** Defined in [001_create_tenants_and_users.sql](../../sql/migrations/001_create_tenants_and_users.sql). Live queries against `retail_sales_db` confirmed:
  - `app_tenants`: `1` active row (`TENANT_DEFAULT`, `'Primary Commercial Retail Tenant'`).
  - `app_users`: `1` active row (`<admin_user_id>`, `<admin_email>`, role `ADMIN`, created `2026-11-18 13:57:01.749758`).
  - `tenant_user_mapping`: Exists for direct DB BI users (Tableau/Power BI/SQL clients); `fastapi_app` is denied `SELECT` (`ERROR 1142`) per least-privilege provisioning.
- **Website Registration Gap:** Neither [auth.py](../../backend/app/api/v1/endpoints/auth.py) nor [LoginModal.tsx](../../dashboard/src/components/auth/LoginModal.tsx) implements self-service user registration. Accounts must be created via [create_admin_user.py](../../scripts/create_admin_user.py) using Argon2id password hashing (`backend/app/core/security.py`).
- **Physical Path & Durability:** `C:\ProgramData\MySQL\MySQL Server 8.4\Data\retail_sales_db\` (`InnoDB`, `innodb_file_per_table=ON`). Survives both application and computer restarts.

### 2. Login & Authentication Information
- **Backend Authentication ([auth.py](../../backend/app/api/v1/endpoints/auth.py#L45-L120)):** `POST /api/v1/auth/login` executes a read-only `SELECT` joining `app_users` and `app_tenants`, verifies the Argon2id hash, and signs a stateless HS256 JWT (`60` min TTL in [config.py](../../backend/app/core/config.py#L73-L74)).
  - **Observed Gap:** Although `app_users.last_login_at` exists in the table definition, `auth.py` never executes an `UPDATE` on login; live `app_users.last_login_at` is `NULL`. There is no token store, refresh token table, or server-side logout/revocation list.
- **Frontend Session Storage ([AuthContext.tsx](../../dashboard/src/context/AuthContext.tsx), [api.ts](../../dashboard/src/services/api.ts)):**
  - `localStorage['retail_bi_token']`: Bearer JWT (cleared on `logout()` or `401`).
  - `localStorage['retail_bi_user']`: Cached JSON profile (cleared on `logout()` or `401`).
  - `localStorage['retail_bi_tenant']`: Active tenant selector string (persists across logout).
- **Per-Request DB Isolation ([deps.py](../../backend/app/api/deps.py#L67-L94)):** Checkout runs `CALL sp_set_app_tenant_context(:tenant_id)` (sets MySQL session user variable `@app_verified_tenant_id`); teardown runs `CALL sp_clear_app_tenant_context()` (`SET @app_verified_tenant_id = NULL`).

### 3. Uploaded CSV / XLSX Files (Physical Disk vs. Database)
- **Web Uploads (`POST /api/v1/datasets/upload`):** [DatasetService.upload_and_register_file](../../backend/app/services/dataset_service.py#L97-L244) reads the multipart upload entirely into memory (`content = await file.read()`), parses CSV (`io.StringIO`) or XLSX (`openpyxl` over `io.BytesIO`) in memory, and batch-inserts parsed string fields into `retail_sales_db.raw_dataset_uploads`. **No uploaded CSV/XLSX binary file is saved to the server filesystem.** Currently `raw_dataset_uploads` contains `0` rows.
- **Pre-Existing Repository Files on Disk:**
  - Legacy raw workbook: [Online Retail.xlsx](../../data/raw/Online%20Retail.xlsx) (`23,715,344` bytes), loaded into `retail_transactions` by [import_to_mysql.py](../../src/import_to_mysql.py).
  - Offline cleaned CSV: `data/processed/online_retail_cleaned.csv` (`67,013,982` bytes).

### 4. Upload Metadata & Processing History
- **MySQL Tables (`retail_sales_db`):**
  1. `tenant_dataset_upload_registry`: Tracks `upload_id`, `worker_id`, monotonic `current_fencing_token`, `lease_expires_at`, `upload_source_type` (`LEGACY_BRONZE`, `DYNAMIC_CSV`, `DYNAMIC_XLSX`), `source_file_name`, `source_file_size_bytes`. Currently `1` live row (`UPL_LEGACY_BRONZE_001`, `'Online Retail.xlsx'`, token `1`).
  2. `tenant_dataset_prepared_manifest`: Tracks lifecycle `status`, row reconciliation counts (`staged_record_count=541909`, `valid_work_record_count=541877`, `quarantine_record_count=32`), 3-stage reconciliation booleans, `reconciliation_notes`, and lifecycle timestamps.
  3. `tenant_dataset_active_version`: Level-3 routing pointer (`TENANT_DEFAULT` / `ONLINE_RETAIL` -> `UPL_LEGACY_BRONZE_001`, token `1`, `activated_by_user='<admin_user_id>'`).
- **Stored Procedures:** Managed via `sp_init_upload_attempt`, `sp_claim_upload_attempt`, `sp_renew_worker_lease`, `sp_validate_and_prepare_manifest`, `sp_set_active_dataset_version`, and `sp_cleanup_superseded_attempts` in [005_create_medallion_stored_procedures.sql](../../sql/migrations/005_create_medallion_stored_procedures.sql).

### 5. Bronze, Staging, Work, Silver & Gold Layers
- **Physical Storage Location:** `C:\ProgramData\MySQL\MySQL Server 8.4\Data\retail_sales_db\` (`innodb_file_per_table = ON`).
- **Layer Breakdown:**
  - **Bronze:** `retail_transactions` (`541,909` legacy rows) and `raw_dataset_uploads` (`ROW_FORMAT=COMPRESSED`, `0` rows).
  - **Staging:** `stg_retail_transactions` (`ROW_FORMAT=COMPRESSED`, `541,909` rows with SHA-256 `row_fingerprint` and `32` quarantined rows flagged).
  - **Work:** `work_retail_transactions` (`ROW_FORMAT=COMPRESSED`, `541,877` conformed valid rows with `validation_bitmask` and `transaction_type`).
  - **Silver:** `silver_retail_transactions` (`ROW_FORMAT=COMPRESSED`, `PARTITION BY KEY (tenant_id)`, stored generated column `total_amount`; `541,877` valid rows).
  - **Gold:** `10` logical `SQL SECURITY DEFINER` views (`v_gold_*`) defined in [006_create_gold_analytical_views.sql](../../sql/migrations/006_create_gold_analytical_views.sql) (`DEFINER='gold_view_definer'@'localhost'`), evaluated dynamically at query time rather than stored as materialized tables.
- **Least-Privilege Verification:** Live MySQL inspection confirmed `fastapi_app` receives `ERROR 1142` (`SELECT command denied`) when querying `retail_transactions`, `stg_retail_transactions`, `work_retail_transactions`, and `silver_retail_transactions` directly, forcing all analytical reads through the 10 `v_gold_*` views and all pipeline writes through `SQL SECURITY DEFINER` stored procedures.

### 6. Dashboard Filters & User Preferences After Logout
- **In-Memory UI State Only:** Across `dashboard/src/` ([App.tsx](../../dashboard/src/App.tsx), [TrendsTab.tsx](../../dashboard/src/components/tabs/TrendsTab.tsx), [ProductsTab.tsx](../../dashboard/src/components/tabs/ProductsTab.tsx), [DataQualityTab.tsx](../../dashboard/src/components/tabs/DataQualityTab.tsx), [SalesViews.tsx](../../dashboard/src/components/views/SalesViews.tsx), [ProductViews.tsx](../../dashboard/src/components/views/ProductViews.tsx), [CustomerViews.tsx](../../dashboard/src/components/views/CustomerViews.tsx), [MachineLearningViews.tsx](../../dashboard/src/components/views/MachineLearningViews.tsx)), all active tabs, search strings, sort options, repeat-buyer toggles, and ML parameters are held strictly in React `useState`. None are saved to `localStorage`, `sessionStorage`, cookies, or MySQL; all reset on logout or refresh.
- **Static Controls:** In [OverviewTab.tsx](../../dashboard/src/components/tabs/OverviewTab.tsx#L225-L249), the `Last 30 Days`, `Previous 30 Days`, Filter, and `Export` buttons are static JSX without state handlers or API persistence.
- **Browser-Local Exception:** `localStorage['retail_bi_tenant']` ([AuthContext.tsx](../../dashboard/src/context/AuthContext.tsx#L29-L56)) is not cleared on `logout()`, so the Header tenant dropdown selection persists in that browser across logout and restarts until changed or overwritten at next sign-in.

### 7. Generated Reports
- **Website Financial/Audit Reports ([ReportsViews.tsx](../../dashboard/src/components/views/ReportsViews.tsx#L57-L74)):** Rendered on demand from `GET /api/v1/analytics/overview`. `Export Statement (.csv)` builds an in-memory `data:text/csv;charset=utf-8` download link directly in the browser (`financial_statement_${overview.tenant_id}.csv`). **Nothing is saved to MySQL or server disk.**
- **Static Exploratory Figures:** `reports/figures/` contains 4 static PNG plots (`hourly_sales_pattern.png`, `monthly_sales_trend.png`, `top_10_products.png`, `top_international_markets.png`) produced offline by [data_analysis.py](../../src/data_analysis.py), not by the web application.

### 8. ML Predictions
- **Stateless Heuristic Inference ([ml.py](../../backend/app/api/v1/endpoints/ml.py), [ml_service.py](../../backend/app/services/ml_service.py)):** All four ML endpoints (`/segmentation`, `/forecast`, `/purchase-prediction`, `/recommendations`) read live Gold views (`v_gold_customer_rfm_segmentation`, `v_gold_executive_daily_sales`, `v_gold_product_affinity`, `v_gold_product_performance`), compute rule-based heuristic predictions in Python memory, and return JSON directly. **Zero ML predictions or recommendation histories are persisted to MySQL or disk.**

### 9. Future Trained ML Model Artifacts
- **Current Storage Location:** **None configured or implemented.** Search across `backend/`, `dashboard/src/`, `sql/`, `scripts/`, `src/`, `data/`, and `reports/` confirmed zero model artifact files (`.pkl`, `.joblib`, `.onnx`, `.pt`, `.h5`), zero artifact directories in [config.py](../../backend/app/core/config.py), and zero model version/training metadata tables in `retail_sales_db`.

### 10. Application Logs & Audit Records
- **FastAPI & Vite Application Logs:** Ephemeral `stdout`/`stderr` only. [main.py](../../backend/app/main.py) defines no file logging handler, `DB_ECHO=false` in [config.py](../../backend/app/core/config.py#L66), and no `.log` files exist in the project tree.
- **MySQL Engine Logs (Live Verified):**
  - Error log: `C:\ProgramData\MySQL\MySQL Server 8.4\Data\<hostname>.err` (`log_error = .\<hostname>.err`)
  - Slow query log: `C:\ProgramData\MySQL\MySQL Server 8.4\Data\<hostname>-slow.log` (`slow_query_log = ON`)
  - General query log: `OFF` (`general_log_file = <hostname>.log`)
- **Persisted Domain Audit Tables:** Ingestion lineage, fencing tokens, 3-stage reconciliation status, activation user/timestamp, and row-level quarantine reasons (`stg_retail_transactions` + `work_retail_transactions`) persist in MySQL InnoDB. However, there is **no** application-level audit log table for HTTP requests, user logins/logouts, report exports, or ML queries.
