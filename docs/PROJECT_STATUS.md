# Project Status — Retail Sales BI Analytics Platform

**Last Verified Date:** 2026-12-03 / 2026-12-04  
**Active Branch:** `main` (`https://github.com/Suri1107/Retail-Sales-BI-Analytics.git`)  
**Current Milestone:** Milestone 10 Complete (Local); Permanent GitHub Integration Active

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
| **M10** | Frontend & Backend Full Integration | Complete | `DataManagementViews`, `MachineLearningViews`, Phase 3 `ProductsTab`/`DataQualityTab`, `105` pytest pass, `vite build` pass |

## 2. Verified Integrity & Test Snapshot
- **Backend Test Suite (`pytest backend/tests/`):** `105 passed`
- **Frontend TypeScript (`tsc --noEmit`):** Exit code `0` (zero errors)
- **Frontend Production Build (`vite build`):** `2,431` modules built cleanly
- **MySQL Live Integrity (`retail_sales_db`):**
  - Staged (`v_gold_data_quality_metrics` & manifest): `541,909`
  - Valid Silver (manifest `valid_work_record_count`): `541,877` (`529,744` Commercial Sales, `9,288` Credit Notes)
  - Quarantined Exceptions: `32`
  - Active Pointer: `TENANT_DEFAULT` / `ONLINE_RETAIL` / `UPL_LEGACY_BRONZE_001` / Token `#1`

## 3. Known Limitations & Pending Work
1. **Unoptimized Baseline `v_gold_product_affinity`:** Self-join over `541,877` Silver rows exceeds 30 minutes on baseline Migration 006; guarded by `MAX_EXECUTION_TIME(15000)` -> HTTP `504` on `/api/v1/analytics/affinity` and `2000ms` + velocity fallback on `/api/v1/ml/recommendations`.
2. **Preliminary Heuristic ML:** Current ML endpoints use deterministic rules/moving averages rather than trained serialized models.
3. **Persistence Gaps (Audited):** `app_users.last_login_at` is not updated on login; dashboard filters/tabs (`useState`), CSV exports (`ReportsViews.tsx`), ML predictions, and HTTP audit logs are transient rather than persisted in MySQL.
