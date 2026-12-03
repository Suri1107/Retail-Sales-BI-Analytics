"""FastAPI endpoints for Machine Learning Predictions and Readiness."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_active_user, get_tenant_db_session
from backend.app.core.security import TokenPayload
from backend.app.schemas.ml import (
    CustomerSegmentationResponse,
    ProductRecommendationResponse,
    PurchasePredictionRequest,
    PurchasePredictionResponse,
    SalesForecastResponse,
)
from backend.app.services.ml_service import MLService

router = APIRouter()


@router.get("/segmentation", response_model=CustomerSegmentationResponse, summary="Customer RFM Behavioral Segmentation")
async def get_customer_segmentation(
    limit: int = Query(default=50, ge=1, le=500, description="Max customer segment profiles to return"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """
    Returns customer RFM behavioral segments (Champions, Loyal Customers, At Risk, Lost)
    with recommended actions based on historical transaction features.
    """
    return await MLService.get_customer_segmentation(db, current_user.tenant_id, limit=limit)


@router.get("/forecast", response_model=SalesForecastResponse, summary="Sales & Revenue Forecast")
async def get_sales_forecast(
    horizon_days: int = Query(default=30, ge=7, le=90, description="Forecast horizon in days (7, 14, 30, 60, 90)"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """
    Returns time-series revenue forecasts with 95% confidence intervals and trend direction
    projected from historical daily sales and seasonality patterns.
    """
    return await MLService.get_sales_forecast(db, current_user.tenant_id, horizon_days=horizon_days)


@router.post("/purchase-prediction", response_model=PurchasePredictionResponse, summary="Customer Purchase Propensity & Churn Risk")
async def predict_customer_purchase(
    payload: PurchasePredictionRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """
    Predicts 30-day repeat purchase propensity and churn risk probability for an individual customer.
    """
    return await MLService.get_purchase_prediction(db, current_user.tenant_id, customer_id=payload.customer_id)


@router.get("/recommendations", response_model=ProductRecommendationResponse, summary="Product Recommendations")
async def get_product_recommendations(
    stock_code: Optional[str] = Query(default=None, description="Source product stock code to find affinity co-purchases"),
    customer_id: Optional[int] = Query(default=None, description="Target customer identifier for personalized catalog recommendations"),
    top_n: int = Query(default=5, ge=1, le=20, description="Number of recommendations to return"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """
    Generates product recommendations using co-purchase basket affinities and top catalog velocity items.
    """
    return await MLService.get_product_recommendations(
        db=db,
        tenant_id=current_user.tenant_id,
        stock_code=stock_code,
        customer_id=customer_id,
        top_n=top_n,
    )
