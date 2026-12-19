# Milestone 17D — Permanent Dashboard & Gold Layer Performance Optimization Plan

## 1. Root Cause Investigation (`sql/migrations/006_create_gold_analytical_views.sql`)
- Every baseline `v_gold_*` view filters `WHERE sr.tenant_id = fn_get_effective_tenant()`.
- Because `fn_get_effective_tenant()` is `NOT DETERMINISTIC` (required for fail-closed session security), MySQL 8.4 evaluates it **per row** across `silver_retail_transactions` (`541,877` rows in `TENANT_DEFAULT`), forcing `66–72s` full scans on cold hits.
- `v_gold_product_affinity` executes an unbounded self-join on `silver_retail_transactions` (`a.invoice_no = b.invoice_no AND a.stock_code < b.stock_code`), exceeding 30 minutes on large datasets.

## 2. Proposed Permanent Optimization (`sql/migrations/010_permanent_gold_optimization.sql`)
1. **Version-Scoped Tenant-Isolated Summary Tables (`gold_agg_*`):**
   - `gold_agg_sales_overview`, `gold_agg_daily_sales`, `gold_agg_monthly_trends`, `gold_agg_product_performance`, `gold_agg_customer_rfm`, `gold_agg_country_performance`, `gold_agg_product_affinity` (full distinct commercial invoice SKU pair coverage).
   - Scoped strictly by `(tenant_id, dataset_id, upload_id, fencing_token)` and joined against `tenant_dataset_active_version` so staged/concurrent uploads never leak into active views until activation commits.
2. **Atomic Activation-Time Refresh (`sp_refresh_tenant_gold_summaries`):**
   - `SQL SECURITY DEFINER` procedure enforcing `p_tenant_id = fn_get_effective_tenant()`, `START TRANSACTION` / `COMMIT`, and `EXIT HANDLER FOR SQLEXCEPTION` (`ROLLBACK; RESIGNAL;`).
   - Hooked into `DatasetService.activate_dataset()` (`backend/app/services/dataset_service.py`) so newly uploaded datasets in private customer workspaces (`WS_*`) and `TENANT_DEFAULT` refresh summaries automatically before `sp_set_active_dataset_version` switches the active pointer.
3. **Backward-Compatible Optimized `v_gold_*` Views:**
   - Views read from `gold_agg_*` joined to `tenant_dataset_active_version` with `WHERE av.tenant_id = (SELECT fn_get_effective_tenant())`.
4. **Rollback:** `sql/migrations/010_rollback_permanent_gold_optimization.sql` + restoring `sql/migrations/006_create_gold_analytical_views.sql`.

## 3. Isolated MySQL 8.4 Validation Results (`scratch/run_m17d_541k_isolated.py`, port `3307`, 541,877 rows)
- **Dataset Seed:** `541,877` representative synthetic Silver rows (`TENANT_DEFAULT`, `UPL_DEF_1`, `fencing_token=1`, varied 3/22/45-item baskets across 3,600 SKUs, 3,225 identified customers + guest checkouts, commercial sales + credit notes), `500` rows (`WS_ALPHA`, `UPL_ALPHA_1`), `300` work rows (`WS_ALPHA`, `UPL_ALPHA_2`), `200` work rows (`WS_BETA`, `UPL_BETA_1`).
- **Automated Deployment (`scripts/deploy_milestone17d_optimization.py`):**
  - `[1/5]` Applied `010_permanent_gold_optimization.sql` (`441.3 ms`) while baseline `006` views remained live.
  - `[2/5]` Backfilled `TENANT_DEFAULT` (`541,877` rows) in `175,711.13 ms` and `WS_ALPHA` (`500` rows) in `127.51 ms` **before** switching views.
  - `[3/5]` Verified backfill completeness in `gold_agg_sales_overview`.
  - `[4/5]` Switched `v_gold_*` views via `010b_switch_gold_views.sql` (`225.8 ms`).
  - `[5/5]` Post-switch smoke check passed across all active tenants.
- **Before vs After View Timings & Parity (`fastapi_app@localhost`, 541,877 rows):**
  - `v_gold_sales_overview`: `16,008.36 ms` -> `3.61 ms` (`1` row, EXACT parity)
  - `v_gold_executive_daily_sales`: `15,823.68 ms` -> `15.12 ms` (`84` rows, EXACT parity)
  - `v_gold_monthly_sales_trends`: `16,264.05 ms` -> `7.40 ms` (`12` rows, EXACT parity)
  - `v_gold_product_performance`: `18,717.43 ms` -> `416.93 ms` (`3,600` rows, EXACT parity)
  - `v_gold_customer_rfm_segmentation`: `12,121.35 ms` -> `451.17 ms` (`3,225` rows, EXACT parity)
  - `v_gold_country_performance`: `16,323.88 ms` -> `7.31 ms` (`3` rows, EXACT parity)
  - `v_gold_product_affinity`: `TIMEOUT (>60,000 ms, error 3024)` -> `14,615.87 ms` (`145,440` full-pair rows; `WS_ALPHA` ground-truth parity EXACT)
- **Concurrent Activation, Failure Guard & Rollback:**
  - Simultaneous activation (`WS_ALPHA` `UPL_ALPHA_2` `346.95 ms`, `WS_BETA` `UPL_BETA_1` `264.66 ms`) succeeded with strict tenant isolation (`60,000.00` vs `18,000.00`).
  - `DatasetService.activate_dataset` blocks activation (`409 Conflict` + `rollback()`) if `sp_refresh_tenant_gold_summaries` fails post-migration (`test_milestone17d_migration_sql.py`: `3 passed in 1.63s`).
  - `010_rollback_permanent_gold_optimization.sql` + `006_create_gold_analytical_views.sql` restored baseline views cleanly with all `541,877` `TENANT_DEFAULT` Silver rows intact and `0` `gold_agg_*` tables remaining.

## 4. Approval Gate & Remaining Risks
- **Live DDL Status:** Migration `010` / `010b` has **NOT** been executed on live `retail_sales_db` (port `3306`) or `surajdb`, pending explicit user approval.
- **Remaining Risks for Live Deployment:**
  1. Initial live `sp_refresh_tenant_gold_summaries` backfill on `TENANT_DEFAULT` (`541,877` rows) takes ~3 minutes (`~176s` in isolated 541,877-row testing), so live deployment must use `--backfill-timeout-sec 300` (or higher if `Online Retail` has denser baskets than synthetic data).
  2. During backfill (`[2/5]`), baseline `006` views remain live until `[4/5]` (`010b_switch_gold_views.sql`), avoiding empty views; if any step fails, `deploy_milestone17d_optimization.py` automatically runs rollback recovery.
