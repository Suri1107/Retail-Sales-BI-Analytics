# Machine Learning Readiness

Implemented in `backend/app/services/ml_service.py` and `dashboard/src/components/views/MachineLearningViews.tsx`.

> **Important:** All four current ML endpoints execute **preliminary rule-based / heuristic calculations** over live Gold analytical views (`v_gold_customer_rfm_segmentation`, `v_gold_executive_daily_sales`, `v_gold_product_performance`, `v_gold_product_affinity`) and are explicitly labeled as preliminary predictions in the UI, not trained ML models.

## Endpoints
1. `GET /api/v1/ml/segmentation` — RFM cluster assignment (`Champions`, `Loyal Customers`, `Potential Loyalists`, `At Risk`, `Hibernating`, `Lost`)
2. `GET /api/v1/ml/forecast` — Rolling historical moving-average revenue forecast with weekday seasonality & 95% confidence bounds
3. `POST /api/v1/ml/purchase-prediction` — 30-day repeat-purchase propensity & churn risk tier
4. `GET /api/v1/ml/recommendations` — Co-purchase affinity lookup (`MAX_EXECUTION_TIME(2000)`) with `TOP_SELLER_VELOCITY` fallback
