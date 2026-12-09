# Machine Learning Architecture

## 1. Registry-Backed Runtime: Baselines, Trained Candidates & Agentic AI Readiness
[backend/app/services/ml_service.py](../backend/app/services/ml_service.py), [backend/app/services/ml_training_service.py](../backend/app/services/ml_training_service.py), `backend/app/services/ml_trainers/`, and [dashboard/src/components/views/MachineLearningViews.tsx](../dashboard/src/components/views/MachineLearningViews.tsx) implement a **SHA-256-verified ML Model Registry (`ml_model_registry`)**:
- **Non-Auto-Activation Governance:** New training runs default to `activate = False` (`training_status = 'REGISTERED'`) so currently active models stay live until explicit evaluation review and approval.
- **Trusted Artifact Verification:** [common.py](../backend/app/services/ml_trainers/common.py) verifies both path containment inside `storage/models/` and exact SHA-256 parity (`artifact_sha256` + `pipeline_sha256`) before `joblib.load()`.
- **Future Agentic AI Contracts ([schemas/ml.py](../backend/app/schemas/ml.py)):** Every `/ml/*` prediction emits `model_name`, `model_version_id`, `model_algorithm`, `is_heuristic`, `prediction_timestamp`, `dataset_upload_id`, `dataset_fencing_token`, statistically justified `confidence_score`/`confidence_note`, `model_limitations`, `explainable_insights`, structured `suggested_actions` (`advisory_only: true`), and `evaluation_summary`.

## 2. Implemented Training Suites & Latest Benchmark Status (`retail_sales_db`)

| Domain | Data Source & Safeguards | Candidates Benchmarked | Evaluation Protocol & Honest Findings |
|---|---|---|---|
| **Sales Forecasting** (`SALES_FORECAST`) | `v_gold_executive_daily_sales` (`305` trading days across `374` calendar days; `69` closed store days audited prior to 7d lags) | `NaivePersistence`, `SeasonalNaive7d`, `HeuristicBaseline`, `RidgeCalendarLag`, `HoltWintersDamped`, `HistGradientBoosting`, `RandomForest` | Chronological `TimeSeriesSplit` CV + 61-step recursive holdout (`MAE`, `RMSE`, `WAPE`, `MASE`). Simple `HeuristicBaseline` (`WAPE=22.67%`) outperformed `MDL_SALE_53334D3DFE` RandomForest (`WAPE=31.37%`) due to 1-year history & Q4 surge |
| **Customer Segmentation** (`CUSTOMER_SEGMENTATION`) | `v_gold_customer_rfm_segmentation` (`4,372` customers; signed-log handles `44` negative-net-spend accounts safely) | `KMeans`, `GaussianMixture`, `AgglomerativeClustering` ($K \in \{4, 5, 6\}$) | Unsupervised separation & stability (`Silhouette`, `DBI`, `Calinski-Harabasz`, `Bootstrap ARI`). `MDL_CUST_5906AFE772` `KMeans K=5` leads (`Silhouette=0.3892`, `ARI=0.9816`) |
| **Repeat Purchase & Inactivity Risk** (`PURCHASE_PROPENSITY`) | Strict non-overlapping 30d window (`pre_cutoff <= T_c` -> `T_c < t <= T_c + 30d`) | `MajorityBaseline`, `LogisticRegressionL2`, `RandomForestCalibrated`, `HistGradientBoostingCalibrated` | Requires approved temporal daily view `v_gold_ml_customer_daily_activity` (`HTTP 412` guard blocks substituting static `total_orders >= 2`) |
| **Product Recommendation** (`PRODUCT_RECOMMENDATION`) | `v_gold_product_performance` (`3,898` commercial SKUs; admin fee codes excluded; avoids `v_gold_product_affinity`) | `PopularityVelocityBaseline`, `TfidfContentCosine`, `ContentVelocityHybrid`, `LatentSemanticHybridKNN` | `MDL_PROD_B372BF8302` (`ContentVelocityHybrid`) raises coverage to `16.75%` and lowers recommended refund rate (`1.87%` vs `3.41%`), explicitly labeled content-similarity until basket view is approved |

## 3. Security & Privacy Rules
- Serialized artifacts (`*.joblib`, `*.pkl`, `storage/models/`, `reports/`, `*.png` under `storage/`) remain outside Git via `.gitignore` and `scripts/git_backup.ps1`.
- Heuristic predictions (`is_heuristic = TRUE`) are never presented as trained ML models.
