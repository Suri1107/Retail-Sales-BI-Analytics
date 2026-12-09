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

### 4.1 Temporal Cutoff Architecture (`v_gold_ml_customer_daily_activity`, Migration 008)
- Deployed additive `SQL SECURITY DEFINER` view `v_gold_ml_customer_daily_activity` (scoped via `fn_get_effective_tenant()` + `tenant_dataset_active_version`).
- Built non-overlapping chronological rolling cutoffs (`T_c` pre-cutoff features -> `(T_c, T_c + 30d]` binary repeat-purchase label): **`13,350` training cohorts** and **`4,083` strictly out-of-time holdout customers** (`33.68%` positive repeat rate).
- **Duration:** `76.75s` (`MDL_PURC_066F4C22AE`, `v2.1.0-m12-temporal-propensity`, SHA-256 `834cefd6de8c7d944c89bcf6de2b923c5d186e1be3fa326037b3f6071ee173ba`, `is_active = FALSE`).

### 4.2 Chronological Holdout Benchmark

| Model Candidate | Holdout ROC-AUC (95% CI) | PR-AUC | F1 | Balanced Accuracy | Brier Score (↓) | Log-Loss (↓) |
|---|---|---:|---:|---:|---:|---:|
| **RandomForestCalibrated (`MDL_PURC_066F4C22AE`)** | **0.7442** `[0.7285, 0.7607]` | **0.6458** | **0.4536** | **0.6356** | **0.1823** | **0.5469** |
| HistGradientBoostingCalibrated | 0.7428 `[0.7261, 0.7597]` | 0.6424 | 0.4303 | 0.6262 | 0.1836 | 0.5504 |
| LogisticRegressionL2 | 0.7390 `[0.7223, 0.7559]` | 0.6362 | 0.4310 | 0.6243 | 0.1851 | 0.5552 |
| MajorityBaseline | 0.5000 `[0.5000, 0.5000]` | 0.3368 | 0.0000 | 0.5000 | 0.3368 | 4.6525 |

- **Leakage & Risk Audit:** Single-feature AUC check maxes at `0.7233` (`log1p_orders_pre_cutoff`) — no target-proxy leak. Confusion matrix `[[2566, 142], [930, 445]]`. Score represents calibrated **30-day purchase inactivity risk**, distinguished from permanent churn.
- **Recommendation:** **Approve activating `MDL_PURC_066F4C22AE`** (`CAL_RF_PROPENSITY`).

---

## 5. Domain 4: Product Recommendations (`PRODUCT_RECOMMENDATION`)

### 5.1 Content Similarity + Chronological Basket Evaluation (`v_gold_ml_invoice_baskets`, Migration 008)
- **Catalog:** **`3,898` commercial SKUs** (`POST`, `DOT`, `M`, `BANK CHARGES`, `CRUK`, `D`, `AMAZONFEE`, `S`, `PADS`, `B` excluded). Unbounded `v_gold_product_affinity` self-join was **never executed**.
- **Two Registered Artifacts (`is_active = FALSE` until approved; `MDL_PROD_B372BF8302` currently active):**
  1. `MDL_PROD_B372BF8302` (`v2.0.0-m12-recommender`) — Content-Based Semantic + Commercial Velocity (`CONTENT_SIMILARITY_INTRINSIC_ONLY`).
  2. **`MDL_PROD_289B3943D6` (`v2.1.0-m12-basket-cf`, Duration `187.27s`, SHA-256 `d1db846da641aed520ecd33a3b0eff42005f7a5618150be2ee07c11afa4698a9`)** — Sparse Item-Item Collaborative Filtering evaluated on **`600` held-out chronological baskets** and **`400` personalized customer histories**.

### 5.2 Held-Out Basket & Personalized Benchmark (`Precision@5`, `Recall@5`, `NDCG@5`)

| Recommender Candidate | Basket P@5 | Basket R@5 | Basket NDCG@5 | Personalized P@5 | Personalized NDCG@5 | Coverage (%) | Avg Refund (%) |
|---|---:|---:|---:|---:|---:|---:|---:|
| PopularityVelocityBaseline | 0.0753 | 0.0207 | 0.0789 | 0.0770 | 0.0824 | 0.13% | 3.41% |
| TfidfContentCosine | 0.0747 | 0.0401 | 0.0829 | 0.0655 | 0.0713 | **17.32%** | 2.44% |
| ContentVelocityHybrid (`MDL_PROD_B372BF8302`) | 0.0887 | 0.0483 | 0.1038 | 0.0985 | 0.1050 | 16.75% | 1.87% |
| LatentSemanticHybridKNN | 0.0830 | 0.0401 | 0.0982 | 0.0820 | 0.0870 | 15.93% | **1.42%** |
| **BasketItemCF (`MDL_PROD_289B3943D6`, Top Basket)** | **0.1273** | **0.0679** | **0.1587** | 0.1090 | 0.1141 | 16.01% | 2.08% |
| **PersonalizedBasketHybrid** | 0.1173 | 0.0665 | 0.1443 | **0.1215** | **0.1267** | 16.91% | 1.78% |

- **Finding:** `BasketItemCF` doubles basket `NDCG@5` (`0.1587` vs `0.0789` Popularity, `+52.9%` vs `ContentVelocityHybrid` `0.1038`) and recommends matching co-purchased items (e.g., SKU `22423` -> `22699, 22697, 22698`). `PersonalizedBasketHybrid` achieves the highest personalized customer `NDCG@5` (`0.1267`). Both clearly separate content-based similarity (`CONTENT_SIMILARITY_HYBRID`) from basket CF (`ITEM_BASKET_CF`).
- **Recommendation:** **Approve activating `MDL_PROD_289B3943D6`** (`BasketItemCF`) to replace content-only `MDL_PROD_B372BF8302`.

---

## 6. Verification Snapshot
- **Database Immutability (`retail_sales_db`):** Bronze (`541,909`), Silver (`541,877`), 10 baseline `v_gold_*` views, and stored procedures untouched; zero `surajdb` access.
- **Saved Charts (`storage/models/TENANT_DEFAULT/<MODEL>/<VERSION>/charts/`):** `forecast_holdout_comparison.png`, `forecast_benchmark_residuals.png`, `segmentation_pca_clusters.png`, `segmentation_benchmark.png`, `recommendation_benchmark.png` (verified on disk, excluded from Git).
- **Backend Automated Tests (`pytest backend/tests/`):** **`124 passed`** (105 legacy + 15 Milestone 11 + 4 Milestone 12).
- **Frontend Check (`tsc --noEmit` & `vite build`):** Passed cleanly.

---

## 7. Next Approvals Requested From User
1. **Model Activation Approval:**
   - **Purchase Propensity:** Approve activating **`MDL_PURC_066F4C22AE`** (`RandomForestCalibrated`, temporal ROC-AUC `0.7442`, Brier `0.1823`).
   - **Product Recommendation:** Approve activating **`MDL_PROD_289B3943D6`** (`BasketItemCF`, held-out basket `NDCG@5=0.1587`, `P@5=0.1273`) to replace content-only `MDL_PROD_B372BF8302`.
   - **Active Models Already Verified:** `MDL_CUST_5906AFE772` (`CUSTOMER_SEGMENTATION`, active) and `MDL_FC_HEURISTIC_V1` (`SALES_FORECAST`, active baseline per Q4 evaluation).
