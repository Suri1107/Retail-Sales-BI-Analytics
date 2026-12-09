# Milestone 12 — Actual Machine Learning Training & Evaluation Plan

**Date Prepared:** 2026-12-09  
**Baseline Commit:** `a2844b8` (`main` == `origin/main`)  
**Target Database:** `retail_sales_db` (`TENANT_DEFAULT` / `UPL_LEGACY_BRONZE_001`)  
**Status:** **PENDING USER APPROVAL (Do NOT launch full training until approved)**

---

## 1. Existing ML Infrastructure & Checkpoint Summary

### 1.1 Existing Components Preserved
Milestone 11 established the complete persistence foundation without requiring any additional database migrations:
- **Database Schema (`retail_sales_db`):**
  - `ml_model_registry` (tracks versioned heuristic & trained models, SHA-256 artifact checksums, hyperparameters, evaluation metrics, active flag, dataset lineage)
  - `ml_prediction_history` (logs every prediction call, `model_version_id`, latency, inputs, output summary, and dataset pointer)
  - **Immutable Baselines Preserved:** Bronze `retail_transactions` (`541,909` rows), Silver `silver_retail_transactions` (`541,877` valid rows, `32` quarantined), 10 baseline `v_gold_*` views, and all `SECURITY DEFINER` stored procedures remain completely unmodified. Access to `surajdb` remains strictly prohibited.
- **Services & Endpoints:**
  - Training orchestrator: [backend/app/services/ml_training_service.py](../../backend/app/services/ml_training_service.py)
  - Inference & registry service: [backend/app/services/ml_service.py](../../backend/app/services/ml_service.py)
  - API router: [backend/app/api/v1/endpoints/ml.py](../../backend/app/api/v1/endpoints/ml.py) (`/models`, `/models/train`, `/models/{id}/activate`, `/predictions/history`, `/segmentation`, `/forecast`, `/purchase-prediction`, `/recommendations`)
  - Frontend integration: [dashboard/src/components/views/MachineLearningViews.tsx](../../dashboard/src/components/views/MachineLearningViews.tsx)
  - Artifact storage (excluded from GitHub): `storage/models/<tenant_id>/<model_name>/<version_tag>/` (`model_artifact.json`, serialized weights/pipelines, `experiment_manifest.json`).

### 1.2 Currently Registered Models (`ml_model_registry`)
| Model Domain | Registered Active Entry | Type | Current State |
|---|---|---|---|
| `CUSTOMER_SEGMENTATION` | `MDL_SEG_HEURISTIC_V1` (`v1.0.0-heuristic`) | Rule-Based RFM Thresholds | Heuristic Baseline (`is_heuristic = 1`) |
| `SALES_FORECAST` | `MDL_SALE_F6A7CD9435` (`v1.0.0-ridge-d8fbcc`) | Preliminary NumPy Ridge Lag (`holdout_mae=15202.34`) | Live-test prototype (`is_heuristic = 0`) + Baseline `MDL_FC_HEURISTIC_V1` inactive |
| `PURCHASE_PROPENSITY` | `MDL_PROP_HEURISTIC_V1` (`v1.0.0-heuristic`) | Additive RFM Propensity Heuristic | Heuristic Baseline (`is_heuristic = 1`) |
| `PRODUCT_RECOMMENDATION` | `MDL_REC_HEURISTIC_V1` (`v1.0.0-heuristic`) | Co-Purchase (`MAX_EXECUTION_TIME`) + Velocity Fallback | Heuristic Baseline (`is_heuristic = 1`) |

### 1.3 Verified Dataset Profile (`retail_sales_db`, `TENANT_DEFAULT`)
Observed via bounded `fastapi_app` read-only queries against governed Gold views (avoiding the unoptimized `v_gold_product_affinity` self-join):
- **`v_gold_executive_daily_sales`:** `305` trading days (`2010-12-01` to `2011-12-09`), mean daily net commercial revenue **`£31,737.27`**, population std **`£17,292.36`**.
- **`v_gold_customer_rfm_segmentation`:** `4,372` unique non-guest customers (`2010-12-01 08:26` to `2011-12-09 12:50`), **`2,839` repeat customers (`64.94%`)**, `1,533` single-order customers (`35.06%`).
- **`v_gold_product_performance`:** `5,745` distinct commercial SKU summaries (max SKU net revenue **`£206,245.48`**).

### 1.4 Current Environment Packages & Proposed Library Upgrade
- **Currently Installed in `.venv`:** `numpy 2.5.4`, `pandas 3.1.0`, `matplotlib 3.11.2`, `seaborn 0.13.2`, `fastapi 0.162.6`, `SQLAlchemy 2.1.8`, `aiomysql 0.3.2`, `PyMySQL 1.2.4`.
- **Proposed Additions (requires approval before installing):**
  - `scikit-learn` (Pipelines, `StandardScaler`, `RobustScaler`, `TimeSeriesSplit`, `StratifiedKFold`, `Ridge`, `HistGradientBoostingRegressor`, `RandomForestRegressor`, `KMeans`, `GaussianMixture`, `LogisticRegression`, `HistGradientBoostingClassifier`, `RandomForestClassifier`, `CalibratedClassifierCV`, `TfidfVectorizer`, `NearestNeighbors`, evaluation metrics & confusion matrices)
  - `scipy` (ADF/Mann-Kendall/bootstrap statistical tests, sparse cosine similarity matrices)
  - `statsmodels` (Holt-Winters Exponential Smoothing & Augmented Dickey-Fuller stationarity diagnostics)
  - `joblib` (deterministic binary pipeline serialization under `storage/models/`, already excluded in `.gitignore` & `scripts/git_backup.ps1`)
  - Optional: track dependencies explicitly in a new `requirements.txt` (or `backend/requirements.txt`) pinned with verified installed versions.

---

## 2. Query & Execution Architecture Safeguards During Training
- **Tenant Isolation:** Every training extraction runs under `sp_set_app_tenant_context(:tenant_id)` via `fastapi_app@localhost`, reading strictly from permitted `v_gold_*` views (`v_gold_executive_daily_sales`, `v_gold_customer_rfm_segmentation`, `v_gold_product_performance`) with explicit query timeouts.
- **No Unbounded Affinity Self-Join:** Training **never** queries `v_gold_product_affinity` (which self-joins `541,877` Silver rows).
- **Single-Fetch In-Memory Benchmarking:** Each Gold view is queried **once** into an immutable training DataFrame per training job, then shared across all challenger/champion candidate models and CV folds in memory so total training latency stays predictable (~1.5–3 minutes per run instead of repeating multi-minute SQL scans).
- **Heuristic Integrity:** Existing `MDL_*_HEURISTIC_V1` records stay intact with `is_heuristic = TRUE`, and inference metadata always reports `is_heuristic` truthfully.

---

## 3. Model-by-Model Training & Evaluation Specification

### 3.1 Sales Forecasting (`SALES_FORECAST`)
- **Objective:** Multi-horizon daily net commercial revenue forecasting (`7`, `14`, `30`, `60`, `90` days) with empirically calibrated 95% prediction intervals and regime-change awareness.
- **Training Data:** `v_gold_executive_daily_sales` (`sales_date`, `net_commercial_revenue`, `total_invoices`, `total_units_sold`, `credit_note_refunds`, `average_order_value`), bounded query ordered chronologically (`305` observations from `2010-12-01` to `2011-12-09`).
- **Missing Value & Irregular Calendar Handling:** Explicit calendar reindexing check to flag non-trading Saturdays/holidays cleanly (`trading_day_gap` indicator) without inventing fake sales rows, plus stationarity (ADF test) & Q4 seasonal spike diagnostics.
- **Feature Engineering:**
  - Autoregressive lags computed **strictly from past days**: `lag_1`, `lag_2`, `lag_7`, `lag_14`, `lag_28`
  - Shifted (`shift(1)`) rolling statistics: `roll_mean_7`, `roll_std_7`, `roll_mean_28`, `ema_14`
  - Calendar & Fourier seasonality terms: day-of-week one-hot / cyclical `sin/cos(2*pi*dow/7)`, month-end indicator, Q4 holiday season indicator (Nov–Dec), normalized time trend index
  - Multi-step recursive feature generation during horizon rollout (`history` buffer extended using point predictions only).
- **Baseline Models:**
  1. Naive persistence (`y_hat(t) = y(t-1)` & seasonal naive `y(t-7)`)
  2. Existing Statistical Heuristic (`MDL_FC_HEURISTIC_V1`: rolling 60-day mean + weekday factor)
- **Candidate Algorithms (Champion/Challenger):**
  1. **Ridge Regression** (`alpha` tuned across `[0.1, 1.0, 10.0, 50.0]` via CV) — linear interpretable regularized lag baseline
  2. **Holt-Winters Exponential Smoothing (`statsmodels`)** — damped trend + additive/multiplicative weekly seasonality (`seasonal_periods=7`)
  3. **HistGradientBoostingRegressor (`scikit-learn`)** — non-linear interaction model capturing weekday × Q4 seasonal surges (with L2 leaf regularization)
  4. **RandomForestRegressor (`scikit-learn`)** — bagged ensemble with out-of-bag / variance-based prediction uncertainty
- **Validation Strategy:**
  - Expanding-window **5-fold `TimeSeriesSplit`** on the chronological series for hyperparameter selection (zero future shuffling).
  - Final held-out chronological **last 20% (~60 trading days)** evaluation set strictly untouched until final selection; residual quantiles & standard error computed only from training/validation residuals for 95% confidence bounds.
- **Evaluation Metrics:**
  - `MAE` (£), `RMSE` (£), `MAPE` (%), `sMAPE` (%), `MASE` (vs. seasonal naive), `R²`, and **95% PI Coverage Rate** (`%` of holdout actuals falling inside `[lower_bound, upper_bound]`), plus **Q4 vs Non-Q4 slice error analysis**.
- **Estimated Training Duration:** ~45–60s Gold view fetch + ~3–5s multi-model CV fit = **~50–65 seconds**.
- **Required Python Libraries:** `numpy`, `pandas`, `scikit-learn`, `statsmodels`, `scipy`, `joblib`.
- **Data Leakage Prevention:**
  - Strict chronological ordering (`TimeSeriesSplit` + trailing holdout); **never** random-shuffle time series rows.
  - All rolling means/stds/EMAs apply `.shift(1)` prior to target alignment.
  - `StandardScaler` fit strictly inside training folds (via `sklearn.pipeline.Pipeline`).
  - Contemporaneous `total_invoices` / `credit_note_refunds` at day $t$ are **not** used directly to predict revenue at day $t$ (only lagged versions `shift(1)` / `shift(7)` are permitted).
- **Future Agentic AI Compatibility:**
  - Returns forecast horizon array alongside calibrated `model_metrics_summary` (`holdout_mae`, `holdout_mape`, `pi_coverage_95`), `trend_direction`, `volatility_regime` (`LOW`/`ELEVATED`/`HIGH`), `top_drivers` (e.g., `"lag_7 seasonality (+)"`, `"Nov-Dec demand surge"`), and `agent_action_hints` (`INVENTORY_BUFFER_UP`, `DEMAND_DIP_PROMO`) for automated supply/finance co-pilot reasoning.

---

### 3.2 Customer Segmentation (`CUSTOMER_SEGMENTATION`)
- **Objective:** Unsupervised behavioral clustering assigning each customer to calibrated RFM+value tiers with cluster quality validation and actionable retention strategies.
- **Training Data:** `v_gold_customer_rfm_segmentation` (`4,372` customers: `customer_id`, `first_purchase_date`, `last_purchase_date`, `total_orders`, `is_repeat_customer`, `total_monetary_value`, `net_monetary_value`, `return_rate_pct`, `average_order_value`), excluding null `customer_id` guest aggregates.
- **Feature Engineering:**
  - `recency_days`: days since `last_purchase_date` relative to dataset reference cutoff (`MAX(last_purchase_date) + 1 day` derived from data)
  - `tenure_days`: `(last_purchase_date - first_purchase_date).days`
  - `log1p_orders`: `log1p(max(total_orders, 0))`
  - `log1p_net_spend`: `log1p(max(net_monetary_value, 0))` (plus explicit `is_net_negative_or_refund` flag before clipping log input so net-refunding accounts aren't erased)
  - `log1p_aov`: `log1p(max(average_order_value, 0))`
  - `return_rate_pct`: clipped `[0, 100]`
  - Scaling: `RobustScaler` + `StandardScaler` pipeline inside fitted artifact to dampen heavy wholesale Pareto outliers (notice single wholesale buyers reach very high spend).
- **Baseline Model:** Existing deterministic RFM rule heuristic (`MDL_SEG_HEURISTIC_V1`).
- **Candidate Algorithms (Champion/Challenger):**
  1. **K-Means (`KMeans`, $K \in \{4, 5, 6, 7\}$)** across multiple random initializations (`n_init=20`)
  2. **Gaussian Mixture Model (`GaussianMixture`, $K \in \{4, 5, 6, 7\}$)** — probabilistic soft cluster membership (entropy / confidence scores!)
  3. **Agglomerative / MiniBatch K-Means benchmark** for centroid stability comparison
- **Validation Strategy:**
  - Sweep $K \in \{4, 5, 6, 7\}$ on standardized feature space; compute **Silhouette Score**, **Davies-Bouldin Index**, **Calinski-Harabasz Score**, and **Bootstrap Adjusted Rand Index (ARI)** across 10 sub-samples (`80%` resample) to verify cluster reproducibility rather than fragile centroids.
  - Project clusters via **2D PCA** (saved as diagnostic metadata/chart artifact) for visual separation audit.
- **Evaluation Metrics:** `silhouette_score` (higher better), `davies_bouldin_index` (lower better), `calinski_harabasz_score`, `bootstrap_ari_mean` ($\ge 0.80$ target stability), per-cluster feature profiles (median recency, orders, net spend, return rate) and minimum cluster population check (avoid tiny outlier-only clusters `< 2%`).
- **Estimated Training Duration:** ~40–60s Gold view fetch + ~2–4s multi-$K$ sweep + bootstrap ARI = **~45–65 seconds**.
- **Required Python Libraries:** `numpy`, `pandas`, `scikit-learn`, `scipy`, `joblib`.
- **Data Leakage Prevention:**
  - Fit `RobustScaler`/`StandardScaler`, PCA, and clustering centroids cleanly with outlier sensitivity diagnostics saved inside the Pipeline; no supervised target labels (`is_repeat_customer`) leaked into clustering features when evaluating cluster semantics.
  - Cluster-to-business-label mapping (`Champions`, `Loyal Customers`, `Potential Loyalists`, `At Risk`, `Hibernating`, `Lost`) is ranked deterministically from standardized centroid composite RFM+spend scores.
- **Future Agentic AI Compatibility:**
  - Outputs cluster assignment + **soft assignment distance/probability confidence**, cluster percentile rank, centroid distance anomaly flag (`is_wholesale_outlier`), and structured CRM campaign playbooks (`VIP_EARLY_ACCESS`, `WINBACK_INCENTIVE`, `CROSS_SELL_NURTURE`, `LOW_TOUCH_DIGEST`).

---

### 3.3 Repeat Purchase & Churn Risk Prediction (`PURCHASE_PROPENSITY`)
- **Objective:** Predict well-calibrated probability of repeat purchasing (`purchase_propensity_score`) and churn risk (`churn_risk_score = 1 - p`) alongside per-customer explanation drivers.
- **Critical Leakage Audit & Problem Framing:**
  - **Existing flaw identified in prototype:** Defining the label directly as `total_orders >= 2` over lifetime RFM while using RFM metrics aggregates lifetime behavior directly overlapping with order count. Even if `total_orders` is dropped, `monetary_net_spend` strongly proxies `total_orders` (`r` correlation!).
  - **Milestone 12 Solution — Two-Level Safeguard:**
    1. **Within `v_gold_customer_rfm_segmentation`:** Because `fastapi_app` reads `v_gold_customer_rfm_segmentation` (`4,372` customers; `2,839` repeat vs `1,533` one-time = `64.94%` positive rate) without direct raw line access, construct strict **order-count-agnostic & scale-normalized features** (`recency_days`, `tenure_days` with missing/zero checks, `log1p_aov`, `return_rate_pct`, `tenure_gt_zero`? Wait — notice a 1-order customer ALWAYS has `first_purchase_date == last_purchase_date` (`tenure_days == 0`)!). **CRITICAL CATCH:** `tenure_days == 0` in aggregated lifetime RFM is a direct deterministic proxy for `total_orders == 1` (`100%` target leakage if included)!
    2. **Leakage-Free Feature Policy:** Explicitly **EXCLUDE** `total_orders`, `is_repeat_customer`, `tenure_days`, `first_purchase_date`, AND total cumulative spend `net_monetary_value` (or test both: *Feature Set A strict*: `recency_days`, `log1p_average_order_value`, `return_rate_pct`, `refund_ratio`; vs *Behavioral Early-Signal Model*). If `tenure_days` or cumulative spend trivially leaks the definition, document and exclude it immediately and verify via feature correlation & permutation importance audits! Wait — also verify an **out-of-time cohort split** by splitting customers by `first_purchase_date` (early acquisition cohorts train, recent acquisition cohorts test — testing generalization across time!).
- **Training Data:** `v_gold_customer_rfm_segmentation` (`4,372` customers).
- **Baseline Models:**
  1. Majority-class stratified dummy classifier (`64.94%` repeat prior)
  2. Existing heuristic (`MDL_PROP_HEURISTIC_V1`)
- **Candidate Algorithms (Champion/Challenger):**
  1. **L2 Regularized Logistic Regression (`LogisticRegression` with `StandardScaler` + Platt calibration)** — interpretable log-odds baseline
  2. **RandomForestClassifier (`scikit-learn`)** — non-linear feature interactions + out-of-bag estimates
  3. **HistGradientBoostingClassifier + `CalibratedClassifierCV` (Isotonic/Sigmoid)** — top tabular classifier with calibrated probabilities so `churn_risk_score` reflects true empirical probabilities!
- **Validation Strategy:**
  - **5-Fold Stratified Cross-Validation** on the `80%` development set for hyperparameter tuning (`C`, `max_depth`, `min_samples_leaf`).
  - Plus **Cohort Out-of-Time Holdout Check** (`20%` held-out test set stratified + cohort sensitivity slice analysis across AOV quartiles and return-rate buckets).
- **Evaluation Metrics:**
  - `ROC-AUC`, `PR-AUC` (Average Precision), `F1-Score`, `Balanced Accuracy`, `Log-Loss`, `Brier Score` (probability calibration), **95% Bootstrap Confidence Intervals** on `ROC-AUC` & `F1`, Confusion Matrix (`TP/FP/TN/FN`), and slice-based calibration check.
- **Estimated Training Duration:** ~40–60s Gold view fetch (or 0s if shared in batch run with Segmentation!) + ~4–8s Stratified CV + Calibration = **~50–70 seconds** standalone (~6s shared).
- **Required Python Libraries:** `numpy`, `pandas`, `scikit-learn`, `scipy`, `joblib`.
- **Data Leakage Prevention:**
  - Fit `SimpleImputer`, `StandardScaler`, and `CalibratedClassifierCV` **strictly inside training folds** (`Pipeline`).
  - Explicitly exclude `total_orders`, `is_repeat_customer`, `first_purchase_date == last_purchase_date` (`tenure_days`), and cumulative order count proxies. Run automated **Target-Correlation & Permutation-Leakage Check** during training (fail/flag if any single feature exhibits >`0.95` AUC alone due to trivial definition proxy).
- **Future Agentic AI Compatibility:**
  - Returns calibrated `purchase_propensity_score`, `churn_risk_score`, `risk_tier`, `confidence_band`, **top per-customer signed feature contributions** (exact standardized log-odds / permutation driver summary), and structured intervention playbooks (`RETENTION_VOUCHER`, `VIP_ACCOUNT_TOUCH`, `QUALITY_FOLLOWUP_HIGH_RETURNS`).

---

### 3.4 Product Recommendation (`PRODUCT_RECOMMENDATION`)
- **Objective:** Recommend relevant cross-sell & complementary SKUs given a query `stock_code` or catalog context, ranked by semantic + commercial performance without triggering the slow SQL affinity self-join.
- **Training Data:** `v_gold_product_performance` (`5,745` commercial SKU rows: `stock_code`, `description`, `total_quantity_sold`, `gross_revenue`, `total_quantity_refunded`, `refund_value`, `net_revenue`, `orders_count`, `average_selling_price`). **Never** touches the unindexed `v_gold_product_affinity` view during training.
- **Missing Value & Catalog Filtering:**
  - Null/empty `description` rows flagged & imputed cleanly (`"UNKNOWN ITEM"`) or retained with fallback popularity features without crashing vectorizer.
  - Non-commercial / administrative fee codes (`POST`, `DOT`, `M`, `BANK CHARGES`, `D`) identified cleanly so recommendation output prefers physical retail products unless explicitly queried.
  - Duplicate descriptions/case-variants normalized (`upper().strip()`).
- **Feature Engineering:**
  - **Semantic Text Features:** `TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=1500, stop_words='english')` over cleaned product `description` to capture gift themes, collections, colors, and categories (e.g., *REGENCY TEACUP* -> matching *REGENCY SAUCER/SUGAR BOWL*).
  - **Numeric Commercial Features (Scaled after split):** `log1p(net_revenue)`, `log1p(orders_count)`, `log1p(average_selling_price)`, `units_per_order`, and quality penalty `refund_ratio = total_quantity_refunded / max(total_quantity_sold, 1)`.
- **Baseline Models:**
  1. Pure Global Top-Seller Popularity Ranker (`catalog_velocity_ranker_v1` — ignores query SKU)
  2. Existing runtime fallback (`MDL_REC_HEURISTIC_V1`)
- **Candidate Algorithms (Champion/Challenger):**
  1. **TF-IDF Content Cosine Nearest-Neighbors** — pure semantic item similarity
  2. **Hybrid Content-Similarity + Commercial Velocity & Quality Ranker** ($\alpha \cdot \text{cosine\_sim} + \beta \cdot \text{velocity\_score} - \gamma \cdot \text{refund\_penalty}$) — balances semantic relevance with proven commercial demand and low return rates
  3. **TruncatedSVD (LSA 64-dim) + Numeric Feature KNN** — dense latent semantic embeddings combined with standardized price/velocity vectors for faster cosine lookup and complementary price-tier matching
- **Validation Strategy:**
  - **Held-Out Catalog Cohort & Masked-Attribute Evaluation (`80/20` split weighted by SKU revenue tiers):**
    - Evaluate semantic/category retrieval quality using **Brand/Collection Token Overlap Precision@K & Recall@K**, **NDCG@5 / NDCG@10** (against commercial quality + shared product-family relevance labels), **Intra-List Diversity**, **Catalog Coverage (%)**, and **Return-Rate Safety Rate** (confirming recommended SKUs aren't high-refund defective items).
    - Also inspect qualitative sample queries (`22423`, `85123A`, `20725`, `22197`) side-by-side vs. popularity baseline.
- **Evaluation Metrics:** `NDCG@5`, `Precision@5`, `Catalog Coverage (%)`, `Mean Cosine Relevance`, `Avg Recommended Refund Rate (%)`, and inference latency (`ms`).
- **Estimated Training Duration:** ~30–40s Gold view fetch + ~2–4s TF-IDF/SVD + KNN index build & evaluation = **~35–45 seconds**.
- **Required Python Libraries:** `numpy`, `pandas`, `scikit-learn` (`TfidfVectorizer`, `TruncatedSVD`, `NearestNeighbors`), `scipy`, `joblib`.
- **Data Leakage Prevention:**
  - `TfidfVectorizer`, `TruncatedSVD`, and numeric `StandardScaler` fit strictly on the training catalog split during validation before computing holdout retrieval metrics; only final production artifact refits on full `TENANT_DEFAULT` catalog after winning hyperparameters are locked.
  - Query SKU itself and zero-stock/negative-revenue adjustments are masked out from recommendation candidates.
- **Future Agentic AI Compatibility:**
  - Returns `recommendation_basis` (`HYBRID_SEMANTIC_VELOCITY`, `LATENT_CATALOG_KNN`, `CO_PURCHASE_AFFINITY`), normalized `affinity_score`, SKU `average_selling_price` & `refund_risk` context, plus structured bundle/upsell metadata (`bundle_price_delta`, `collection_match_terms`) so an AI agent can compose validated cross-sell bundles without inventing SKU names or prices.

---

## 4. End-to-End Execution Roadmap (Upon User Approval)

| Stage | Scope | Target Artifacts | Status |
|---|---|---|---|
| **12.1 Dependency Setup** | Install `scikit-learn`, `scipy`, `statsmodels`, `joblib` in `.venv` cleanly & record `backend/requirements.txt` | `.venv`, `backend/requirements.txt` | **Awaiting Approval** |
| **12.2 Training Pipeline & Agentic Schemas** | Upgrade `ml_training_service.py` (single-fetch DataFrame caching, champion/challenger CV benchmarking, leakage checks, `.joblib` + JSON artifact persistence), `ml_service.py`, `schemas/ml.py` (Agentic AI structured fields) | `backend/app/services/`, `backend/app/schemas/ml.py` | **Awaiting Approval** |
| **12.3 Full Model Training & Evaluation Run** | Run full training & comparative evaluation across all 4 models on `retail_sales_db` (`TENANT_DEFAULT`), inspect CV/holdout metrics, confusion matrices, residuals & slices, and activate best verified champion models | `storage/models/TENANT_DEFAULT/*`, `ml_model_registry` | **Awaiting Approval** |
| **12.4 Frontend Integration & Verification** | Display comparative evaluation metrics (MAE/RMSE/ROC-AUC/Silhouette/NDCG), Champion vs Baseline indicators, and test via `pytest`, `tsc --noEmit`, `vite build`, & live API inference checks | `dashboard/`, `backend/tests/` | **Awaiting Approval** |
| **12.5 Documentation & GitHub Sync** | Generate Milestone 12 Evaluation Report, update `ML_ARCHITECTURE.md`, `PROJECT_STATUS.md`, `CHANGELOG.md`, run `scripts/git_backup.ps1`, verify `origin/main` parity | `docs/`, GitHub `main` | **Awaiting Approval** |

---

## 5. Approval Request
Please review this training plan and confirm whether you approve:
1. Installing `scikit-learn`, `scipy`, `statsmodels`, and `joblib` into `.venv` (while keeping `.joblib`/binary weights ignored from Git).
2. Upgrading the training/inference services for all four models + Agentic AI structured response fields.
3. Executing full training and Champion-vs-Baseline evaluation against `retail_sales_db` (`TENANT_DEFAULT`) while keeping Bronze (`541,909`), Silver (`541,877`), baseline `v_gold_*` views, and existing heuristic records intact.
