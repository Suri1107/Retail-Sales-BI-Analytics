# Database Architecture — `retail_sales_db` (MySQL 8.4 LTS)

## 1. Storage Engine & Physical Layout
- **Database Name:** `retail_sales_db` (access to `surajdb` is strictly forbidden in config and tests).
- **Engine & Row Format:** `InnoDB` with `innodb_file_per_table = ON`; high-volume Medallion tables (`raw_dataset_uploads`, `stg_retail_transactions`, `work_retail_transactions`, `silver_retail_transactions`) use `ROW_FORMAT=COMPRESSED` and `utf8mb4_bin` collation.
- **Partitioning:** `silver_retail_transactions` uses `PARTITION BY KEY (tenant_id)` with composite primary key `(silver_row_id, tenant_id)` and stored generated column `total_amount = quantity * unit_price`.

## 2. Schema Inventory

### Identity & Governance Tables (`001_create_tenants_and_users.sql`)
- `app_tenants`: Master tenant directory (`tenant_id`, `tenant_name`, `is_active`).
- `app_users`: FastAPI web accounts (`user_id`, `tenant_id`, `email`, Argon2id `password_hash`, `user_role`, `is_active`, `last_login_at`).
- `tenant_user_mapping`: Direct SQL/BI user-to-tenant host mapping.

### Concurrency & Lineage Registries (`002_create_concurrency_registries.sql`)
- `tenant_dataset_upload_registry` (L1): Upload attempt leases & monotonic `current_fencing_token`.
- `tenant_dataset_prepared_manifest` (L2): Lifecycle status, 3-stage reconciliation flags, and row counts.
- `tenant_dataset_active_version` (L3): Single active `(active_upload_id, active_fencing_token)` pointer per `(tenant_id, dataset_id)`.

### Medallion Pipeline Tables (`003_create_pipeline_tables.sql`)
- **Bronze:** `retail_transactions` (legacy 8-column table, `541,909` rows) & `raw_dataset_uploads` (dynamic web uploads).
- **Staging:** `stg_retail_transactions` (SHA-256 11-field `row_fingerprint`, `0x1F`/`0x00` quarantine isolation).
- **Work:** `work_retail_transactions` (conformed parsed types, `transaction_type`, `validation_bitmask`).
- **Silver:** `silver_retail_transactions` (immutable audited valid transactions, `541,877` baseline rows).

### Gold Analytical Layer (`006_create_gold_analytical_views.sql`)
10 `SQL SECURITY DEFINER` views (`DEFINER = 'gold_view_definer'@'localhost'`):
1. `v_gold_sales_overview`
2. `v_gold_executive_daily_sales`
3. `v_gold_monthly_sales_trends`
4. `v_gold_product_performance`
5. `v_gold_customer_rfm_segmentation`
6. `v_gold_country_performance`
7. `v_gold_cancellation_and_churn_analysis`
8. `v_gold_product_affinity`
9. `v_gold_data_quality_metrics`
10. `v_gold_data_quality_exceptions`

## 3. Stored Routines (`004` & `005`)
- **Tenant Context:** `fn_get_effective_tenant()`, `sp_set_app_tenant_context`, `sp_clear_app_tenant_context`
- **Pipeline:** `sp_init_upload_attempt`, `sp_claim_upload_attempt`, `sp_renew_worker_lease`, `sp_stage_raw_transactions`, `sp_stage_legacy_bronze_transactions`, `sp_transform_to_work`, `sp_validate_and_prepare_manifest`, `sp_commit_work_to_silver`, `sp_set_active_dataset_version`, `sp_cleanup_superseded_attempts`

## 4. Persistence Architecture Tables (`007_create_persistence_architecture.sql` & `04_grant_persistence_tables.sql`)
Nine strictly additive `InnoDB` (`utf8mb4_bin`) tables scoped by `tenant_id` (foreign-keyed to `app_tenants`):
- **User Audit & Preferences:** `app_user_login_history`, `app_user_activity_logs`, `app_user_preferences`, `app_tenant_settings`
- **Dataset Archival:** `tenant_dataset_file_archive` (links `(tenant_id, dataset_id, upload_id, fencing_token)` to relative path under `storage/uploads/` and `file_sha256`)
- **Analytics & Reports:** `analytics_saved_configs`, `analytics_generated_reports`
- **ML Registry & Inference Audit:** `ml_model_registry` (seeded with 4 baseline `MDL_*_HEURISTIC_V1` entries), `ml_prediction_history` (foreign-keyed to `ml_model_registry.model_version_id`)

`fastapi_app@localhost` receives least-privilege `SELECT, INSERT, UPDATE` (plus `DELETE` only on `analytics_saved_configs`, and append-only `SELECT, INSERT` on `app_user_activity_logs` and `ml_prediction_history`), while Bronze (`541,909`), Silver (`541,877`), and the 10 baseline `v_gold_*` views remain untouched.
