# Project Architecture — Retail Sales BI Analytics Platform

## 1. High-Level Stack
- **Frontend (`dashboard/`):** React 18, TypeScript, Vite (`http://127.0.0.1:5173`, proxying `/api/v1` to `:8000`), Tailwind CSS, Recharts, Lucide React.
- **Backend (`backend/`):** FastAPI (`http://127.0.0.1:8000`), async SQLAlchemy + `aiomysql`, Pydantic v2 Settings, Argon2id password hashing, HS256 JWT authentication.
- **Database (`sql/`):** MySQL 8.4 LTS (`retail_sales_db`) implementing a multi-tenant Medallion pipeline (`Bronze -> Staging -> Work -> Silver -> Gold`).

## 2. Multi-Tenant Security & Session Hygiene
- **Authentication:** `POST /api/v1/auth/login` verifies credentials in `app_users` + `app_tenants` using Argon2id and issues an HS256 JWT (`60` minute TTL) carrying `sub`, `email`, `tenant_id`, and `role`.
- **Connection-Scoped Tenant Binding ([backend/app/api/deps.py](../backend/app/api/deps.py)):**
  1. On connection checkout, FastAPI executes `CALL sp_set_app_tenant_context(:tenant_id)` to bind `@app_verified_tenant_id`.
  2. Queries execute against `SQL SECURITY DEFINER` Gold views (`v_gold_*`) owned by locked account `'gold_view_definer'@'localhost'`, filtering via `fn_get_effective_tenant()`.
  3. On teardown (`finally`), FastAPI executes `CALL sp_clear_app_tenant_context()` (`SET @app_verified_tenant_id = NULL`) before returning the connection to the pool.
- **Least-Privilege Isolation:** `fastapi_app@localhost` cannot directly `SELECT` from `retail_transactions`, `stg_retail_transactions`, `work_retail_transactions`, or `silver_retail_transactions`, preventing cross-tenant or un-audited table scans.

## 3. Data Flow & Concurrency Control
- **Three-Level Locking Hierarchy:**
  - **L1 (`tenant_dataset_upload_registry`):** Monotonic fencing tokens & worker lease expiry.
  - **L2 (`tenant_dataset_prepared_manifest`):** Lifecycle status (`INITIALIZING` -> `PREPARED` -> `COMMITTED` -> `ACTIVE` / `SUPERSEDED`) and 3-stage count reconciliation.
  - **L3 (`tenant_dataset_active_version`):** Atomic pointer directing all Gold analytical views to the active `upload_id` and `fencing_token`.
- **Dynamic Upload Flow:** `POST /api/v1/datasets/upload` parses CSV/XLSX in memory -> inserts raw lines into `raw_dataset_uploads` -> `POST /process` stages (`sp_stage_raw_transactions`), transforms (`sp_transform_to_work`), and reconciles (`sp_validate_and_prepare_manifest`) -> `POST /activate` commits to `silver_retail_transactions` and atomically swaps `tenant_dataset_active_version`.

## 4. Analytical Latency Safeguards
- The restored baseline Gold views (Migration 006) remain unmodified.
- Because `v_gold_product_affinity` executes an unoptimized self-join over `541,877` Silver rows with per-row `fn_get_effective_tenant()` evaluation, both `/api/v1/ml/recommendations` (`MAX_EXECUTION_TIME(2000)` + velocity fallback) and `/api/v1/analytics/affinity` (`MAX_EXECUTION_TIME(15000)` + clean rollback + HTTP `504`) enforce bounded query execution to prevent orphaned long-running MySQL queries.
