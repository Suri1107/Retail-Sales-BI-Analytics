"""Pydantic schemas for Machine Learning Prediction, Evaluation & Agentic AI Readiness."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class AdvisoryAction(BaseModel):
    """Structured advisory recommendation for downstream BI dashboards and future Agentic AI."""

    action_code: str
    title: str
    rationale: str
    priority: Literal["LOW", "MEDIUM", "HIGH"] = "MEDIUM"
    target_entity: Optional[str] = None
    advisory_only: bool = True


class AgenticModelMetadataMixin(BaseModel):
    """Shared Agentic AI compatibility metadata across all ML prediction responses."""

    model_name: Optional[str] = None
    model_version_id: Optional[str] = None
    model_algorithm: Optional[str] = None
    is_heuristic: bool = True
    prediction_id: Optional[str] = None
    prediction_timestamp: Optional[str] = None
    dataset_upload_id: Optional[str] = None
    dataset_fencing_token: Optional[int] = None
    confidence_score: Optional[float] = Field(
        default=None,
        description="Statistically justified prediction confidence (0.0-1.0) or null if non-probabilistic heuristic",
    )
    confidence_note: Optional[str] = None
    model_limitations: List[str] = Field(default_factory=list)
    explainable_insights: List[str] = Field(default_factory=list)
    suggested_actions: List[AdvisoryAction] = Field(default_factory=list)
    evaluation_summary: Optional[Dict[str, Any]] = None


# ------------------------------------------------------------------------------
# 1. Customer Segmentation
# ------------------------------------------------------------------------------
class CustomerSegmentItem(BaseModel):
    customer_id: int
    recency_days: int
    total_orders: int
    net_monetary_value: float
    return_rate_pct: float
    segment_label: str = Field(..., description="E.g. Champions, Loyal Customers, At Risk, Lost")
    recommended_action: str
    cluster_confidence: Optional[float] = None


class SegmentationSummary(BaseModel):
    total_customers_segmented: int
    segment_counts: dict[str, int]


class CustomerSegmentationResponse(AgenticModelMetadataMixin):
    summary: SegmentationSummary
    items: List[CustomerSegmentItem]


# ------------------------------------------------------------------------------
# 2. Sales Forecasting
# ------------------------------------------------------------------------------
class ForecastPoint(BaseModel):
    forecast_date: str
    predicted_revenue: float
    lower_bound: float
    upper_bound: float
    confidence_interval: float = 0.95


class SalesForecastResponse(AgenticModelMetadataMixin):
    tenant_id: str
    forecast_horizon_days: int
    historical_baseline_daily_avg: float
    trend_direction: str = Field(..., description="GROWTH, STABLE, DECLINE")
    forecast_points: List[ForecastPoint]


# ------------------------------------------------------------------------------
# 3. Customer Purchase & Churn Prediction
# ------------------------------------------------------------------------------
class PurchasePredictionRequest(BaseModel):
    customer_id: int = Field(..., description="Unique registered customer identifier")


class PurchasePredictionResponse(AgenticModelMetadataMixin):
    tenant_id: str
    customer_id: int
    purchase_propensity_score: float = Field(..., description="Probability of repeat purchase in next 30 days (0.0 to 1.0)")
    churn_risk_score: float = Field(..., description="Probability of customer inactivity risk (0.0 to 1.0)")
    risk_tier: str = Field(..., description="LOW, MEDIUM, HIGH")
    predicted_order_value_next_30d: float
    key_drivers: List[str]


# ------------------------------------------------------------------------------
# 4. Product Recommendation
# ------------------------------------------------------------------------------
class RecommendedProduct(BaseModel):
    stock_code: str
    description: Optional[str] = None
    affinity_score: float
    recommendation_basis: str = Field(
        ...,
        description="CO_PURCHASE_AFFINITY, TOP_SELLER_VELOCITY, CONTENT_SIMILARITY_HYBRID, ITEM_BASKET_CF",
    )


class ProductRecommendationResponse(AgenticModelMetadataMixin):
    tenant_id: str
    query_stock_code: Optional[str] = None
    query_customer_id: Optional[int] = None
    recommendations: List[RecommendedProduct]
    total_recommendations: int
