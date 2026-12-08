# Machine Learning Architecture

## 1. Registry-Backed Runtime: Heuristic Baselines & Trained Models
[backend/app/services/ml_service.py](../backend/app/services/ml_service.py), [backend/app/services/ml_training_service.py](../backend/app/services/ml_training_service.py), and [dashboard/src/components/views/MachineLearningViews.tsx](../dashboard/src/components/views/MachineLearningViews.tsx) operate a **dual-mode ML Model Registry (`ml_model_registry`)**:
- **Baseline Heuristic Models (`is_heuristic = TRUE`):** Four seeded baselines (`MDL_SEG_HEURISTIC_V1`, `MDL_FC_HEURISTIC_V1`, `MDL_PROP_HEURISTIC_V1`, `MDL_REC_HEURISTIC_V1`) execute rule-calibrated statistics directly from Gold views. Heuristic predictions always return `is_heuristic: true` and trigger the Preliminary Heuristic notice in the UI so heuristic outputs are never mislabeled as trained ML models.
- **Trained Reproducible Models (`is_heuristic = FALSE`):** Authorized users (`ADMIN`, `TENANT_ADMIN`, `DATA_ENGINEER`) can train and register deterministic NumPy/Pandas model versions via `POST /api/v1/ml/models/train` and switch active serving versions via `POST /api/v1/ml/models/{model_version_id}/activate`.

## 2. Implemented Capabilities & Training Pipelines

| Capability | Inference / Train Endpoints | Gold View Source | Heuristic Baseline | Trained Model Implementation |
|---|---|---|---|---|
| Customer Segmentation | `GET /ml/segmentation`, `POST /ml/models/train` (`CUSTOMER_SEGMENTATION`) | `v_gold_customer_rfm_segmentation` | Rule-based RFM thresholds (`2011-12-10` anchor) | Standardized K-Means RFM Clustering (`kmeans_rfm_v1`, SSE inertia tracked) |
| Sales Forecast | `GET /ml/forecast`, `POST /ml/models/train` (`SALES_FORECAST`) | `v_gold_executive_daily_sales` | 60-day baseline avg, 14-day gradient, weekday seasonality | Ridge Autoregressive Lag Regression (`ridge_lag_forecast_v1`, chronological 80/20 split, MAE/RMSE holdout) |
| Purchase Propensity | `POST /ml/purchase-prediction`, `POST /ml/models/train` (`PURCHASE_PROPENSITY`) | `v_gold_customer_rfm_segmentation` | Additive RFM propensity & churn scoring | L2 Regularized Logistic Regression (`logistic_propensity_v1`, `total_orders` excluded from features to prevent label leakage) |
| Product Recommendations | `GET /ml/recommendations`, `POST /ml/models/train` (`PRODUCT_RECOMMENDATION`) | `v_gold_product_affinity` + `v_gold_product_performance` | Co-purchase lookup (`MAX_EXECUTION_TIME(2000)`) + velocity fallback | Co-Purchase Affinity + Normalized Revenue Velocity Ranker (`catalog_velocity_ranker_v1`) |

## 3. Artifact Storage, Lineage & Leakage Safeguards
- **Externalized Storage (`storage/models/<tenant_id>/<model_name>/<version_tag>/`):** Every training run writes `model_artifact.json` and `experiment_manifest.json` with SHA-256 checksum, random seed, hyperparameters, evaluation metrics, and active dataset provenance (`training_dataset_upload_id`, `training_fencing_token`). Artifacts and binaries remain outside Git (`.gitignore` + `scripts/git_backup.ps1` exclusions).
- **Prediction History (`ml_prediction_history`):** Every prediction call (`GET /ml/segmentation`, `GET /ml/forecast`, `POST /ml/purchase-prediction`, `GET /ml/recommendations`) logs `prediction_id`, `model_version_id`, `requested_by_user`, parameters, output summary, latency (`ms`), and dataset version lineage.
- **Leakage & Split Hygiene:**
  - `SALES_FORECAST` enforces a strict chronological 80/20 split and computes feature standardization (`x_mean`, `x_std`) exclusively on training rows.
  - `PURCHASE_PROPENSITY` predicts repeat customer status (`total_orders >= 2`) from recency, log net spend, and return rate without feeding `total_orders` as a feature.
- **Duplicate Tag Protection:** Reusing an existing `(tenant_id, model_name, version_tag)` cleanly returns HTTP `409 Conflict`.
