# Milestone 12 — ML Training, Benchmarking & Evaluation Report

**Date:** 2026-12-09  
**Baseline Commit:** `a2844b8` (`main` == `origin/main`)  
**Target Database:** `retail_sales_db` (`TENANT_DEFAULT` / `UPL_LEGACY_BRONZE_001`)  
**Registry Activation Status:** Candidates registered (`is_active = FALSE`, `training_status = 'REGISTERED'`) — preserving all existing active models until explicit user approval.

---

## 1. Environment & Infrastructure Upgrades
- **Pinned Dependencies ([backend/requirements.txt](../../backend/requirements.txt)):** Installed `scikit-learn==1.9.1`, `scipy==1.18.1`, `statsmodels==0.15.0`, and `joblib==1.6.0` into `.venv`.
- **Modular Trainers (`backend/app/services/ml_trainers/`):**
  - [common.py](../../backend/app/services/ml_trainers/common.py) — SHA-256 verified artifact saving & tamper-checked `verify_and_load_pipeline()`, `WAPE`, `sMAPE`, `MASE`, and bootstrap CIs.
  - [forecasting.py](../../backend/app/services/ml_trainers/forecasting.py) — Calendar-continuity validation, ADF stationarity check, expanding `TimeSeriesSplit` CV, recursive multi-step holdout rollout, Q4 slice errors, and residual/comparison charts.
  - [segmentation.py](../../backend/app/services/ml_trainers/segmentation.py) — Refund-safe signed-log transforms, `RobustScaler` + `StandardScaler`, K-Means / GMM / Agglomerative benchmarking across $K \in \{4, 5, 6\}$, Bootstrap ARI stability, 2D PCA projections, and interpretable business profiles.
  - [propensity.py](../../backend/app/services/ml_trainers/propensity.py) — Strict temporal cutoff pipeline (`T_c` -> `(T_c, T_c + 30d]`); intentionally refuses static `total_orders >= 2` proxy (`HTTP 412 TEMPORAL_SNAPSHOT_VIEW_REQUIRED`) until tenant-scoped temporal snapshots are approved.
  - [recommendation.py](../../backend/app/services/ml_trainers/recommendation.py) — Content-based TF-IDF + Latent Semantic + Commercial Velocity similarity without touching the slow `v_gold_product_affinity` self-join; explicitly distinguishes content similarity from held-out basket interaction evaluation.
- **Agentic AI Advisory Schema ([backend/app/schemas/ml.py](../../backend/app/schemas/ml.py) & [ml_service.py](../../backend/app/services/ml_service.py)):**
  All inference responses now include `model_name`, `model_version_id`, `prediction_timestamp`, `dataset_upload_id`, `dataset_fencing_token`, `confidence_score`, `confidence_note`, `model_limitations`, `explainable_insights`, `suggested_actions` (`advisory_only: true`), and `evaluation_summary`.

---

## 2. Domain 1: Sales Forecasting (`SALES_FORECAST`)

### 2.1 Calendar Continuity & Data Audit (`v_gold_executive_daily_sales`)
- **Span:** `2010-12-01` to `2011-12-09` (**`374` calendar days**)
- **Active Trading Days:** `305` (Train: `244` days | Chronological Multi-Step Recursive Holdout: `61` days)
- **Closed Non-Trading Days:** `69` (`Saturday: 53`, `Monday: 6`, `Friday: 4`, `Sunday: 3`, `Tuesday: 1`, `Wednesday: 1`, `Thursday: 1` — genuine store closures / holidays, verified before computing 7-day calendar lags).
- **Stationarity (ADF p-value):** `0.74008` (non-stationary with Q4 seasonal surge).
- **Duration:** `80.91s` (`MDL_SALE_53334D3DFE`, `v2.0.0-m12-forecast`, SHA-256 `28ce2a43e8f876fd9233c47d98c8d50a7d47ab394c1688b500d99f96ef2c10fc`).

### 2.2 Benchmark Comparison (61-Step True Recursive Holdout, Zero Future Leakage)

| Model Candidate | Type | MAE (£) | RMSE (£) | WAPE (%) | MASE (vs Seasonal Naive) | sMAPE (%) | Holdout R² |
|---|---|---|---|---|---|---|---|
| **HeuristicBaseline** | Baseline (`MDL_FC_HEURISTIC_V1` rule) | **11,092.82** | **14,990.50** | **22.67%** | **0.662** | **24.56%** | **+0.3189** |
| NaivePersistence | Baseline | 14,790.00 | 18,968.65 | 30.23% | 0.883 | 32.39% | -0.0906 |
| HoltWintersDamped | Statistical (`statsmodels`) | 15,300.80 | 20,214.72 | 31.27% | 0.913 | 34.21% | -0.2385 |
| RandomForest | ML Registered (`MDL_SALE_53334D3DFE`) | 15,349.23 | 19,884.24 | 31.37% | 0.916 | 33.70% | -0.1984 |
| SeasonalNaive7d | Baseline | 16,754.76 | 21,304.35 | 34.24% | 1.000 | 37.92% | -0.3757 |
| RidgeCalendarLag | ML Candidate | 16,927.60 | 21,460.78 | 34.60% | 1.010 | 38.02% | -0.3959 |
| HistGradientBoosting | ML Candidate | 16,961.10 | 21,207.11 | 34.66% | 1.012 | 38.43% | -0.3631 |

### 2.3 Findings & Recommendation (Sales Forecast)
- **Slice Diagnostics:** Holdout errors concentrate in Q4 peak surge months (`q4_holdout_wape_pct: 31.62%`) versus non-Q4 days (`14.71%`), with `59.02%` 95% PI coverage under the single-year shift. Because only `1` year of history exists (`2010-12`..`2011-12`), chronological splits ending before Oct 2011 cannot learn multi-year Nov–Dec seasonality without drift over 61 recursive steps.
- **Recommendation (Do NOT over-complexify):** Keep simple trend/moving-average **`MDL_FC_HEURISTIC_V1`** (or revert active pointer from the M11 prototype `MDL_SALE_F6A7CD9435` back to `MDL_FC_HEURISTIC_V1` until >= 24 months of sales history is ingested), as the simpler damped heuristic demonstrably outperformed all recursive ML lag candidates on Q4 holdout WAPE (`22.67%` vs `31.37%`).

---

## 3. Domain 2: Customer Segmentation (`CUSTOMER_SEGMENTATION`)

### 3.1 Methodology & Registered Candidate
- **Dataset:** `v_gold_customer_rfm_segmentation` (`4,372` unique customers; **`44` negative-net-spend accounts** handled safely via signed-log `sign(x) * log1p(|x|)` + explicit `is_negative_net_spend` flag).
- **Duration:** `89.78s` (`MDL_CUST_5906AFE772`, `v2.0.0-m12-segmentation`, SHA-256 `e118bc3cd3654a1f2c4b152cf9cb37ff424c162c3f6f1c8c2740d8fd1b5d61d1`).
- **Evaluation Nature:** Unsupervised Geometric Separation & Reproducibility (`UNSUPERVISED_CLUSTER_SEPARATION` — not classification accuracy).
- **PCA 2D Variance Explained:** `70.15%` (`47.06%` PC1 + `23.09%` PC2).

### 3.2 Algorithm Benchmark (`RobustScaler + StandardScaler`)

| Algorithm | Clusters (K) | Silhouette (↑) | Davies-Bouldin (↓) | Calinski-Harabasz | Bootstrap ARI Stability (↑) | Min Cluster Share (%) | Composite Score |
|---|---|---|---|---|---|---|---|
| **KMeans (Winner)** | **5** | **0.3892** | **0.7801** | **2,980.50** | **0.9816** | 1.01% | **0.5203** |
| KMeans | 6 | 0.3687 | 0.8196 | 3,140.84 | 0.9699 | 1.01% | 0.4926 |
| KMeans | 4 | 0.3737 | 0.8672 | 2,602.64 | 0.8248 | 1.01% | 0.4430 |
| Agglomerative (Ward) | 4 | 0.4080 | 0.8246 | 2,420.15 | 0.6216 | 1.01% | 0.4096 |
| Agglomerative (Ward) | 5 | 0.3604 | 0.7870 | 2,521.93 | 0.6042 | 1.01% | 0.3589 |
| GaussianMixture | 5 | 0.1375 | 1.6336 | 1,270.00 | 0.9710 | 1.01% | 0.1966 |

### 3.3 Discovered Segment Profiles (`KMeans K=5`)
- **Champions (`1,578`, `36.09%`):** Median recency `20d`, tenure `286d`, `6` orders, net spend `£2,002.36`, return rate `2.01%`.
- **Loyal Customers (`1,746`, `39.94%`):** Median recency `50d`, tenure `19d`, `2` orders, net spend `£452.32`, return rate `0.96%`.
- **Potential Loyalists (`942`, `21.55%`):** Single-order dormant cohort (`1` order, median recency `254d`, net spend `£288.92`).
- **At Risk (`62`, `1.42%`):** High-return alert cohort (mean return rate **`64.93%`**, median spend `£231.45`).
- **Hibernating / Refund-Only (`44`, `1.01%`):** Isolates all `44` **net-negative-spend** credit-note accounts (`-£60.78` median spend).
- **Recommendation:** **Approve activating `MDL_CUST_5906AFE772`** (replaces manual rules with high-stability `ARI=0.9816` clustering and explicit return/refund isolation).

---

## 4. Domain 3: Repeat Purchase & 30-Day Inactivity Risk (`PURCHASE_PROPENSITY`)

### 4.1 Guardrail Verification
- Existing `v_gold_customer_rfm_segmentation` contains only lifetime aggregates (`first_purchase_date`, `last_purchase_date`, `total_orders`, `net_monetary_value`) without pre-cutoff transaction history or post-cutoff 30-day outcomes.
- Strictly following Milestone 12 rules:
  - We did **NOT** substitute `total_orders >= 2` as a proxy for future purchases.
  - [propensity.py](../../backend/app/services/ml_trainers/propensity.py) checks for tenant-scoped temporal daily activity view `v_gold_ml_customer_daily_activity` and raises **`HTTP 412 TEMPORAL_SNAPSHOT_VIEW_REQUIRED`** (verified by automated unit test) rather than bypassing DB permissions (`fastapi_app` cannot `SELECT` `silver_retail_transactions`).
  - `MDL_PROP_HEURISTIC_V1` (`is_heuristic = TRUE`) remains active until temporal view extraction is approved.

---

## 5. Domain 4: Product Recommendations (`PRODUCT_RECOMMENDATION`)

### 5.1 Methodology & Registered Candidate
- **Dataset:** `v_gold_product_performance` (**`3,898` commercial SKUs** indexed after filtering non-commercial codes `POST`, `DOT`, `M`, `BANK CHARGES`, `CRUK`, `D`, `AMAZONFEE`, `S`, `PADS`, `B` and negative-net rows). Unbounded `v_gold_product_affinity` self-join was **never executed**.
- **Duration:** `94.23s` (`MDL_PROD_B372BF8302`, `v2.0.0-m12-recommender`, SHA-256 `d41fb9e089d1802d23a681e2dbf2c116d495fe890894ccc877b4313d49d5cb1c`).
- **Evaluation Mode:** **`CONTENT_SIMILARITY_INTRINSIC_ONLY`** (`basket_level_eval_available: false` — no arbitrary Precision@K/Recall@K fabricated).

### 5.2 Similarity & Safety Comparison

| Recommender Candidate | Mean Top-5 Semantic Cosine Sim | Catalog Coverage (%) | Avg Recommended Refund Rate (%) | Notes |
|---|---|---|---|---|
| PopularityVelocityBaseline | 0.0077 | 0.13% | 3.41% | Recommends same global top-5 SKUs to everyone |
| TfidfContentCosine | **0.5781** | **17.32%** | 2.44% | Pure description similarity (ignores velocity/returns) |
| **ContentVelocityHybrid (Selected)** | **0.5664** | **16.75%** | **1.87%** | Balances semantic similarity (`72%`), commercial demand (`28%`), and return penalty |
| LatentSemanticHybridKNN | 0.3098 | 15.93% | 1.42% | Lower text specificity due to SVD compression |

- **Recommendation:** **Approve activating `MDL_PROD_B372BF8302`** as an explicitly labeled **Content-Based Semantic + Commercial Velocity Similarity** recommender (avoids the 2s affinity timeout fallback and cuts recommended SKU refund rates nearly in half vs. popularity).

---

## 6. Verification Snapshot
- **Database Immutability (`retail_sales_db`):** Bronze (`541,909`), Silver (`541,877`), 10 baseline `v_gold_*` views, and stored procedures untouched; zero `surajdb` access.
- **Saved Charts (`storage/models/TENANT_DEFAULT/<MODEL>/<VERSION>/charts/`):** `forecast_holdout_comparison.png`, `forecast_benchmark_residuals.png`, `segmentation_pca_clusters.png`, `segmentation_benchmark.png`, `recommendation_benchmark.png` (verified on disk, excluded from Git).
- **Backend Automated Tests (`pytest backend/tests/`):** **`124 passed`** (105 legacy + 15 Milestone 11 + 4 Milestone 12).
- **Frontend Check (`tsc --noEmit` & `vite build`):** Passed cleanly.

---

## 7. Next Approvals Requested From User
1. **Model Activation Approval:**
   - **Customer Segmentation:** Approve activating `MDL_CUST_5906AFE772` (`KMeans K=5`, `ARI=0.9816`).
   - **Product Recommendation:** Approve activating `MDL_PROD_B372BF8302` (`ContentVelocityHybrid`, explicitly labeled Content-Based Similarity).
   - **Sales Forecast:** Confirm keeping/restoring simple heuristic baseline `MDL_FC_HEURISTIC_V1` (replaces prototype `MDL_SALE_F6A7CD9435`) rather than promoting `MDL_SALE_53334D3DFE` (`RandomForest`), since the simpler model achieved significantly lower Q4 holdout WAPE (`22.67%` vs `31.37%`).
2. **Optional Schema Approval (for Temporal Propensity & Basket-Level Recommender Evaluation):**
   Approve creating two strictly read-only, tenant-isolated `SQL SECURITY DEFINER` views (`DEFINER='gold_view_definer'@'localhost'`, scoped via `fn_get_effective_tenant()` + `tenant_dataset_active_version`) in `retail_sales_db`:
   - `v_gold_ml_customer_daily_activity` (aggregated daily `(tenant_id, customer_id, sales_date, commercial_orders, gross_spend, refund_amount, net_spend)` — zero PII, unlocks true non-overlapping 30-day temporal cutoffs for Domain 3 `PURCHASE_PROPENSITY`).
   - `v_gold_ml_invoice_baskets` (`(tenant_id, invoice_no, sales_date, stock_code)` — zero self-join, unlocks chronological Precision@5, Recall@5, NDCG@5 & Item-Item Basket CF for Domain 4).
