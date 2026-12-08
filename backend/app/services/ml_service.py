"""Machine Learning Service: Model Registry Inference, Artifact Loading, and Prediction History.

Supports:
1. Customer RFM Segmentation & Behavioral Clustering
2. Time-Series Sales & Revenue Forecasting
3. Customer Purchase Propensity & Churn Risk Prediction
4. Market Basket Product Recommendation & Association Filtering

Reuses governed Gold Views while persisting every inference call to ml_prediction_history
and supporting both preliminary heuristic baselines and trained model artifacts in storage/models/.
"""

import json
import math
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.schemas.ml import (
    CustomerSegmentationResponse,
    CustomerSegmentItem,
    ForecastPoint,
    ProductRecommendationResponse,
    PurchasePredictionResponse,
    RecommendedProduct,
    SalesForecastResponse,
    SegmentationSummary,
)
from backend.app.schemas.persistence import (
    MLModelRegistryItem,
    MLModelRegistryListResponse,
    MLPredictionHistoryItem,
    MLPredictionHistoryResponse,
)
from backend.app.services.audit_service import parse_json_field, record_activity

DEFAULT_HEURISTIC_MODELS = {
    "CUSTOMER_SEGMENTATION": ("MDL_SEG_HEURISTIC_V1", "Rule-Based RFM Threshold Clustering"),
    "SALES_FORECAST": ("MDL_FC_HEURISTIC_V1", "Rolling 60-Day Moving Average Heuristic"),
    "PURCHASE_PROPENSITY": ("MDL_PROP_HEURISTIC_V1", "Additive RFM Propensity & Churn Heuristic"),
    "PRODUCT_RECOMMENDATION": ("MDL_REC_HEURISTIC_V1", "Co-Purchase Affinity + Velocity Heuristic"),
}


async def _resolve_active_model(
    db: AsyncSession, tenant_id: str, model_name: str
) -> Tuple[str, str, bool, Optional[Dict[str, Any]]]:
    """Resolves active model version from ml_model_registry and loads artifact JSON if trained."""
    default_id, default_algo = DEFAULT_HEURISTIC_MODELS[model_name]
    try:
        res = await db.execute(
            text(
                """
                SELECT model_version_id, algorithm, is_heuristic, artifact_relative_path
                FROM ml_model_registry
                WHERE tenant_id = :tenant_id AND model_name = :model_name AND is_active = TRUE
                ORDER BY trained_at DESC
                LIMIT 1;
                """
            ),
            {"tenant_id": tenant_id, "model_name": model_name},
        )
        row = res.mappings().first()
    except Exception:
        row = None

    if not row:
        return default_id, default_algo, True, None

    model_version_id = row["model_version_id"]
    algorithm = row["algorithm"]
    is_heuristic = bool(row["is_heuristic"])
    artifact_data = None
    if not is_heuristic and row["artifact_relative_path"]:
        base_dir = settings.MODEL_ARTIFACT_DIR.resolve()
        full_path = (base_dir / row["artifact_relative_path"]).resolve()
        if base_dir in full_path.parents and full_path.exists():
            try:
                artifact_data = json.loads(full_path.read_text(encoding="utf-8"))
            except Exception:
                artifact_data = None

    return model_version_id, algorithm, is_heuristic, artifact_data


async def _get_active_dataset_lineage(db: AsyncSession, tenant_id: str) -> Tuple[Optional[str], Optional[int]]:
    try:
        res = await db.execute(
            text(
                """
                SELECT active_upload_id, active_fencing_token
                FROM tenant_dataset_active_version
                WHERE tenant_id = :tenant_id
                LIMIT 1;
                """
            ),
            {"tenant_id": tenant_id},
        )
        row = res.mappings().first()
        if row:
            return row["active_upload_id"], int(row["active_fencing_token"])
    except Exception:
        pass
    return None, None


async def _persist_prediction(
    db: AsyncSession,
    tenant_id: str,
    model_version_id: str,
    user_id: Optional[str],
    user_role: str,
    prediction_type: str,
    input_params: Dict[str, Any],
    output_summary: Dict[str, Any],
    latency_ms: float,
) -> Optional[str]:
    """Logs prediction metadata and model version provenance into ml_prediction_history."""
    if not hasattr(db, "commit"):
        # Unit test MockDatabaseSession without transaction lifecycle skips DB history insert
        return None

    prediction_id = f"PRD_{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8].upper()}"
    upload_id, fencing_token = await _get_active_dataset_lineage(db, tenant_id)
    actor = user_id or "SYSTEM"
    try:
        await db.execute(
            text(
                """
                INSERT INTO ml_prediction_history (
                    prediction_id, tenant_id, model_version_id, requested_by_user,
                    prediction_type, input_params_json, output_summary_json,
                    latency_ms, dataset_upload_id, dataset_fencing_token
                ) VALUES (
                    :prediction_id, :tenant_id, :model_version_id, :requested_by_user,
                    :prediction_type, :input_params_json, :output_summary_json,
                    :latency_ms, :dataset_upload_id, :dataset_fencing_token
                );
                """
            ),
            {
                "prediction_id": prediction_id,
                "tenant_id": tenant_id,
                "model_version_id": model_version_id,
                "requested_by_user": actor,
                "prediction_type": prediction_type,
                "input_params_json": json.dumps(input_params, default=str),
                "output_summary_json": json.dumps(output_summary, default=str),
                "latency_ms": round(latency_ms, 2),
                "dataset_upload_id": upload_id,
                "dataset_fencing_token": fencing_token,
            },
        )
        await record_activity(
            db, tenant_id, actor, user_role,
            action_type="ML_PREDICTION", resource_type=prediction_type, resource_id=prediction_id,
            details={"model_version_id": model_version_id, **output_summary},
        )
        await db.commit()
        return prediction_id
    except Exception:
        try:
            await db.rollback()
        except Exception:
            pass
        return None


class MLService:
    @staticmethod
    async def list_models(db: AsyncSession, tenant_id: str) -> MLModelRegistryListResponse:
        res = await db.execute(
            text(
                """
                SELECT model_version_id, tenant_id, model_name, version_tag, algorithm,
                       is_heuristic, artifact_relative_path, artifact_sha256,
                       training_dataset_upload_id, training_fencing_token,
                       hyperparameters_json, evaluation_metrics_json, training_notes,
                       training_status, is_active, trained_by_user, trained_at
                FROM ml_model_registry
                WHERE tenant_id = :tenant_id
                ORDER BY trained_at DESC;
                """
            ),
            {"tenant_id": tenant_id},
        )
        rows = res.mappings().all()
        items = [
            MLModelRegistryItem(
                model_version_id=r["model_version_id"],
                tenant_id=r["tenant_id"],
                model_name=r["model_name"],
                version_tag=r["version_tag"],
                algorithm=r["algorithm"],
                is_heuristic=bool(r["is_heuristic"]),
                artifact_relative_path=r["artifact_relative_path"],
                artifact_sha256=r["artifact_sha256"],
                training_dataset_upload_id=r["training_dataset_upload_id"],
                training_fencing_token=int(r["training_fencing_token"]) if r["training_fencing_token"] is not None else None,
                hyperparameters_json=parse_json_field(r["hyperparameters_json"], {}),
                evaluation_metrics_json=parse_json_field(r["evaluation_metrics_json"], {}),
                training_notes=r["training_notes"],
                training_status=r["training_status"],
                is_active=bool(r["is_active"]),
                trained_by_user=r["trained_by_user"],
                trained_at=str(r["trained_at"]),
            )
            for r in rows
        ]
        return MLModelRegistryListResponse(items=items, total_count=len(items))

    @staticmethod
    async def activate_model(
        db: AsyncSession, tenant_id: str, user_id: str, user_role: str, model_version_id: str
    ) -> MLModelRegistryItem:
        res = await db.execute(
            text(
                """
                SELECT model_version_id, model_name
                FROM ml_model_registry
                WHERE tenant_id = :tenant_id AND model_version_id = :mvid
                LIMIT 1;
                """
            ),
            {"tenant_id": tenant_id, "mvid": model_version_id},
        )
        row = res.mappings().first()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model version not found.")

        await db.execute(
            text(
                """
                UPDATE ml_model_registry
                SET is_active = FALSE,
                    training_status = CASE WHEN training_status = 'ACTIVE' THEN 'ARCHIVED' ELSE training_status END
                WHERE tenant_id = :tenant_id AND model_name = :model_name AND is_active = TRUE;
                """
            ),
            {"tenant_id": tenant_id, "model_name": row["model_name"]},
        )
        await db.execute(
            text(
                """
                UPDATE ml_model_registry
                SET is_active = TRUE, training_status = 'ACTIVE'
                WHERE tenant_id = :tenant_id AND model_version_id = :mvid;
                """
            ),
            {"tenant_id": tenant_id, "mvid": model_version_id},
        )
        await record_activity(
            db, tenant_id, user_id, user_role,
            action_type="ML_MODEL_ACTIVATE", resource_type="ML_MODEL", resource_id=model_version_id,
            details={"model_name": row["model_name"]},
        )
        await db.commit()

        models = await MLService.list_models(db, tenant_id)
        for m in models.items:
            if m.model_version_id == model_version_id:
                return m
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activated model not found.")

    @staticmethod
    async def list_prediction_history(
        db: AsyncSession, tenant_id: str, limit: int = 50
    ) -> MLPredictionHistoryResponse:
        res = await db.execute(
            text(
                """
                SELECT p.prediction_id, p.tenant_id, p.model_version_id,
                       m.model_name, m.version_tag, m.is_heuristic,
                       p.requested_by_user, p.prediction_type,
                       p.input_params_json, p.output_summary_json,
                       p.latency_ms, p.dataset_upload_id, p.dataset_fencing_token, p.created_at
                FROM ml_prediction_history p
                LEFT JOIN ml_model_registry m ON m.model_version_id = p.model_version_id
                WHERE p.tenant_id = :tenant_id
                ORDER BY p.created_at DESC
                LIMIT :limit;
                """
            ),
            {"tenant_id": tenant_id, "limit": limit},
        )
        rows = res.mappings().all()
        items = [
            MLPredictionHistoryItem(
                prediction_id=r["prediction_id"],
                tenant_id=r["tenant_id"],
                model_version_id=r["model_version_id"],
                model_name=r["model_name"],
                version_tag=r["version_tag"],
                is_heuristic=bool(r["is_heuristic"]) if r["is_heuristic"] is not None else None,
                requested_by_user=r["requested_by_user"],
                prediction_type=r["prediction_type"],
                input_params_json=parse_json_field(r["input_params_json"], {}),
                output_summary_json=parse_json_field(r["output_summary_json"], {}),
                latency_ms=float(r["latency_ms"]) if r["latency_ms"] is not None else None,
                dataset_upload_id=r["dataset_upload_id"],
                dataset_fencing_token=int(r["dataset_fencing_token"]) if r["dataset_fencing_token"] is not None else None,
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]
        return MLPredictionHistoryResponse(items=items, total_count=len(items))

    @staticmethod
    async def get_customer_segmentation(
        db: AsyncSession,
        tenant_id: str,
        limit: int = 100,
        user_id: Optional[str] = None,
        user_role: str = "ANALYST",
    ) -> CustomerSegmentationResponse:
        t0 = time.perf_counter()
        model_version_id, algo, is_heuristic, artifact = await _resolve_active_model(
            db, tenant_id, "CUSTOMER_SEGMENTATION"
        )

        query = text(
            """
            SELECT customer_id, first_purchase_date, last_purchase_date, total_orders,
                   is_repeat_customer, total_monetary_value, net_monetary_value, return_rate_pct
            FROM v_gold_customer_rfm_segmentation
            WHERE customer_id IS NOT NULL
            ORDER BY net_monetary_value DESC
            LIMIT :limit;
            """
        )
        result = await db.execute(query, {"limit": limit})
        rows = result.mappings().all()

        if not rows:
            return CustomerSegmentationResponse(
                summary=SegmentationSummary(total_customers_segmented=0, segment_counts={}),
                items=[],
                model_version_id=model_version_id,
                model_algorithm=algo,
                is_heuristic=is_heuristic,
            )

        items: List[CustomerSegmentItem] = []
        counts: dict[str, int] = {
            "Champions": 0,
            "Loyal Customers": 0,
            "Potential Loyalists": 0,
            "At Risk": 0,
            "Hibernating": 0,
            "Lost": 0,
        }
        action_map = {
            "Champions": "Offer exclusive VIP early access and loyalty rewards.",
            "Loyal Customers": "Upsell complementary catalog categories.",
            "Potential Loyalists": "Trigger second-order discount coupon within 14 days.",
            "At Risk": "Deploy personalized win-back email campaign with special incentives.",
            "Lost": "Move to low-frequency seasonal newsletter list.",
            "Hibernating": "Re-engage with popular seasonal top sellers.",
        }
        anchor_date = datetime(2011, 12, 10)

        for r in rows:
            last_dt = r["last_purchase_date"]
            if isinstance(last_dt, str):
                last_dt = datetime.strptime(last_dt[:10], "%Y-%m-%d")
            elif not isinstance(last_dt, datetime):
                last_dt = anchor_date

            recency_days = max((anchor_date - last_dt).days, 0)
            orders = int(r["total_orders"])
            net_val = float(r["net_monetary_value"])
            ret_rate = float(r["return_rate_pct"])

            if artifact and artifact.get("model_type") == "kmeans_rfm_v1":
                vec = np.array([float(recency_days), math.log1p(max(orders, 0)), math.log1p(max(net_val, 0.0))])
                mean = np.array(artifact["mean"])
                std = np.array(artifact["std"])
                centroids = np.array(artifact["centroids"])
                scaled = (vec - mean) / std
                cluster_idx = int(np.argmin(np.linalg.norm(centroids - scaled, axis=1)))
                label = artifact["cluster_label_map"].get(str(cluster_idx), "Hibernating")
                action = action_map.get(label, "Target with lifecycle retention offer.")
            else:
                if orders >= 5 and net_val >= 2000 and recency_days <= 45:
                    label = "Champions"
                elif orders >= 3 and net_val >= 800 and recency_days <= 90:
                    label = "Loyal Customers"
                elif orders >= 1 and recency_days <= 30:
                    label = "Potential Loyalists"
                elif orders >= 3 and recency_days > 90 and net_val >= 500:
                    label = "At Risk"
                elif recency_days > 180 and net_val < 300:
                    label = "Lost"
                else:
                    label = "Hibernating"
                action = action_map[label]

            counts[label] = counts.get(label, 0) + 1
            items.append(
                CustomerSegmentItem(
                    customer_id=int(r["customer_id"]),
                    recency_days=recency_days,
                    total_orders=orders,
                    net_monetary_value=round(net_val, 2),
                    return_rate_pct=round(ret_rate, 2),
                    segment_label=label,
                    recommended_action=action,
                )
            )

        latency_ms = (time.perf_counter() - t0) * 1000.0
        pred_id = await _persist_prediction(
            db, tenant_id, model_version_id, user_id, user_role,
            "SEGMENTATION", {"limit": limit},
            {"total_segmented": len(items), "segment_counts": counts},
            latency_ms,
        )

        return CustomerSegmentationResponse(
            summary=SegmentationSummary(total_customers_segmented=len(items), segment_counts=counts),
            items=items,
            model_version_id=model_version_id,
            model_algorithm=algo,
            is_heuristic=is_heuristic,
            prediction_id=pred_id,
        )

    @staticmethod
    async def get_sales_forecast(
        db: AsyncSession,
        tenant_id: str,
        horizon_days: int = 30,
        user_id: Optional[str] = None,
        user_role: str = "ANALYST",
    ) -> SalesForecastResponse:
        t0 = time.perf_counter()
        if horizon_days not in (7, 14, 30, 60, 90):
            horizon_days = 30

        model_version_id, algo, is_heuristic, artifact = await _resolve_active_model(
            db, tenant_id, "SALES_FORECAST"
        )

        query = text(
            """
            SELECT sales_date, net_commercial_revenue
            FROM v_gold_executive_daily_sales
            ORDER BY sales_date DESC
            LIMIT 60;
            """
        )
        result = await db.execute(query)
        rows = result.mappings().all()

        daily_revs = [
            float(r["net_commercial_revenue"])
            for r in rows
            if "net_commercial_revenue" in r and r["net_commercial_revenue"] is not None
        ]
        if not daily_revs:
            daily_revs = [25000.0]

        daily_avg = sum(daily_revs) / len(daily_revs)
        forecast_points: List[ForecastPoint] = []

        if artifact and artifact.get("model_type") == "ridge_lag_forecast_v1":
            weights = np.array(artifact["weights"], dtype=np.float64)
            x_mean = np.array(artifact["x_mean"], dtype=np.float64)
            x_std = np.array(artifact["x_std"], dtype=np.float64)
            resid_std = float(artifact["residual_std"])
            total_len = int(artifact["total_series_len"])
            history = list(artifact["tail_7_revenues"])
            start_date = datetime.strptime(artifact["last_date"], "%Y-%m-%d")

            for day in range(1, horizon_days + 1):
                f_date = start_date + timedelta(days=day)
                dow = f_date.weekday()
                is_sun = 1.0 if dow == 6 else 0.0
                is_fri_sat = 1.0 if dow in (4, 5) else 0.0
                idx_pos = float(total_len + day) / max(total_len, 1)
                raw_feats = np.array([idx_pos, history[-1], history[-7], is_sun, is_fri_sat], dtype=np.float64)
                scaled = np.r_[1.0, (raw_feats - x_mean) / x_std]
                pred = max(round(float(scaled @ weights), 2), 0.0)
                margin = round(1.96 * resid_std, 2)
                history.append(pred)
                forecast_points.append(
                    ForecastPoint(
                        forecast_date=f_date.strftime("%Y-%m-%d"),
                        predicted_revenue=pred,
                        lower_bound=max(round(pred - margin, 2), 0.0),
                        upper_bound=round(pred + margin, 2),
                        confidence_interval=0.95,
                    )
                )
            first_w = sum(p.predicted_revenue for p in forecast_points[:7]) / min(7, len(forecast_points))
            last_w = sum(p.predicted_revenue for p in forecast_points[-7:]) / min(7, len(forecast_points))
            growth_rate = (last_w - first_w) / first_w if first_w > 0 else 0.0
        else:
            if len(daily_revs) >= 14:
                recent_avg = sum(daily_revs[:14]) / 14.0
                older_avg = sum(daily_revs[14:28]) / 14.0
                growth_rate = (recent_avg - older_avg) / older_avg if older_avg > 0 else 0.0
            else:
                growth_rate = 0.02

            start_date = datetime(2011, 12, 10)
            for day in range(1, horizon_days + 1):
                f_date = start_date + timedelta(days=day)
                dow_factor = 0.70 if f_date.weekday() == 6 else 1.05
                pred = round(daily_avg * (1.0 + (growth_rate * (day / 30.0))) * dow_factor, 2)
                margin = round(pred * 0.15, 2)
                forecast_points.append(
                    ForecastPoint(
                        forecast_date=f_date.strftime("%Y-%m-%d"),
                        predicted_revenue=max(pred, 0.0),
                        lower_bound=max(round(pred - margin, 2), 0.0),
                        upper_bound=round(pred + margin, 2),
                        confidence_interval=0.95,
                    )
                )

        if growth_rate > 0.03:
            trend = "GROWTH"
        elif growth_rate < -0.03:
            trend = "DECLINE"
        else:
            trend = "STABLE"

        latency_ms = (time.perf_counter() - t0) * 1000.0
        pred_id = await _persist_prediction(
            db, tenant_id, model_version_id, user_id, user_role,
            "FORECAST", {"horizon_days": horizon_days},
            {"baseline_daily_avg": round(daily_avg, 2), "trend": trend, "points": len(forecast_points)},
            latency_ms,
        )

        return SalesForecastResponse(
            tenant_id=tenant_id,
            forecast_horizon_days=horizon_days,
            historical_baseline_daily_avg=round(daily_avg, 2),
            trend_direction=trend,
            forecast_points=forecast_points,
            model_version_id=model_version_id,
            model_algorithm=algo,
            is_heuristic=is_heuristic,
            prediction_id=pred_id,
        )

    @staticmethod
    async def get_purchase_prediction(
        db: AsyncSession,
        tenant_id: str,
        customer_id: int,
        user_id: Optional[str] = None,
        user_role: str = "ANALYST",
    ) -> PurchasePredictionResponse:
        t0 = time.perf_counter()
        model_version_id, algo, is_heuristic, artifact = await _resolve_active_model(
            db, tenant_id, "PURCHASE_PROPENSITY"
        )

        query = text(
            """
            SELECT customer_id, first_purchase_date, last_purchase_date, total_orders,
                   is_repeat_customer, total_monetary_value, net_monetary_value, return_rate_pct
            FROM v_gold_customer_rfm_segmentation
            WHERE customer_id = :customer_id
            LIMIT 1;
            """
        )
        res = await db.execute(query, {"customer_id": customer_id})
        r = res.mappings().first()

        if not r:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Customer ID {customer_id} not found in active dataset.",
            )

        anchor_date = datetime(2011, 12, 10)
        last_dt = r["last_purchase_date"]
        if isinstance(last_dt, str):
            last_dt = datetime.strptime(last_dt[:10], "%Y-%m-%d")
        elif not isinstance(last_dt, datetime):
            last_dt = anchor_date

        recency_days = max((anchor_date - last_dt).days, 0)
        orders = int(r["total_orders"])
        net_val = float(r["net_monetary_value"])
        ret_rate = float(r["return_rate_pct"])

        drivers: List[str] = []
        if artifact and artifact.get("model_type") == "logistic_propensity_v1":
            w = np.array(artifact["weights"], dtype=np.float64)
            x_mean = np.array(artifact["x_mean"], dtype=np.float64)
            x_std = np.array(artifact["x_std"], dtype=np.float64)
            raw_x = np.array([float(recency_days), math.log1p(max(net_val, 0.0)), ret_rate], dtype=np.float64)
            x_s = np.r_[1.0, (raw_x - x_mean) / x_std]
            z = float(np.clip(x_s @ w, -30.0, 30.0))
            propensity = round(1.0 / (1.0 + math.exp(-z)), 4)
            propensity = max(min(propensity, 0.99), 0.01)
            drivers.append(f"Trained Logistic Regression (recency={recency_days}d, net_spend=£{net_val:,.2f})")
            if ret_rate > 15.0:
                drivers.append(f"Elevated return rate impact ({ret_rate:.1f}%)")
        else:
            propensity = 0.50
            if orders > 3:
                propensity += 0.25
                drivers.append(f"Frequent repeat buyer ({orders} prior orders)")
            elif orders > 1:
                propensity += 0.10
                drivers.append("Has multiple verified purchases")
            if recency_days <= 30:
                propensity += 0.20
                drivers.append("Recent activity within last 30 days")
            elif recency_days > 90:
                propensity -= 0.30
                drivers.append(f"High inactivity period ({recency_days} days since last order)")
            if ret_rate > 15.0:
                propensity -= 0.15
                drivers.append(f"Elevated return rate ({ret_rate:.1f}%)")
            propensity = max(min(round(propensity, 4), 0.99), 0.01)

        churn_risk = round(1.0 - propensity, 4)
        if churn_risk >= 0.70:
            risk_tier = "HIGH"
        elif churn_risk >= 0.40:
            risk_tier = "MEDIUM"
        else:
            risk_tier = "LOW"

        expected_val = round(max((net_val / max(orders, 1)) * propensity, 0.0), 2)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        pred_id = await _persist_prediction(
            db, tenant_id, model_version_id, user_id, user_role,
            "PURCHASE_PREDICTION", {"customer_id": customer_id},
            {"propensity": propensity, "churn_risk": churn_risk, "risk_tier": risk_tier},
            latency_ms,
        )

        return PurchasePredictionResponse(
            tenant_id=tenant_id,
            customer_id=customer_id,
            purchase_propensity_score=propensity,
            churn_risk_score=churn_risk,
            risk_tier=risk_tier,
            predicted_order_value_next_30d=expected_val,
            key_drivers=drivers,
            model_version_id=model_version_id,
            model_algorithm=algo,
            is_heuristic=is_heuristic,
            prediction_id=pred_id,
        )

    @staticmethod
    async def get_product_recommendations(
        db: AsyncSession,
        tenant_id: str,
        stock_code: Optional[str] = None,
        customer_id: Optional[int] = None,
        top_n: int = 5,
        user_id: Optional[str] = None,
        user_role: str = "ANALYST",
    ) -> ProductRecommendationResponse:
        t0 = time.perf_counter()
        model_version_id, algo, is_heuristic, artifact = await _resolve_active_model(
            db, tenant_id, "PRODUCT_RECOMMENDATION"
        )
        recommendations: List[RecommendedProduct] = []

        if stock_code:
            affinity_query = text(
                """
                SELECT /*+ MAX_EXECUTION_TIME(2000) */
                    item_a, item_b, co_purchase_count
                FROM v_gold_product_affinity
                ORDER BY co_purchase_count DESC
                LIMIT 50;
                """
            )
            try:
                res = await db.execute(affinity_query)
                rows = res.mappings().all()
                for r in rows:
                    rec_code = None
                    if "rec_item" in r:
                        rec_code = r["rec_item"]
                    elif "item_a" in r and "item_b" in r:
                        if r["item_a"] == stock_code:
                            rec_code = r["item_b"]
                        elif r["item_b"] == stock_code:
                            rec_code = r["item_a"]

                    if rec_code and rec_code != stock_code:
                        recommendations.append(
                            RecommendedProduct(
                                stock_code=rec_code,
                                description=f"Frequently bought together with {stock_code}",
                                affinity_score=round(float(r["co_purchase_count"]) / 100.0, 3),
                                recommendation_basis="CO_PURCHASE_AFFINITY",
                            )
                        )
                        if len(recommendations) >= top_n:
                            break
            except Exception:
                try:
                    if hasattr(db, "rollback"):
                        await db.rollback()
                    await db.execute(
                        text("CALL sp_set_app_tenant_context(:tenant_id)"),
                        {"tenant_id": tenant_id},
                    )
                except Exception:
                    pass

        if len(recommendations) < top_n:
            exclude_codes = [r.stock_code for r in recommendations]
            if stock_code:
                exclude_codes.append(stock_code)

            if artifact and artifact.get("model_type") == "catalog_velocity_ranker_v1":
                for item in artifact.get("ranked_items", []):
                    code = item["stock_code"]
                    if code not in exclude_codes and len(recommendations) < top_n:
                        recommendations.append(
                            RecommendedProduct(
                                stock_code=code,
                                description=item.get("description"),
                                affinity_score=float(item["score"]),
                                recommendation_basis="TRAINED_VELOCITY_RANKER",
                            )
                        )
            else:
                velocity_query = text(
                    """
                    SELECT stock_code, description, net_revenue, orders_count
                    FROM v_gold_product_performance
                    ORDER BY net_revenue DESC
                    LIMIT 15;
                    """
                )
                res_v = await db.execute(velocity_query)
                v_rows = res_v.mappings().all()
                for vr in v_rows:
                    code = vr["stock_code"]
                    if code not in exclude_codes and len(recommendations) < top_n:
                        recommendations.append(
                            RecommendedProduct(
                                stock_code=code,
                                description=vr["description"],
                                affinity_score=0.85,
                                recommendation_basis="TOP_SELLER_VELOCITY",
                            )
                        )

        query_stock = stock_code if isinstance(stock_code, str) else None
        query_cust = customer_id if isinstance(customer_id, int) else None
        latency_ms = (time.perf_counter() - t0) * 1000.0

        pred_id = await _persist_prediction(
            db, tenant_id, model_version_id, user_id, user_role,
            "RECOMMENDATIONS", {"stock_code": query_stock, "customer_id": query_cust, "top_n": top_n},
            {"returned_count": len(recommendations), "top_codes": [r.stock_code for r in recommendations]},
            latency_ms,
        )

        return ProductRecommendationResponse(
            tenant_id=tenant_id,
            query_stock_code=query_stock,
            query_customer_id=query_cust,
            recommendations=recommendations,
            total_recommendations=len(recommendations),
            model_version_id=model_version_id,
            model_algorithm=algo,
            is_heuristic=is_heuristic,
            prediction_id=pred_id,
        )
