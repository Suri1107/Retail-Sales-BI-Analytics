# Project Status — Retail Sales BI Analytics Platform

**Last Verified Date:** 2026-12-09  
**Active Branch:** `main` (`https://github.com/Suri1107/Retail-Sales-BI-Analytics.git`)  
**Current Milestone:** Milestone 12 Complete (Domains 1, 2, 4 Benchmarked & Registered; Domain 3 Temporal View Pending User Schema Approval; Candidate Activation Awaiting Approval)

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
| **M11** | Complete Data Persistence Architecture | Complete | Migration `007` (9 tables) + Grant `04`, external `storage/` archival, UI integration, `a2844b8` pushed |
| **M12** | Actual ML Training, Evaluation & Agentic AI Contracts | Complete (Awaiting Model Activation Approval) | Pinned `scikit-learn`/`scipy`/`statsmodels`/`joblib`; benchmarked `SALES_FORECAST` (`MDL_SALE_53334D3DFE`), `CUSTOMER_SEGMENTATION` (`MDL_CUST_5906AFE772`), `PRODUCT_RECOMMENDATION` (`MDL_PROD_B372BF8302`); added temporal leakage guard (`412`) on `PURCHASE_PROPENSITY` & Agentic AI advisory schemas |

## 2. Verified Integrity & Test Snapshot
- **Backend Test Suite (`pytest backend/tests/`):** `124 passed` (`39.65s` standalone; re-verified in `git_backup.ps1`)
- **Frontend TypeScript (`tsc --noEmit`):** Exit code `0` (zero errors)
- **Frontend Production Build (`vite build`):** `2,431` modules transformed cleanly (`38.47s`)
- **MySQL Live Baseline Immutability (`retail_sales_db`):**
  - Bronze (`retail_transactions`): `541,909` rows preserved
  - Valid Silver (`silver_retail_transactions`): `541,877` rows preserved
  - Quarantined Exceptions: `32`
  - Active Pointer: `TENANT_DEFAULT` / `ONLINE_RETAIL` / `UPL_LEGACY_BRONZE_001` / Token `#1`

## 3. Pending Approvals & Known Limitations
1. **ML Candidate Activation Approval:** Milestone 12 candidates (`MDL_CUST_5906AFE772` `KMeans K=5`, `MDL_PROD_B372BF8302` `ContentVelocityHybrid`, and `MDL_SALE_53334D3DFE` `RandomForest` vs keeping `MDL_FC_HEURISTIC_V1`) are registered with `is_active = FALSE` pending explicit approval.
2. **Temporal Snapshot & Basket Views (Migration 008 Proposal):** Existing Gold views lack pre-cutoff customer daily timelines (`PURCHASE_PROPENSITY` future 30d window) and indexed basket interactions (`PRODUCT_RECOMMENDATION` held-out Precision@K/Recall@K/NDCG@K). Approval is requested before adding read-only `SQL SECURITY DEFINER` views `v_gold_ml_customer_daily_activity` and `v_gold_ml_invoice_baskets`.
3. **Unoptimized Baseline `v_gold_product_affinity`:** Self-join over `541,877` Silver rows exceeds 30 minutes on baseline Migration 006; guarded by timeouts and excluded from ML training.
