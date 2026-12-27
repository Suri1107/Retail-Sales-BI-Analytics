"""Machine Learning Service: Model Registry Inference, Trusted Artifact Loading, and Prediction History.

Supports:
1. Customer RFM Segmentation & Behavioral Clustering (sklearn KMeans/GMM/Agglomerative + heuristic baseline)
2. Time-Series Sales & Revenue Forecasting (sklearn Ridge/GBT/RF calendar-lag + heuristic baseline)
3. Customer Purchase Propensity & 30-Day Inactivity Risk Prediction (sklearn temporal/calibrated + heuristic baseline)
4. Product Recommendations (Content-Based Semantic + Commercial Velocity Hybrid + Affinity + velocity baseline)

Security & Governance:
- Reuses governed Gold Views while persisting every inference call to ml_prediction_history.
- Verifies artifact path containment AND SHA-256 checksums before loading internal .joblib files.
- Never labels heuristic baselines or similarity-only recommenders as calibrated trained accuracy.
- Returns structured advisory outputs compatible with future Agentic AI integration (advisory_only=True).
"""

import hashlib
import json
import math
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.schemas.ml import (
    AdvisoryAction,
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
from backend.app.services.ml_trainers.common import verify_and_load_pipeline
from backend.app.services.ml_trainers.forecasting import _extract_calendar_features

DEFAULT_HEURISTIC_MODELS = {
    "CUSTOMER_SEGMENTATION": ("MDL_SEG_HEURISTIC_V1", "Rule-Based RFM Threshold Clustering"),
    "SALES_FORECAST": ("MDL_FC_HEURISTIC_V1", "Rolling 60-Day Moving Average Heuristic"),
    "PURCHASE_PROPENSITY": ("MDL_PROP_HEURISTIC_V1", "Additive RFM Propensity & Churn Heuristic"),
    "PRODUCT_RECOMMENDATION": ("MDL_REC_HEURISTIC_V1", "Co-Purchase Affinity + Velocity Heuristic"),
}


_ARTIFACT_CACHE: Dict[Tuple[str, str], Tuple[Dict[str, Any], Any]] = {}


async def _resolve_active_model(
    db: AsyncSession, tenant_id: str, model_name: str
) -> Tuple[str, str, bool, Optional[Dict[str, Any]], Optional[Any], Dict[str, Any]]:
    """Resolves active model from ml_model_registry and safely verifies/loads JSON + .joblib artifacts."""
    default_id, default_algo = DEFAULT_HEURISTIC_MODELS[model_name]
    try:
        res = await db.execute(
            text(
                """
                SELECT model_version_id, algorithm, is_heuristic, artifact_relative_path,
                       artifact_sha256, evaluation_metrics_json, training_dataset_upload_id, training_fencing_token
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
        return default_id, default_algo, True, None, None, {}

    model_version_id = row["model_version_id"]
    algorithm = row["algorithm"]
    is_heuristic = bool(row["is_heuristic"])
    eval_metrics = parse_json_field(row.get("evaluation_metrics_json"), {})
    artifact_data: Optional[Dict[str, Any]] = None
    trusted_pipe: Optional[Any] = None

    if not is_heuristic and row["artifact_relative_path"]:
        base_dir = settings.MODEL_ARTIFACT_DIR.resolve()
        full_path = (base_dir / row["artifact_relative_path"]).resolve()
        if base_dir in full_path.parents and full_path.exists():
            try:
                raw_bytes = full_path.read_bytes()
                expected_sha = row.get("artifact_sha256")
                actual_sha = hashlib.sha256(raw_bytes).hexdigest().lower()
                if not expected_sha or actual_sha == str(expected_sha).lower():
                    cache_key = (str(full_path), actual_sha)
                    if cache_key in _ARTIFACT_CACHE:
                        artifact_data, trusted_pipe = _ARTIFACT_CACHE[cache_key]
                    else:
                        artifact_data = json.loads(raw_bytes.decode("utf-8"))
                        trusted_pipe = verify_and_load_pipeline(full_path, artifact_data)
                        if len(_ARTIFACT_CACHE) > 32:
                            _ARTIFACT_CACHE.clear()
                        _ARTIFACT_CACHE[cache_key] = (artifact_data, trusted_pipe)
            except Exception:
                artifact_data = None
                trusted_pipe = None

    return model_version_id, algorithm, is_heuristic, artifact_data, trusted_pipe, eval_metrics or {}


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
) -> Tuple[Optional[str], Optional[str], Optional[int]]:
    """Logs prediction metadata and model version provenance into ml_prediction_history."""
    upload_id, fencing_token = await _get_active_dataset_lineage(db, tenant_id)
    if not hasattr(db, "commit"):
        return None, upload_id, fencing_token

    prediction_id = f"PRD_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8].upper()}"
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
            db,
            tenant_id,
            actor,
            user_role,
            action_type="ML_PREDICTION",
            resource_type=prediction_type,
            resource_id=prediction_id,
            details={"model_version_id": model_version_id, **output_summary},
        )
        await db.commit()
        try:
            await db.execute(text("CALL sp_set_app_tenant_context(:tid)"), {"tid": tenant_id})
        except Exception:
            pass
        return prediction_id, upload_id, fencing_token
    except Exception:
        try:
            await db.rollback()
            await db.execute(text("CALL sp_set_app_tenant_context(:tid)"), {"tid": tenant_id})
        except Exception:
            pass
        return None, upload_id, fencing_token


def _compact_eval_summary(eval_metrics: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not eval_metrics:
        return None
    keep_keys = (
        "holdout_mae", "holdout_rmse", "holdout_wape_pct", "holdout_mase",
        "silhouette_score", "davies_bouldin_index", "bootstrap_ari_stability",
        "holdout_roc_auc", "holdout_pr_auc", "holdout_brier_score",
        "evaluation_mode", "mean_top5_cosine_sim", "catalog_coverage_pct",
        "precision_at_5", "recall_at_5", "ndcg_at_5",
    )
    compact = {k: eval_metrics[k] for k in keep_keys if k in eval_metrics}
    return compact or None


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
            db,
            tenant_id,
            user_id,
            user_role,
            action_type="ML_MODEL_ACTIVATE",
            resource_type="ML_MODEL",
            resource_id=model_version_id,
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
        model_version_id, algo, is_heuristic, artifact, pipe_bundle, eval_metrics = await _resolve_active_model(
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

        ts_now = datetime.now(timezone.utc).isoformat()
        if not rows:
            return CustomerSegmentationResponse(
                model_name="CUSTOMER_SEGMENTATION",
                summary=SegmentationSummary(total_customers_segmented=0, segment_counts={}),
                items=[],
                model_version_id=model_version_id,
                model_algorithm=algo,
                is_heuristic=is_heuristic,
                prediction_timestamp=ts_now,
            )

        items: List[CustomerSegmentItem] = []
        counts: dict[str, int] = {}
        action_map = {
            "Champions": "Offer exclusive VIP early access and loyalty rewards.",
            "Loyal Customers": "Upsell complementary catalog categories.",
            "Potential Loyalists": "Trigger second-order discount coupon within 14 days.",
            "At Risk": "Deploy personalized win-back email campaign with special incentives.",
            "Lost": "Move to low-frequency seasonal newsletter list.",
            "Hibernating": "Re-engage with popular seasonal top sellers.",
        }
        anchor_date = datetime(2011, 12, 10)
        if artifact and artifact.get("anchor_date"):
            try:
                anchor_date = datetime.strptime(str(artifact["anchor_date"])[:10], "%Y-%m-%d")
            except Exception:
                pass

        for r in rows:
            first_dt = r.get("first_purchase_date") or r["last_purchase_date"]
            last_dt = r["last_purchase_date"]
            if isinstance(first_dt, str):
                first_dt = datetime.strptime(first_dt[:10], "%Y-%m-%d")
            elif not isinstance(first_dt, datetime):
                first_dt = anchor_date
            if isinstance(last_dt, str):
                last_dt = datetime.strptime(last_dt[:10], "%Y-%m-%d")
            elif not isinstance(last_dt, datetime):
                last_dt = anchor_date

            recency_days = max((anchor_date - last_dt).days, 0)
            tenure_days = max((last_dt - first_dt).days, 0)
            orders = int(r["total_orders"])
            net_val = float(r["net_monetary_value"])
            ret_rate = min(max(float(r["return_rate_pct"]), 0.0), 100.0)
            cluster_conf: Optional[float] = None

            if artifact and artifact.get("model_type") == "sklearn_segmentation_v2" and isinstance(pipe_bundle, dict):
                scaler_pipe = pipe_bundle["scaler_pipe"]
                centroids = np.array(pipe_bundle["centroids"], dtype=np.float64)
                signed_log_mon = float(np.sign(net_val) * math.log1p(abs(net_val)))
                neg_flag = 1.0 if net_val < 0.0 else 0.0
                feat_vec = np.array([[float(recency_days), float(tenure_days), math.log1p(max(orders, 0)), signed_log_mon, ret_rate, neg_flag]])
                scaled = scaler_pipe.transform(feat_vec)
                cmodel = pipe_bundle.get("cluster_model")
                if cmodel is not None and hasattr(cmodel, "predict_proba"):
                    probs = cmodel.predict_proba(scaled)[0]
                    cluster_idx = int(np.argmax(probs))
                    cluster_conf = round(float(probs[cluster_idx]), 3)
                else:
                    dists = np.linalg.norm(centroids - scaled[0], axis=1)
                    cluster_idx = int(np.argmin(dists))
                    inv = np.exp(-dists)
                    cluster_conf = round(float(inv[cluster_idx] / np.sum(inv)), 3)
                label = pipe_bundle["cluster_label_map"].get(str(cluster_idx), "Hibernating")
                action = action_map.get(label, "Target with lifecycle retention offer.")
            elif artifact and artifact.get("model_type") == "kmeans_rfm_v1":
                vec = np.array([float(recency_days), math.log1p(max(orders, 0)), math.log1p(max(net_val, 0.0))])
                scaled = (vec - np.array(artifact["mean"])) / np.array(artifact["std"])
                cluster_idx = int(np.argmin(np.linalg.norm(np.array(artifact["centroids"]) - scaled, axis=1)))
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
                action = action_map.get(label, "Target with lifecycle retention offer.")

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
                    cluster_confidence=cluster_conf,
                )
            )

        latency_ms = (time.perf_counter() - t0) * 1000.0
        pred_id, upload_id, fencing_token = await _persist_prediction(
            db,
            tenant_id,
            model_version_id,
            user_id,
            user_role,
            "SEGMENTATION",
            {"limit": limit},
            {"total_segmented": len(items), "segment_counts": counts},
            latency_ms,
        )

        top_seg = max(counts.items(), key=lambda kv: kv[1])[0] if counts else "N/A"
        insights = [
            f"Segmented {len(items)} registered customers across {len(counts)} behavioral tiers (largest tier: {top_seg}).",
            f"Active clustering algorithm: {algo}.",
        ]
        actions = [
            AdvisoryAction(
                action_code="SEGMENT_CAMPAIGN_ADVISORY",
                title="Review Tiered CRM Retention Audiences",
                rationale=f"At Risk ({counts.get('At Risk', 0)}) and Champions ({counts.get('Champions', 0)}) cohorts identified for targeted advisory outreach.",
                priority="MEDIUM",
                advisory_only=True,
            )
        ]

        return CustomerSegmentationResponse(
            model_name="CUSTOMER_SEGMENTATION",
            summary=SegmentationSummary(total_customers_segmented=len(items), segment_counts=counts),
            items=items,
            model_version_id=model_version_id,
            model_algorithm=algo,
            is_heuristic=is_heuristic,
            prediction_id=pred_id,
            prediction_timestamp=ts_now,
            dataset_upload_id=upload_id,
            dataset_fencing_token=fencing_token,
            confidence_score=eval_metrics.get("bootstrap_ari_stability"),
            confidence_note=(
                f"Unsupervised bootstrap ARI stability={eval_metrics['bootstrap_ari_stability']}"
                if "bootstrap_ari_stability" in eval_metrics
                else "Rule-calibrated heuristic threshold segmentation (non-probabilistic)."
            ),
            model_limitations=artifact.get("limitations", ["Preliminary rule-based segmentation baseline; no trained cluster model active."]) if artifact else ["Preliminary rule-based segmentation baseline; no trained cluster model active."],
            explainable_insights=insights,
            suggested_actions=actions,
            evaluation_summary=_compact_eval_summary(eval_metrics),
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

        model_version_id, algo, is_heuristic, artifact, pipe_obj, eval_metrics = await _resolve_active_model(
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
        ts_now = datetime.now(timezone.utc).isoformat()

        if artifact and artifact.get("model_type") == "sklearn_forecast_v2" and pipe_obj is not None:
            resid_std = float(artifact["residual_std"])
            total_len = int(artifact["total_series_len"])
            start_date = datetime.strptime(artifact["last_date"], "%Y-%m-%d")
            open_medians = {int(k): float(v) for k, v in artifact.get("open_day_medians", {}).items()}
            closed_wds = set(int(w) for w in artifact.get("closed_weekdays", []))
            cal_map: Dict[datetime, float] = {
                datetime.strptime(k, "%Y-%m-%d"): float(v)
                for k, v in artifact.get("tail_calendar_revenues", {}).items()
            }
            open_hist = list(artifact.get("tail_open_revenues", []))
            margin = round(1.96 * resid_std, 2)

            day_offset = 0
            while len(forecast_points) < horizon_days and day_offset < horizon_days * 2:
                day_offset += 1
                f_date = start_date + timedelta(days=day_offset)
                if f_date.weekday() in closed_wds:
                    continue
                feat = _extract_calendar_features(
                    f_date, cal_map, open_hist, day_index=total_len + len(forecast_points), total_len=total_len, open_day_medians=open_medians
                )
                pred = max(round(float(pipe_obj.predict(feat.reshape(1, -1))[0]), 2), 0.0)
                cal_map[f_date] = pred
                open_hist.append(pred)
                forecast_points.append(
                    ForecastPoint(
                        forecast_date=f_date.strftime("%Y-%m-%d"),
                        predicted_revenue=pred,
                        lower_bound=max(round(pred - margin, 2), 0.0),
                        upper_bound=round(pred + margin, 2),
                        confidence_interval=0.95,
                    )
                )
            first_w = sum(p.predicted_revenue for p in forecast_points[:7]) / max(1, min(7, len(forecast_points)))
            last_w = sum(p.predicted_revenue for p in forecast_points[-7:]) / max(1, min(7, len(forecast_points)))
            growth_rate = (last_w - first_w) / first_w if first_w > 0 else 0.0

        elif artifact and artifact.get("model_type") == "ridge_lag_forecast_v1":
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
        pred_id, upload_id, fencing_token = await _persist_prediction(
            db,
            tenant_id,
            model_version_id,
            user_id,
            user_role,
            "FORECAST",
            {"horizon_days": horizon_days},
            {"baseline_daily_avg": round(daily_avg, 2), "trend": trend, "points": len(forecast_points)},
            latency_ms,
        )

        projected_total = round(sum(p.predicted_revenue for p in forecast_points), 2)
        insights = [
            f"Projected {horizon_days}-day cumulative revenue: £{projected_total:,.2f} (trend: {trend}).",
            f"Historical 60-day baseline average: £{daily_avg:,.2f}/trading day.",
        ]
        actions = [
            AdvisoryAction(
                action_code="FORECAST_WORKING_CAPITAL_REVIEW" if trend == "GROWTH" else "FORECAST_DEMAND_MONITOR",
                title="Advisory Inventory & Cashflow Planning",
                rationale=f"Projected trend is {trend} across {horizon_days} trading days with 95% empirical intervals.",
                priority="HIGH" if trend != "STABLE" else "MEDIUM",
                advisory_only=True,
            )
        ]

        return SalesForecastResponse(
            model_name="SALES_FORECAST",
            tenant_id=tenant_id,
            forecast_horizon_days=horizon_days,
            historical_baseline_daily_avg=round(daily_avg, 2),
            trend_direction=trend,
            forecast_points=forecast_points,
            model_version_id=model_version_id,
            model_algorithm=algo,
            is_heuristic=is_heuristic,
            prediction_id=pred_id,
            prediction_timestamp=ts_now,
            dataset_upload_id=upload_id,
            dataset_fencing_token=fencing_token,
            confidence_score=0.95 if not is_heuristic else None,
            confidence_note=(
                f"95% prediction interval computed from training residual std; holdout WAPE={eval_metrics['holdout_wape_pct']}%"
                if "holdout_wape_pct" in eval_metrics
                else "95% +/-15% heuristic band (preliminary rolling average baseline)."
            ),
            model_limitations=artifact.get("limitations", ["Preliminary statistical moving-average heuristic; multi-year seasonality unavailable."]) if artifact else ["Preliminary statistical moving-average heuristic."],
            explainable_insights=insights,
            suggested_actions=actions,
            evaluation_summary=_compact_eval_summary(eval_metrics),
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
        model_version_id, algo, is_heuristic, artifact, pipe_obj, eval_metrics = await _resolve_active_model(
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
        first_dt = r.get("first_purchase_date") or r["last_purchase_date"]
        last_dt = r["last_purchase_date"]
        if isinstance(first_dt, str):
            first_dt = datetime.strptime(first_dt[:10], "%Y-%m-%d")
        elif not isinstance(first_dt, datetime):
            first_dt = anchor_date
        if isinstance(last_dt, str):
            last_dt = datetime.strptime(last_dt[:10], "%Y-%m-%d")
        elif not isinstance(last_dt, datetime):
            last_dt = anchor_date

        recency_days = max((anchor_date - last_dt).days, 0)
        tenure_days = max((last_dt - first_dt).days, 0)
        orders = int(r["total_orders"])
        net_val = float(r["net_monetary_value"])
        ret_rate = min(max(float(r["return_rate_pct"]), 0.0), 100.0)
        aov_est = max(net_val / max(orders, 1), 0.0)
        ts_now = datetime.now(timezone.utc).isoformat()

        drivers: List[str] = []
        if artifact and artifact.get("model_type") == "sklearn_temporal_propensity_v2" and pipe_obj is not None:
            feat = np.array([[
                float(recency_days),
                float(tenure_days),
                math.log1p(max(orders, 0)),
                float(np.sign(net_val) * math.log1p(abs(net_val))),
                math.log1p(aov_est),
                ret_rate,
                1.0 if recency_days <= 30 else 0.0,
                float(min(orders, 2)) if recency_days <= 60 else 0.0,
            ]])
            propensity = round(max(min(float(pipe_obj.predict_proba(feat)[0, 1]), 0.99), 0.01), 4)
            drivers.append(f"Calibrated temporal 30-day repeat propensity ({propensity * 100:.1f}%)")
            drivers.append(f"Recency since last order: {recency_days} days; Tenure: {tenure_days} days")
        elif artifact and artifact.get("model_type") == "logistic_propensity_v1":
            w = np.array(artifact["weights"], dtype=np.float64)
            x_mean = np.array(artifact["x_mean"], dtype=np.float64)
            x_std = np.array(artifact["x_std"], dtype=np.float64)
            raw_x = np.array([float(recency_days), math.log1p(max(net_val, 0.0)), ret_rate], dtype=np.float64)
            x_s = np.r_[1.0, (raw_x - x_mean) / x_std]
            z = float(np.clip(x_s @ w, -30.0, 30.0))
            propensity = max(min(round(1.0 / (1.0 + math.exp(-z)), 4), 0.99), 0.01)
            drivers.append(f"Logistic score driver: recency={recency_days}d, net_spend=£{net_val:,.2f}")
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

        expected_val = round(max(aov_est * propensity, 0.0), 2)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        pred_id, upload_id, fencing_token = await _persist_prediction(
            db,
            tenant_id,
            model_version_id,
            user_id,
            user_role,
            "PURCHASE_PREDICTION",
            {"customer_id": customer_id},
            {"propensity": propensity, "churn_risk": churn_risk, "risk_tier": risk_tier},
            latency_ms,
        )

        actions = [
            AdvisoryAction(
                action_code="INACTIVITY_WINBACK_REVIEW" if risk_tier == "HIGH" else "STANDARD_NURTURE_CADENCE",
                title="Advisory Retention Action" if risk_tier != "LOW" else "Advisory Loyalty Appreciation",
                rationale=f"30-day inactivity risk score is {churn_risk:.2f} ({risk_tier}) with expected 30d order value £{expected_val:,.2f}.",
                priority="HIGH" if risk_tier == "HIGH" else "LOW",
                target_entity=f"customer:{customer_id}",
                advisory_only=True,
            )
        ]

        return PurchasePredictionResponse(
            model_name="PURCHASE_PROPENSITY",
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
            prediction_timestamp=ts_now,
            dataset_upload_id=upload_id,
            dataset_fencing_token=fencing_token,
            confidence_score=eval_metrics.get("holdout_roc_auc"),
            confidence_note=(
                f"Calibrated probability (ROC-AUC={eval_metrics['holdout_roc_auc']}, Brier={eval_metrics.get('holdout_brier_score')})"
                if "holdout_roc_auc" in eval_metrics
                else "Rule-calibrated heuristic score (measures relative RFM activity, NOT calibrated future purchase probability)."
            ),
            model_limitations=artifact.get("limitations", ["Preliminary deterministic heuristic scoring; temporal 30-day window model not yet active."]) if artifact else ["Preliminary deterministic heuristic scoring; distinguishes inactivity risk heuristics from confirmed churn."],
            explainable_insights=drivers,
            suggested_actions=actions,
            evaluation_summary=_compact_eval_summary(eval_metrics),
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
        model_version_id, algo, is_heuristic, artifact, pipe_bundle, eval_metrics = await _resolve_active_model(
            db, tenant_id, "PRODUCT_RECOMMENDATION"
        )
        recommendations: List[RecommendedProduct] = []
        ts_now = datetime.now(timezone.utc).isoformat()

        # Priority 1: Use precomputed Content-Hybrid / Basket-Verified similarity artifact
        if artifact and artifact.get("model_type") == "content_hybrid_recommender_v2":
            neighbors_map = (pipe_bundle or {}).get("top_neighbors") or artifact.get("top_neighbors", {})
            basis_tag = "ITEM_BASKET_CF" if artifact.get("basket_level_eval_available") else "CONTENT_SIMILARITY_HYBRID"
            if stock_code:
                for nb in neighbors_map.get(stock_code, []):
                    if nb["stock_code"] != stock_code and len(recommendations) < top_n:
                        recommendations.append(
                            RecommendedProduct(
                                stock_code=nb["stock_code"],
                                description=nb.get("description"),
                                affinity_score=float(nb["score"]),
                                recommendation_basis=basis_tag,
                            )
                        )
            elif customer_id is not None:
                try:
                    c_res = await db.execute(
                        text(
                            """
                            SELECT stock_code, MAX(sales_date) AS last_dt
                            FROM v_gold_ml_invoice_baskets
                            WHERE customer_id = :cid
                            GROUP BY stock_code
                            ORDER BY last_dt DESC
                            LIMIT 10;
                            """
                        ),
                        {"cid": customer_id},
                    )
                    purchased = [str(r["stock_code"]) for r in c_res.mappings().all()]
                    purchased_set = set(purchased)
                    agg: Dict[str, Tuple[float, Optional[str]]] = {}
                    for sc in purchased:
                        for nb in neighbors_map.get(sc, []):
                            cand = nb["stock_code"]
                            if cand not in purchased_set:
                                prev_s = agg.get(cand, (0.0, nb.get("description")))[0]
                                agg[cand] = (max(prev_s, float(nb["score"])), nb.get("description"))
                    for cand_code, (sc_val, desc_val) in sorted(agg.items(), key=lambda kv: kv[1][0], reverse=True)[:top_n]:
                        recommendations.append(
                            RecommendedProduct(
                                stock_code=cand_code,
                                description=desc_val,
                                affinity_score=round(sc_val, 4),
                                recommendation_basis=basis_tag,
                            )
                        )
                except Exception:
                    pass

        # Priority 2: Bounded SQL co-purchase lookup when heuristic/affinity baseline is active
        if len(recommendations) < top_n and stock_code and not (artifact and artifact.get("model_type") == "content_hybrid_recommender_v2"):
            affinity_query = text(
                """
                SELECT /*+ MAX_EXECUTION_TIME(600) */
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

            if artifact and artifact.get("model_type") in ("catalog_velocity_ranker_v1", "content_hybrid_recommender_v2"):
                ranked_source = (pipe_bundle or {}).get("ranked_items") or artifact.get("ranked_items", [])
                for item in ranked_source:
                    code = item["stock_code"]
                    if code not in exclude_codes and len(recommendations) < top_n:
                        recommendations.append(
                            RecommendedProduct(
                                stock_code=code,
                                description=item.get("description"),
                                affinity_score=float(item["score"]),
                                recommendation_basis="TOP_SELLER_VELOCITY",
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

        pred_id, upload_id, fencing_token = await _persist_prediction(
            db,
            tenant_id,
            model_version_id,
            user_id,
            user_role,
            "RECOMMENDATIONS",
            {"stock_code": query_stock, "customer_id": query_cust, "top_n": top_n},
            {"returned_count": len(recommendations), "top_codes": [r.stock_code for r in recommendations]},
            latency_ms,
        )

        actions = [
            AdvisoryAction(
                action_code="MERCHANDISING_BUNDLE_ADVISORY",
                title="Advisory Cross-Sell Placement",
                rationale=f"Suggested {len(recommendations)} candidate SKUs via {algo}.",
                priority="LOW",
                target_entity=f"sku:{query_stock or 'CATALOG'}",
                advisory_only=True,
            )
        ]

        return ProductRecommendationResponse(
            model_name="PRODUCT_RECOMMENDATION",
            tenant_id=tenant_id,
            query_stock_code=query_stock,
            query_customer_id=query_cust,
            recommendations=recommendations,
            total_recommendations=len(recommendations),
            model_version_id=model_version_id,
            model_algorithm=algo,
            is_heuristic=is_heuristic,
            prediction_id=pred_id,
            prediction_timestamp=ts_now,
            dataset_upload_id=upload_id,
            dataset_fencing_token=fencing_token,
            confidence_score=eval_metrics.get("ndcg_at_5"),
            confidence_note=(
                f"Basket-evaluated NDCG@5={eval_metrics['ndcg_at_5']}"
                if "ndcg_at_5" in eval_metrics
                else "Content similarity + velocity ranking (no basket purchase accuracy probability claimed)."
            ),
            model_limitations=artifact.get("limitations", ["Preliminary co-purchase lookup with 2s timeout + top-seller velocity fallback."]) if artifact else ["Preliminary co-purchase lookup with 2s timeout + top-seller velocity fallback."],
            explainable_insights=[
                f"Returned {len(recommendations)} items sorted by {recommendations[0].recommendation_basis if recommendations else 'N/A'}."
            ],
            suggested_actions=actions,
            evaluation_summary=_compact_eval_summary(eval_metrics),
        )
