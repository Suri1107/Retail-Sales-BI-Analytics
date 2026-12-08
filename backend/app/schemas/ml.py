"""Pydantic schemas for Machine Learning Prediction and Inference endpoints."""

from typing import List, Optional
from pydantic import BaseModel, Field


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


class SegmentationSummary(BaseModel):
    total_customers_segmented: int
    segment_counts: dict[str, int]


class CustomerSegmentationResponse(BaseModel):
    summary: SegmentationSummary
    items: List[CustomerSegmentItem]
    model_version_id: Optional[str] = None
    model_algorithm: Optional[str] = None
    is_heuristic: bool = True
    prediction_id: Optional[str] = None


# ------------------------------------------------------------------------------
# 2. Sales Forecasting
# ------------------------------------------------------------------------------
class ForecastPoint(BaseModel):
    forecast_date: str
    predicted_revenue: float
    lower_bound: float
    upper_bound: float
    confidence_interval: float = 0.95


class SalesForecastResponse(BaseModel):
    tenant_id: str
    forecast_horizon_days: int
    historical_baseline_daily_avg: float
    trend_direction: str = Field(..., description="GROWTH, STABLE, DECLINE")
    forecast_points: List[ForecastPoint]
    model_version_id: Optional[str] = None
    model_algorithm: Optional[str] = None
    is_heuristic: bool = True
    prediction_id: Optional[str] = None


# ------------------------------------------------------------------------------
# 3. Customer Purchase & Churn Prediction
# ------------------------------------------------------------------------------
class PurchasePredictionRequest(BaseModel):
    customer_id: int = Field(..., description="Unique registered customer identifier")


class PurchasePredictionResponse(BaseModel):
    tenant_id: str
    customer_id: int
    purchase_propensity_score: float = Field(..., description="Probability of repeat purchase in next 30 days (0.0 to 1.0)")
    churn_risk_score: float = Field(..., description="Probability of customer churn (0.0 to 1.0)")
    risk_tier: str = Field(..., description="LOW, MEDIUM, HIGH")
    predicted_order_value_next_30d: float
    key_drivers: List[str]
    model_version_id: Optional[str] = None
    model_algorithm: Optional[str] = None
    is_heuristic: bool = True
    prediction_id: Optional[str] = None


# ------------------------------------------------------------------------------
# 4. Product Recommendation
# ------------------------------------------------------------------------------
class RecommendedProduct(BaseModel):
    stock_code: str
    description: Optional[str] = None
    affinity_score: float
    recommendation_basis: str = Field(..., description="CO_PURCHASE_AFFINITY, TOP_SELLER_VELOCITY, REPEAT_CATEGORY")


class ProductRecommendationResponse(BaseModel):
    tenant_id: str
    query_stock_code: Optional[str] = None
    query_customer_id: Optional[int] = None
    recommendations: List[RecommendedProduct]
    total_recommendations: int
    model_version_id: Optional[str] = None
    model_algorithm: Optional[str] = None
    is_heuristic: bool = True
    prediction_id: Optional[str] = None
