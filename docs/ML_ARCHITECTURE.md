# Machine Learning Architecture

## 1. Current Implementation Status: Preliminary Heuristic Inference
All four ML capabilities in [backend/app/services/ml_service.py](../backend/app/services/ml_service.py) and [dashboard/src/components/views/MachineLearningViews.tsx](../dashboard/src/components/views/MachineLearningViews.tsx) currently execute **preliminary rule-based / statistical heuristic calculations** rather than trained ML models. Every UI view displays a prominent preliminary heuristic disclaimer banner.

## 2. Implemented Capabilities & Feature Sources

| Capability | Endpoint | Gold View Source | Current Method | Persistence |
|---|---|---|---|---|
| Customer Segmentation | `GET /api/v1/ml/segmentation` | `v_gold_customer_rfm_segmentation` | Rule-based RFM thresholds (recency from `2011-12-10` anchor, orders, net spend) | Transient JSON |
| Sales Forecast | `GET /api/v1/ml/forecast` | `v_gold_executive_daily_sales` | 60-day baseline avg, 14-day recent vs prior gradient, weekday seasonality (`0.70`/`1.05`), +/-15% bounds | Transient JSON |
| Purchase Prediction | `POST /api/v1/ml/purchase-prediction` | `v_gold_customer_rfm_segmentation` | Additive propensity scoring (`0.50` base + order/recency/return-rate adjustments) | Transient JSON |
| Product Recommendations | `GET /api/v1/ml/recommendations` | `v_gold_product_affinity` + `v_gold_product_performance` | Co-purchase lookup (`MAX_EXECUTION_TIME(2000)`) with `TOP_SELLER_VELOCITY` fallback | Transient JSON |

## 3. Known Limitations & Future Training Architecture
- **No Trained Artifacts Yet:** No serialized models (`.pkl`, `.joblib`, `.onnx`, `.pt`, `.h5`) or model registry tables exist in the workspace or MySQL database.
- **Planned Safeguards for Future Training (M13):**
  - Strict temporal train/validation/test splits to prevent future leakage in sales forecasting and churn modeling.
  - Exclusion of raw binary model weights from Git (`models/`, `*.pkl`, `*.joblib`, etc. are ignored in `.gitignore`); track only training scripts, metrics, and metadata references.
