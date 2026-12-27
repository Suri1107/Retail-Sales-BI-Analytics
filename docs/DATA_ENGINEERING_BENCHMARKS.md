# Data Engineering & Platform Benchmarks

All metrics below are directly measured from this repository's verified milestones (no fabricated benchmarks).

## 1. Medallion Pipeline Reconciliation (`retail_sales_db`)
- **Source Ingestion (`UPL_LEGACY_BRONZE_001`):** `541,909` raw records staged into `stg_retail_transactions`
- **Valid Silver Output (`silver_retail_transactions`):** `541,877` records committed (`PARTITION BY KEY (tenant_id)`)
- **Quarantined Exceptions:** `32` malformed/outlier records isolated with deterministic `quarantine_reason`
- **Deduplication & Parity:** 11-field SHA-256 canonical fingerprinting (`serialize_field`) verified across Python and MySQL `SECURITY DEFINER` routines

## 2. Gold Query Optimization (Migration `010` / `010b` + M19/M20)
- **Before (Baseline Unindexed Gold Views):** `66,000–70,000 ms` cold query latency
- **After (`010b` Summary Tables + `utf8mb4_bin` Indexes):** `11.8–638.7 ms` cold API latency (`overview`: `39.69 ms` cold / `13.43 ms` warm, exact `19,865` orders / `£9,679,867.53` net sales)
- **M19 / M20 13-Tab SLA:** `<= 2.61s` cold / `<= 24.4 ms` warm across all 13 analytical, ML, and Agentic AI API endpoints (`Cancellations & Churn`: `1,103.7ms` cold / `4.3ms` warm; `Data Quality Audit`: `1,022.0ms` cold / `5.7ms` warm)
- **Live Chrome DevTools Browser Verification (M20):** All 13 target tabs rendered in `92.9–564.1 ms` (1st load) and `99.6–216.2 ms` (2nd load) with `0` console errors and `0` failed network requests

## 3. Frontend Bundle Optimization (Milestone 23)
- **`PlatformAdminDashboard` chunk:** `129.32 kB` -> `49.80 kB` (`11.17 kB` gzip) via lazy-loaded admin tabs
- **Main entry `index` chunk:** `198.46 kB` -> `168.46 kB` (`49.98 kB` gzip)
- **Recharts vendor chunk:** `582.78 kB` -> `446.09 kB` (`118.42 kB` gzip)
- **`GeographyTab` chunk:** `159.74 kB` -> `28.27 kB` (`7.90 kB` gzip) with cached `vendor-geo` split (`129.06 kB`)
- **API Transport:** FastAPI `GZipMiddleware(minimum_size=500)` + `Cache-Control: no-store, private` on `/api/v1/auth/*` and `/api/v1/admin/*`

## 4. Machine Learning Active Model Benchmarks (Milestone 12)
- **Customer Segmentation (`MDL_CUST_5906AFE772`, K-Means `K=5`):** Silhouette Score = `0.3892`
- **Customer Purchase Propensity (`MDL_PURC_066F4C22AE`, Temporal 30-day):** `ROC-AUC = 0.7442`
- **Product Recommendation (`MDL_PROD_289B3943D6`, Basket Collaborative Filtering):** `NDCG@5 = 0.1587`

## 5. Automated Test & CI Coverage
- **Live MySQL Integration Suite (`pytest backend/tests/`):** `158 passed`
- **Milestone 20–24 Unit, RBAC, Security & DE Suite (`.github/workflows/ci.yml`):** `30` unit tests across `test_telemetry_hooks.py`, `test_admin_user360_api.py`, `test_admin_access_grants.py`, `test_admin_ops_api.py`, `test_m22a_ops_wiring.py`, `test_m22b_digests_and_ml.py`, `test_m23_perf_and_isolation.py`, `test_m24a_data_engineering.py`, and `test_m24b_pipeline_dag.py`
