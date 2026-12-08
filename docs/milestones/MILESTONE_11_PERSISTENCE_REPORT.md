# Milestone 11 — Complete Data Persistence Architecture Report

**Date Completed:** 2026-12-08  
**Database:** `retail_sales_db` (MySQL 8.4 LTS)  
**Status:** Verified & Synchronized  

---

## 1. Objective
Establish durable persistence across user identity/audit/preferences, original dataset archival/recovery, saved analytics configurations and generated report snapshots, and reproducible ML model training, artifact registry, and prediction provenance—while strictly preserving `retail_transactions` (`541,909` rows), `silver_retail_transactions` (`541,877` rows), the 10 baseline `v_gold_*` views, existing stored procedures, and multi-tenant isolation.

---

## 2. Architecture & Schema Summary

### 2.1 Additive MySQL Persistence Schema (`sql/migrations/007_create_persistence_architecture.sql` & `sql/provisioning/04_grant_persistence_tables.sql`)
Deployed safely via [scripts/deploy_milestone11_persistence.py](../../scripts/deploy_milestone11_persistence.py):
1. `app_user_login_history` — Tracks login status (`SUCCESS`, `FAILED_CREDENTIALS`, `ACCOUNT_DISABLED`, `TENANT_DISABLED`), IP address, user-agent, and failure reason.
2. `app_user_activity_logs` — Append-only tenant-scoped audit trail (`LOGIN`, `USER_REGISTER`, `USER_UPDATE`, `PREFERENCE_UPDATE`, `TENANT_SETTINGS_UPDATE`, `DATASET_UPLOAD`, `DATASET_PROCESS`, `DATASET_ACTIVATE`, `ANALYTICS_CONFIG_SAVE`, `ANALYTICS_CONFIG_DELETE`, `REPORT_GENERATE`, `ML_MODEL_TRAIN`, `ML_MODEL_ACTIVATE`, `ML_PREDICTION`).
3. `app_user_preferences` — Persisted default tab, date range, sort column, filter JSON, and UI settings JSON per `(tenant_id, user_id)`.
4. `app_tenant_settings` — Tenant-scoped currency, timezone, retention policy, and max upload limits (`TENANT_DEFAULT` seeded).
5. `tenant_dataset_file_archive` — Metadata and SHA-256 integrity checksums for original uploaded CSV/XLSX files preserved under `storage/uploads/`.
6. `analytics_saved_configs` — Personal and tenant-shared filter presets (`section_tab`, `filters_json`).
7. `analytics_generated_reports` — Report metadata, JSON KPI snapshots, dataset lineage (`active_upload_id`, `active_fencing_token`), and CSV download reference under `storage/reports/`.
8. `ml_model_registry` — Tracks both seeded heuristic baselines (`MDL_SEG_HEURISTIC_V1`, `MDL_FC_HEURISTIC_V1`, `MDL_PROP_HEURISTIC_V1`, `MDL_REC_HEURISTIC_V1`, `is_heuristic = TRUE`) and trained reproducible models (`is_heuristic = FALSE`) stored under `storage/models/`.
9. `ml_prediction_history` — Foreign-keyed inference log linking every prediction (`prediction_id`) to `model_version_id`, parameters, output summary, latency (`ms`), and dataset version.

### 2.2 Externalized Storage (Outside GitHub)
Configured via `STORAGE_ROOT` in [backend/app/core/config.py](../../backend/app/core/config.py) and excluded in [.gitignore](../../.gitignore) and [scripts/git_backup.ps1](../../scripts/git_backup.ps1):
- `storage/uploads/<tenant_id>/<dataset_id>/<upload_id>/`
- `storage/reports/<tenant_id>/<report_id>.csv`
- `storage/models/<tenant_id>/<model_name>/<version_tag>/` (`model_artifact.json`, `experiment_manifest.json`)

---

## 3. Backend, Frontend & Testing Summary

- **Backend APIs:**
  - `auth.py` & `audit_service.py`: `last_login_at` updates, `/register`, `/users`, `/users/{id}`, `/login-history`, `/activity`, `/preferences`, `/tenant-settings`.
  - `datasets.py` & `dataset_service.py`: Disk archival during `/upload`, SHA-256 checksums, `/datasets/history`, and path-traversal-guarded `/datasets/archive/{upload_id}/download`.
  - `analytics.py` & `analytics_persistence_service.py`: `/analytics/configs` (`GET`/`POST`/`DELETE`), `/analytics/reports/generate`, `/analytics/reports`, `/analytics/reports/{report_id}/download`.
  - `ml.py`, `ml_service.py`, `ml_training_service.py`: `/ml/models`, `/ml/models/train` (with duplicate version `409 Conflict` guard and leakage-safe splits), `/ml/models/{id}/activate`, `/ml/predictions/history`, and provenance metadata in inference responses.
- **Frontend UI (`dashboard/`):**
  - Connected interfaces in `AdminViews.tsx`, `DataManagementViews.tsx`, `ReportsViews.tsx`, `MachineLearningViews.tsx` (including dynamic heuristic vs. trained runtime banner), `Sidebar.tsx`, `App.tsx`, and `api.ts`.

---

## 4. Verification Results

| Check | Scope | Result |
|---|---|---|
| Schema & Grants Deployment | `007_create_persistence_architecture.sql` + `04_grant_persistence_tables.sql` on `retail_sales_db` | `9` tables created, `11` permission statements executed, `4` baseline ML registry seeds verified, Bronze=`541,909`, Silver=`541,877` |
| Backend Automated Tests | `& ".venv\Scripts\pytest.exe" backend/tests/` (including `test_milestone11_persistence.py`) | **`120 passed`** (`9.50s`) |
| Live API + DB + Restart Recovery | Fresh `httpx.ASGITransport` + engine disposal against `retail_sales_db` | Passed (`LIVE_MILESTONE11_VERIFICATION_SUCCESS`): verified report `RPT_20261208100610_721BF3A0`, trained forecast model `MDL_SALE_F6A7CD9435` (`holdout_mae=15202.34`, `holdout_rmse=19576.55`), duplicate `409` guard, path-traversal `404`, and cross-tenant isolation |
| Frontend TypeScript & Build | `tsc --noEmit` + `vite.js build` | Passed cleanly (`0` TypeScript errors, `2,431` modules built) |
