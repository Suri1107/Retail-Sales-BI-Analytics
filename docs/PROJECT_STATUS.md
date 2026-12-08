# Project Status — Retail Sales BI Analytics Platform

**Last Verified Date:** 2026-12-08  
**Active Branch:** `main` (`https://github.com/Suri1107/Retail-Sales-BI-Analytics.git`)  
**Current Milestone:** Milestone 11 Complete & Live-Verified (`retail_sales_db`)

---

## 1. Completed Milestones

| Milestone | Name | Status | Verification Summary |
|---|---|---|---|
| **M1** | Database Foundation & Exploratory Cleaning | Complete | Exploratory Python pipeline (`src/`), Bronze schema & initial import |
| **M2** | Multi-Tenant Schema & Concurrency Registries | Complete | Migrations `001–003` (`app_tenants`, `app_users`, L1–L3 registries, Raw/Staging/Work/Silver) |
| **M3** | Security Functions & Medallion Stored Procedures | Complete | Migrations `004–005`, 13 stored routines (`SECURITY DEFINER`), SHA-256 parity tests |
| **M4** | Gold Analytical Views & Least-Privilege RBAC | Complete | Migration `006` (10 `v_gold_*` views), provisioning scripts (`01–03`) |
| **M5** | FastAPI Backend Core & Analytics APIs | Complete | JWT auth, tenant pool hygiene, 8 core Gold analytics endpoints |
| **M6** | React + TypeScript Executive Dashboard | Complete | 7 analytical tabs, Sales/Products/Customers/Reports/Admin views |
| **M7** | Governed Initial Bronze Ingestion | Complete | `UPL_LEGACY_BRONZE_001`: `541,909` staged, `541,877` Silver, `32` quarantined |
| **M8** | Gold View Optimization Study & Baseline Restoration | Complete | Controlled baseline rollback to Migration 006 verified; optimization plan documented |
| **M9** | Backend Dataset Lifecycle & ML Readiness | Complete | Dataset upload/process/activate + 4 preliminary heuristic ML endpoints + `/affinity`, `/exceptions` |
| **M10** | Frontend & Backend Full Integration | Complete | `DataManagementViews`, `MachineLearningViews`, Phase 3 `ProductsTab`/`DataQualityTab` |
| **M11** | Complete Data Persistence Architecture | Complete | Migration `007` (9 tables) + Grant `04`, external `storage/` archival, reproducible ML training/registry, UI integration, `120` pytest pass, live MySQL recovery verified |

## 2. Verified Integrity & Test Snapshot
- **Backend Test Suite (`pytest backend/tests/`):** `120 passed` (`9.50s`)
- **Frontend TypeScript (`tsc --noEmit`):** Exit code `0` (zero errors)
- **Frontend Production Build (`vite build`):** `2,431` modules transformed cleanly
- **Live Persistence & Restart Recovery Verification:**
  - Verified against live `retail_sales_db` (`25` accessible objects: `15` tables including all `9` Milestone 11 tables + `10` baseline `v_gold_*` views; least-privilege `fastapi_app` grants confirmed).
  - Verified user preferences, tenant settings, login history, activity audit logs, saved analytics configs, persisted CSV report snapshots (`RPT_20261208100610_721BF3A0`, SHA-256 verified), dataset history & path-traversal rejection (`404`), reproducible ML model training (`MDL_SALE_F6A7CD9435` Ridge Lag Regression, `238` train / `60` holdout test observations, MAE `15202.34`, RMSE `19576.55`), duplicate version tag `409` guard, prediction history tracking (`is_heuristic: true` for baselines vs `is_heuristic: false` for trained artifacts), and cross-tenant isolation.
- **MySQL Live Baseline Immutability (`retail_sales_db`):**
  - Bronze (`retail_transactions`): `541,909` rows preserved
  - Valid Silver (`silver_retail_transactions`): `541,877` rows preserved
  - Quarantined Exceptions: `32`
  - Active Pointer: `TENANT_DEFAULT` / `ONLINE_RETAIL` / `UPL_LEGACY_BRONZE_001` / Token `#1`

## 3. Known Limitations
1. **Unoptimized Baseline `v_gold_product_affinity`:** Self-join over `541,877` Silver rows exceeds 30 minutes on baseline Migration 006; guarded by `MAX_EXECUTION_TIME(15000)` -> HTTP `504` on `/api/v1/analytics/affinity` and `2000ms` + velocity fallback on `/api/v1/ml/recommendations`.
2. **Heuristic Baseline Domains vs. Trained Models:** Heuristic baselines (`MDL_*_HEURISTIC_V1`, `is_heuristic=true`) remain explicitly labeled in API responses, `ml_prediction_history`, and `MachineLearningViews.tsx` until trained artifacts are activated via the Model Registry for each domain.
