# System Architecture

- **Frontend:** React 18 + TypeScript + Vite (`dashboard/`), proxying `/api/v1` to FastAPI (`http://127.0.0.1:8000`).
- **Backend:** FastAPI (`backend/app/main.py`) with async SQLAlchemy (`aiomysql`), Argon2id password verification, HS256 JWT authentication, and fail-closed tenant context binding (`sp_set_app_tenant_context` / `sp_clear_app_tenant_context`).
- **Database:** MySQL 8.4 LTS (`retail_sales_db`) implementing a Medallion pipeline (`Bronze -> Staging -> Work -> Silver -> Gold`) with 3-level concurrency locking (`tenant_dataset_upload_registry` -> `tenant_dataset_prepared_manifest` -> `tenant_dataset_active_version`).
