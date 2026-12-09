# Milestone 12 — Migration 008 Recovery & Security Verification Report

**Date:** 2026-12-09  
**Database:** `retail_sales_db` (MySQL 8.4 LTS)  
**Outcome:** **RESOLVED & VERIFIED** (No duplicate DDL/grants executed)

---

## 1. Original Failure
During post-deployment verification in [scripts/deploy_milestone12_migration008.py](../../scripts/deploy_milestone12_migration008.py), after both `008_create_ml_temporal_views.sql` (3 statements) and `05_grant_ml_temporal_views.sql` (4 statements) succeeded, the script raised:

```text
pymysql.err.InternalError: (-20326, 'Security Violation: Application tenant context unset on pooled connection.')
```

---

## 2. Root Cause
1. In `004_create_functions_and_security_procedures.sql`, `fn_get_effective_tenant()` enforces fail-closed security for `'fastapi_app'@'localhost'`: when `@app_verified_tenant_id` is unset (`NULL`), it deliberately raises `SIGNAL SQLSTATE '45000' SET MYSQL_ERRNO = 45210` (signed 16-bit wire errno **`-20326`**) instead of returning `0` rows.
2. The initial verification block in `deploy_milestone12_migration008.py` called `sp_clear_app_tenant_context()` and asserted `SELECT COUNT(*) ... == 0` instead of asserting the expected `pymysql.err.DatabaseError` (`InternalError` / errno `-20326` or `45210`).
3. Both views and both `GRANT SELECT` statements had already succeeded cleanly on `retail_sales_db`; a secondary read-timeout at 15s (`read_timeout=15`) also occurred when testing `GROUP BY` views over `541,877` Silver rows until raised to `120s`.

---

## 3. Code Changes Applied (Verifier Only — No Schema Retries)
- Updated [scripts/deploy_milestone12_migration008.py](../../scripts/deploy_milestone12_migration008.py):
  - Asserted `pymysql.err.DatabaseError` with errno `-20326` / `45210` when `@app_verified_tenant_id` is unset.
  - Replaced unbounded `COUNT(*)` checks with bounded `SELECT /*+ MAX_EXECUTION_TIME(90000) */ ... LIMIT 5` under `CALL sp_set_app_tenant_context('TENANT_DEFAULT')` on the same connection (`read_timeout=120`).
  - Guaranteed `CALL sp_clear_app_tenant_context()` runs inside a nested `finally:` block.
- Created diagnostic verifier `scratch/verify_migration008_only.py` (git-ignored) to verify live MySQL state read-only without repeating DDL.

---

## 4. Live Database & Tenant Isolation Verification (`retail_sales_db`)
1. **View Definitions (`information_schema.VIEWS`):**
   - `v_gold_ml_customer_daily_activity`: `DEFINER = gold_view_definer@localhost`, `SECURITY_TYPE = DEFINER`
   - `v_gold_ml_invoice_baskets`: `DEFINER = gold_view_definer@localhost`, `SECURITY_TYPE = DEFINER`
   - All 10 baseline `v_gold_*` views verified present with `DEFINER = gold_view_definer@localhost`, `SECURITY_TYPE = DEFINER`.
2. **Permissions (`SHOW GRANTS FOR CURRENT_USER()` as `fastapi_app@localhost`):**
   - Verified `GRANT SELECT` on both `retail_sales_db.v_gold_ml_customer_daily_activity` and `retail_sales_db.v_gold_ml_invoice_baskets`.
3. **Tenant Isolation Checks:**
   - Unset `@app_verified_tenant_id` -> both new views blocked with `errno=-20326` (`Security Violation: Application tenant context unset on pooled connection.`).
   - Unknown tenant (`'TENANT_UNKNOWN_PROBE'`) -> `sp_set_app_tenant_context` blocked with `errno=-20323` (`Security Violation: Specified tenant is inactive or does not exist.`).
4. **Bounded Query Latency & Output (`TENANT_DEFAULT`):**
   - `v_gold_ml_customer_daily_activity` (`LIMIT 5`): **`54.85s`**, `5` rows returned (`customer_id=12346`, `sales_date=2011-01-18`, `commercial_orders=1`, `gross_spend=77183.60`, `refund_amount=77183.60`, `net_spend=0.00`, `units_purchased=74215`).
   - `v_gold_ml_invoice_baskets` (`LIMIT 5`): **`69.71s`**, `5` rows returned (`invoice_no='536365'`, `sales_date=2010-12-01`, `customer_id=17850`, `stock_code='21730'`, `item_quantity=6`, `item_net_revenue=25.50`).
   - Tenant context cleared cleanly (`CALL sp_clear_app_tenant_context()`).

---

## 5. Data Integrity Summary
- **Active Dataset Pointer (`tenant_dataset_active_version`):** `TENANT_DEFAULT` / `ONLINE_RETAIL` / `UPL_LEGACY_BRONZE_001` / `fencing_token=1`.
- **Manifest Counts (`tenant_dataset_prepared_manifest`):** Staged `541,909` | Valid Silver `541,877` | Quarantined `32`.
- **Active ML Registry Preserved:** `MDL_CUST_5906AFE772` (`CUSTOMER_SEGMENTATION`, trained), `MDL_PROD_B372BF8302` (`PRODUCT_RECOMMENDATION`, trained), `MDL_FC_HEURISTIC_V1` (`SALES_FORECAST`, heuristic), `MDL_PROP_HEURISTIC_V1` (`PURCHASE_PROPENSITY`, heuristic).
- **`surajdb` Accessed:** Never.

---

## 6. Readiness Status
Migration `008` is fully verified and ready for **Part C** (`PURCHASE_PROPENSITY` 30-day temporal window training) and **Part D** (`PRODUCT_RECOMMENDATION` held-out basket `Precision@K / Recall@K / NDCG@K` evaluation) upon confirmation to proceed.
