# Database & Medallion Pipeline

## SQL Migrations (`sql/migrations/`)
1. `001_create_tenants_and_users.sql` — `app_tenants`, `app_users`, `tenant_user_mapping`
2. `002_create_concurrency_registries.sql` — Level 1–3 upload/manifest/active-pointer registries
3. `003_create_pipeline_tables.sql` — `raw_dataset_uploads`, `stg_retail_transactions`, `work_retail_transactions`, `silver_retail_transactions`
4. `004_create_functions_and_security_procedures.sql` — `fn_get_effective_tenant()`, `sp_set_app_tenant_context()`, `sp_clear_app_tenant_context()`
5. `005_create_medallion_stored_procedures.sql` — Governed upload, staging, transform, reconciliation, commit, activation, and cleanup procedures
6. `006_create_gold_analytical_views.sql` — 10 `SQL SECURITY DEFINER` views (`v_gold_*`, `DEFINER='gold_view_definer'@'localhost'`)

## Baseline Integrity Snapshot
- Legacy Bronze (`retail_transactions`) / Staged (`stg_retail_transactions`): `541,909` records
- Valid Silver (`silver_retail_transactions`): `541,877` records
- Quarantined Exceptions: `32` records
- Active Pointer: `TENANT_DEFAULT` / `ONLINE_RETAIL` / `UPL_LEGACY_BRONZE_001` (Fencing Token `1`)
