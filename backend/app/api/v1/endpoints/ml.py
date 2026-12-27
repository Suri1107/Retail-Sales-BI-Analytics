"""FastAPI endpoints for Machine Learning Inference, Registry, Training, and Prediction History."""

from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import (
    get_current_active_user,
    get_tenant_db_session,
    require_workspace_owner_or_roles,
)
from backend.app.core.cache import analytics_cache, is_cacheable_db_session
from backend.app.core.security import TokenPayload
from backend.app.schemas.ml import (
    CustomerSegmentationResponse,
    ProductRecommendationResponse,
    PurchasePredictionRequest,
    PurchasePredictionResponse,
    SalesForecastResponse,
)
from backend.app.schemas.persistence import (
    MLModelRegistryItem,
    MLModelRegistryListResponse,
    MLPredictionHistoryResponse,
    MLTrainRequest,
    MLTrainResponse,
)
from backend.app.services.ml_service import MLService
from backend.app.services.ml_training_service import MLTrainingService

router = APIRouter()


@router.get("/segmentation", response_model=CustomerSegmentationResponse, summary="Customer RFM Behavioral Segmentation")
async def get_customer_segmentation(
    limit: int = Query(default=50, ge=1, le=500, description="Max customer segment profiles to return"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    if is_cacheable_db_session(db):
        return await analytics_cache.get_or_compute(
            current_user.tenant_id,
            "ml_segmentation",
            str(limit),
            lambda: MLService.get_customer_segmentation(
                db, current_user.tenant_id, limit=limit, user_id=current_user.sub, user_role=current_user.role
            ),
        )
    return await MLService.get_customer_segmentation(
        db, current_user.tenant_id, limit=limit, user_id=current_user.sub, user_role=current_user.role
    )


@router.get("/forecast", response_model=SalesForecastResponse, summary="Sales & Revenue Forecast")
async def get_sales_forecast(
    horizon_days: int = Query(default=30, ge=7, le=90, description="Forecast horizon in days (7, 14, 30, 60, 90)"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    if is_cacheable_db_session(db):
        return await analytics_cache.get_or_compute(
            current_user.tenant_id,
            "ml_forecast",
            str(horizon_days),
            lambda: MLService.get_sales_forecast(
                db, current_user.tenant_id, horizon_days=horizon_days, user_id=current_user.sub, user_role=current_user.role
            ),
        )
    return await MLService.get_sales_forecast(
        db, current_user.tenant_id, horizon_days=horizon_days, user_id=current_user.sub, user_role=current_user.role
    )


@router.post("/purchase-prediction", response_model=PurchasePredictionResponse, summary="Customer Purchase Propensity & Churn Risk")
async def predict_customer_purchase(
    payload: PurchasePredictionRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    res = await MLService.get_purchase_prediction(
        db, current_user.tenant_id, customer_id=payload.customer_id, user_id=current_user.sub, user_role=current_user.role
    )
    try:
        from backend.app.services.admin_ops_service import record_user_action

        await record_user_action(
            db,
            user_id=current_user.sub,
            tenant_id=current_user.tenant_id,
            action_type="ML_PREDICT",
            target_ref=f"purchase-prediction:{payload.customer_id}",
        )
        await db.commit()
    except Exception:
        try:
            await db.rollback()
        except Exception:
            pass
    return res


@router.get("/recommendations", response_model=ProductRecommendationResponse, summary="Product Recommendations")
async def get_product_recommendations(
    stock_code: Optional[str] = Query(default=None, description="Source product stock code"),
    customer_id: Optional[int] = Query(default=None, description="Target customer identifier"),
    top_n: int = Query(default=5, ge=1, le=20, description="Number of recommendations to return"),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    if is_cacheable_db_session(db):
        return await analytics_cache.get_or_compute(
            current_user.tenant_id,
            "ml_recommendations",
            f"{stock_code or ''}:{customer_id or ''}:{top_n}",
            lambda: MLService.get_product_recommendations(
                db=db,
                tenant_id=current_user.tenant_id,
                stock_code=stock_code,
                customer_id=customer_id,
                top_n=top_n,
                user_id=current_user.sub,
                user_role=current_user.role,
            ),
        )
    return await MLService.get_product_recommendations(
        db=db,
        tenant_id=current_user.tenant_id,
        stock_code=stock_code,
        customer_id=customer_id,
        top_n=top_n,
        user_id=current_user.sub,
        user_role=current_user.role,
    )


# ==============================================================================
# Milestone 11 Persistence Endpoints: Model Registry, Training & Prediction History
# ==============================================================================
@router.get("/models", response_model=MLModelRegistryListResponse, summary="List Registered ML Models & Versions")
async def list_ml_models(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    return await MLService.list_models(db, current_user.tenant_id)


@router.post(
    "/models/train",
    response_model=MLTrainResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_workspace_owner_or_roles(["ADMIN", "TENANT_ADMIN", "DATA_ENGINEER"]))],
    summary="Train and Register Reproducible ML Model Artifact",
)
async def train_ml_model(
    payload: MLTrainRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    return await MLTrainingService.train_and_register(
        db, current_user.tenant_id, current_user.sub, current_user.role, payload
    )


@router.post(
    "/models/{model_version_id}/activate",
    response_model=MLModelRegistryItem,
    dependencies=[Depends(require_workspace_owner_or_roles(["ADMIN", "TENANT_ADMIN"]))],
    summary="Activate Registered Model Version",
)
async def activate_ml_model(
    model_version_id: str,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    return await MLService.activate_model(
        db, current_user.tenant_id, current_user.sub, current_user.role, model_version_id
    )


@router.get("/predictions/history", response_model=MLPredictionHistoryResponse, summary="List ML Prediction History")
async def list_ml_prediction_history(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    return await MLService.list_prediction_history(db, current_user.tenant_id, limit=limit)
