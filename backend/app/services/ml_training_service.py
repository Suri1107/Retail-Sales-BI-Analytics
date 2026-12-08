"""Reproducible Machine Learning Model Training & Artifact Storage Service.

Implements leakage-safe training, holdout evaluation, deterministic seeding,
SHA-256 artifact integrity verification, and storage under storage/models/ (outside Git).
"""

import hashlib
import json
import math
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple
import numpy as np
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.schemas.persistence import MLModelRegistryItem, MLTrainRequest, MLTrainResponse
from backend.app.services.audit_service import parse_json_field, record_activity


def _model_dir(tenant_id: str, model_name: str, version_tag: str) -> tuple[Path, Path]:
    safe_tenant = re.sub(r"[^A-Za-z0-9_-]", "_", tenant_id)
    safe_ver = re.sub(r"[^A-Za-z0-9._-]", "_", version_tag)
    rel = Path(safe_tenant) / model_name / safe_ver / "model_artifact.json"
    base_dir = settings.MODEL_ARTIFACT_DIR.resolve()
    target = (base_dir / rel).resolve()
    if base_dir not in target.parents:
        raise ValueError("Model artifact path escapes storage root.")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target, rel


def _save_json_artifact(
    tenant_id: str,
    model_name: str,
    version_tag: str,
    artifact_payload: Dict[str, Any],
    manifest_payload: Dict[str, Any],
) -> tuple[str, str]:
    target, rel = _model_dir(tenant_id, model_name, version_tag)
    raw_bytes = json.dumps(artifact_payload, indent=2, sort_keys=True).encode("utf-8")
    target.write_bytes(raw_bytes)
    sha256 = hashlib.sha256(raw_bytes).hexdigest().lower()

    manifest_path = target.parent / "experiment_manifest.json"
    manifest_payload["artifact_sha256"] = sha256
    manifest_path.write_text(json.dumps(manifest_payload, indent=2, sort_keys=True), encoding="utf-8")
    return rel.as_posix(), sha256


class MLTrainingService:
    @staticmethod
    async def train_and_register(
        db: AsyncSession,
        tenant_id: str,
        user_id: str,
        user_role: str,
        req: MLTrainRequest,
    ) -> MLTrainResponse:
        # Resolve active dataset lineage for reproducibility
        av_res = await db.execute(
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
        av = av_res.mappings().first()
        upload_id = av["active_upload_id"] if av else "UNKNOWN"
        fencing_token = int(av["active_fencing_token"]) if av else 0

        version_tag = req.version_tag or f"v{datetime.now(timezone.utc).strftime('%Y%m%d.%H%M%S')}"
        model_version_id = f"MDL_{req.model_name[:4]}_{uuid.uuid4().hex[:10].upper()}"

        if req.model_name == "CUSTOMER_SEGMENTATION":
            algo, hyperparams, metrics, artifact, notes = await MLTrainingService._train_kmeans_segmentation(
                db, req.n_clusters, req.random_seed
            )
        elif req.model_name == "SALES_FORECAST":
            algo, hyperparams, metrics, artifact, notes = await MLTrainingService._train_ridge_forecast(
                db, req.random_seed
            )
        elif req.model_name == "PURCHASE_PROPENSITY":
            algo, hyperparams, metrics, artifact, notes = await MLTrainingService._train_logistic_propensity(
                db, req.random_seed
            )
        else:
            algo, hyperparams, metrics, artifact, notes = await MLTrainingService._train_product_recommender(
                db
            )

        manifest = {
            "model_version_id": model_version_id,
            "tenant_id": tenant_id,
            "model_name": req.model_name,
            "version_tag": version_tag,
            "algorithm": algo,
            "random_seed": req.random_seed,
            "training_dataset_upload_id": upload_id,
            "training_fencing_token": fencing_token,
            "hyperparameters": hyperparams,
            "evaluation_metrics": metrics,
            "trained_by_user": user_id,
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        rel_path, artifact_sha = _save_json_artifact(
            tenant_id, req.model_name, version_tag, artifact, manifest
        )

        if req.activate:
            await db.execute(
                text(
                    """
                    UPDATE ml_model_registry
                    SET is_active = FALSE,
                        training_status = CASE WHEN training_status = 'ACTIVE' THEN 'ARCHIVED' ELSE training_status END
                    WHERE tenant_id = :tenant_id AND model_name = :model_name AND is_active = TRUE;
                    """
                ),
                {"tenant_id": tenant_id, "model_name": req.model_name},
            )

        status_val = "ACTIVE" if req.activate else "REGISTERED"
        try:
            await db.execute(
                text(
                    """
                    INSERT INTO ml_model_registry (
                        model_version_id, tenant_id, model_name, version_tag, algorithm,
                        is_heuristic, artifact_relative_path, artifact_sha256,
                        training_dataset_upload_id, training_fencing_token,
                        hyperparameters_json, evaluation_metrics_json, training_notes,
                        training_status, is_active, trained_by_user
                    ) VALUES (
                        :model_version_id, :tenant_id, :model_name, :version_tag, :algorithm,
                        FALSE, :artifact_relative_path, :artifact_sha256,
                        :upload_id, :fencing_token,
                        :hyperparams, :metrics, :notes,
                        :status_val, :is_active, :trained_by_user
                    );
                    """
                ),
                {
                    "model_version_id": model_version_id,
                    "tenant_id": tenant_id,
                    "model_name": req.model_name,
                    "version_tag": version_tag,
                    "algorithm": algo,
                    "artifact_relative_path": rel_path,
                    "artifact_sha256": artifact_sha,
                    "upload_id": upload_id,
                    "fencing_token": fencing_token,
                    "hyperparams": json.dumps(hyperparams),
                    "metrics": json.dumps(metrics),
                    "notes": notes,
                    "status_val": status_val,
                    "is_active": req.activate,
                    "trained_by_user": user_id,
                },
            )
            await record_activity(
                db, tenant_id, user_id, user_role,
                action_type="ML_MODEL_TRAIN", resource_type="ML_MODEL", resource_id=model_version_id,
                details={"model_name": req.model_name, "version_tag": version_tag, "metrics": metrics},
            )
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Model version tag '{version_tag}' already exists for {req.model_name}. Use a new version tag.",
            )

        item = MLModelRegistryItem(
            model_version_id=model_version_id,
            tenant_id=tenant_id,
            model_name=req.model_name,
            version_tag=version_tag,
            algorithm=algo,
            is_heuristic=False,
            artifact_relative_path=rel_path,
            artifact_sha256=artifact_sha,
            training_dataset_upload_id=upload_id,
            training_fencing_token=fencing_token,
            hyperparameters_json=hyperparams,
            evaluation_metrics_json=metrics,
            training_notes=notes,
            training_status=status_val,
            is_active=req.activate,
            trained_by_user=user_id,
            trained_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        )
        return MLTrainResponse(
            model=item,
            message=f"Trained and registered {req.model_name} ({version_tag}) with artifact SHA-256 {artifact_sha[:12]}...",
        )

    @staticmethod
    async def _train_kmeans_segmentation(
        db: AsyncSession, n_clusters: int, random_seed: int
    ) -> Tuple[str, Dict[str, Any], Dict[str, Any], Dict[str, Any], str]:
        res = await db.execute(
            text(
                """
                SELECT customer_id, last_purchase_date, total_orders, net_monetary_value, return_rate_pct
                FROM v_gold_customer_rfm_segmentation
                WHERE customer_id IS NOT NULL
                ORDER BY net_monetary_value DESC
                LIMIT 2000;
                """
            )
        )
        rows = res.mappings().all()
        if len(rows) < max(n_clusters, 5):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Insufficient customer RFM rows to train K-Means segmentation model.",
            )

        anchor = datetime(2011, 12, 10)
        feats = []
        for r in rows:
            dt = r["last_purchase_date"]
            if isinstance(dt, str):
                dt = datetime.strptime(dt[:10], "%Y-%m-%d")
            elif not isinstance(dt, datetime):
                dt = anchor
            recency = max((anchor - dt).days, 0)
            orders = max(int(r["total_orders"]), 0)
            monetary = max(float(r["net_monetary_value"]), 0.0)
            feats.append([float(recency), math.log1p(orders), math.log1p(monetary)])

        X = np.array(feats, dtype=np.float64)
        mean = X.mean(axis=0)
        std = np.where(X.std(axis=0) < 1e-6, 1.0, X.std(axis=0))
        Xs = (X - mean) / std

        rng = np.random.default_rng(random_seed)
        init_idx = rng.choice(len(Xs), size=n_clusters, replace=False)
        centroids = Xs[init_idx].copy()

        for _ in range(30):
            dists = np.linalg.norm(Xs[:, None, :] - centroids[None, :, :], axis=2)
            labels = np.argmin(dists, axis=1)
            new_centroids = np.array(
                [Xs[labels == k].mean(axis=0) if np.any(labels == k) else centroids[k] for k in range(n_clusters)]
            )
            if np.allclose(centroids, new_centroids, atol=1e-4):
                centroids = new_centroids
                break
            centroids = new_centroids

        dists = np.linalg.norm(Xs[:, None, :] - centroids[None, :, :], axis=2)
        labels = np.argmin(dists, axis=1)
        inertia = float(np.sum(np.min(dists, axis=1) ** 2))

        # Rank clusters by composite monetary+frequency-recency score -> semantic tier names
        scores = [(k, float(centroids[k, 1] + centroids[k, 2] - centroids[k, 0])) for k in range(n_clusters)]
        scores.sort(key=lambda t: t[1], reverse=True)
        tier_names = ["Champions", "Loyal Customers", "Potential Loyalists", "At Risk", "Hibernating", "Lost", "Dormant", "Occasional"]
        cluster_map = {str(k): tier_names[idx] for idx, (k, _) in enumerate(scores)}

        hyperparams = {"n_clusters": n_clusters, "random_seed": random_seed, "features": ["recency_days", "log1p_orders", "log1p_monetary"]}
        metrics = {"sample_size": len(rows), "inertia_sse": round(inertia, 4), "clusters_fitted": n_clusters}
        artifact = {
            "model_type": "kmeans_rfm_v1",
            "mean": mean.tolist(),
            "std": std.tolist(),
            "centroids": centroids.tolist(),
            "cluster_label_map": cluster_map,
        }
        notes = f"Deterministic K-Means RFM model trained on {len(rows)} customers (seed={random_seed})."
        return "Standardized K-Means RFM Clustering (NumPy)", hyperparams, metrics, artifact, notes

    @staticmethod
    async def _train_ridge_forecast(
        db: AsyncSession, random_seed: int
    ) -> Tuple[str, Dict[str, Any], Dict[str, Any], Dict[str, Any], str]:
        res = await db.execute(
            text(
                """
                SELECT sales_date, net_commercial_revenue
                FROM v_gold_executive_daily_sales
                ORDER BY sales_date ASC;
                """
            )
        )
        rows = [r for r in res.mappings().all() if r["net_commercial_revenue"] is not None]
        if len(rows) < 15:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Insufficient daily sales observations (need >= 15) to train forecast model.",
            )

        dates = [datetime.strptime(str(r["sales_date"])[:10], "%Y-%m-%d") for r in rows]
        y_all = np.array([float(r["net_commercial_revenue"]) for r in rows], dtype=np.float64)

        # Build lag-1 + lag-7 + weekday + linear trend features starting at index 7 (strictly chronological)
        X_list, y_list = [], []
        for i in range(7, len(y_all)):
            dow = dates[i].weekday()
            is_sun = 1.0 if dow == 6 else 0.0
            is_fri_sat = 1.0 if dow in (4, 5) else 0.0
            X_list.append([1.0, float(i) / len(y_all), y_all[i - 1], y_all[i - 7], is_sun, is_fri_sat])
            y_list.append(y_all[i])

        X = np.array(X_list, dtype=np.float64)
        y = np.array(y_list, dtype=np.float64)

        # Strict chronological 80/20 split (ZERO future data leakage)
        split_idx = max(int(len(X) * 0.8), 5)
        X_train, X_test = X[:split_idx], X[split_idx:]
        y_train, y_test = y[:split_idx], y[split_idx:]

        # Standardize non-intercept columns using ONLY X_train statistics
        x_mean = X_train[:, 1:].mean(axis=0)
        x_std = np.where(X_train[:, 1:].std(axis=0) < 1e-6, 1.0, X_train[:, 1:].std(axis=0))

        X_tr_s = np.column_stack([np.ones(len(X_train)), (X_train[:, 1:] - x_mean) / x_std])
        l2_reg = 1.0
        eye = np.eye(X_tr_s.shape[1])
        eye[0, 0] = 0.0
        weights = np.linalg.solve(X_tr_s.T @ X_tr_s + l2_reg * eye, X_tr_s.T @ y_train)

        train_preds = X_tr_s @ weights
        resid_std = float(np.std(y_train - train_preds))

        if len(X_test) > 0:
            X_te_s = np.column_stack([np.ones(len(X_test)), (X_test[:, 1:] - x_mean) / x_std])
            test_preds = np.maximum(X_te_s @ weights, 0.0)
            mae = float(np.mean(np.abs(y_test - test_preds)))
            rmse = float(np.sqrt(np.mean((y_test - test_preds) ** 2)))
        else:
            mae, rmse = float(np.mean(np.abs(y_train - train_preds))), resid_std

        hyperparams = {"l2_alpha": l2_reg, "lags": [1, 7], "chronological_split": 0.8, "random_seed": random_seed}
        metrics = {
            "train_observations": len(X_train),
            "holdout_test_observations": len(X_test),
            "holdout_mae": round(mae, 2),
            "holdout_rmse": round(rmse, 2),
            "residual_std": round(resid_std, 2),
        }
        artifact = {
            "model_type": "ridge_lag_forecast_v1",
            "weights": weights.tolist(),
            "x_mean": x_mean.tolist(),
            "x_std": x_std.tolist(),
            "residual_std": resid_std,
            "total_series_len": len(y_all),
            "tail_7_revenues": [float(v) for v in y_all[-7:]],
            "last_date": str(rows[-1]["sales_date"])[:10],
        }
        notes = f"Chronological 80/20 Ridge lag-forecast trained on {len(X_train)} days, evaluated on {len(X_test)} holdout days (no future leakage)."
        return "Ridge Autoregressive Time-Series Regression (NumPy)", hyperparams, metrics, artifact, notes

    @staticmethod
    async def _train_logistic_propensity(
        db: AsyncSession, random_seed: int
    ) -> Tuple[str, Dict[str, Any], Dict[str, Any], Dict[str, Any], str]:
        res = await db.execute(
            text(
                """
                SELECT customer_id, last_purchase_date, total_orders, net_monetary_value, return_rate_pct
                FROM v_gold_customer_rfm_segmentation
                WHERE customer_id IS NOT NULL
                LIMIT 3000;
                """
            )
        )
        rows = res.mappings().all()
        if len(rows) < 20:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Insufficient customer records to train logistic propensity model.",
            )

        anchor = datetime(2011, 12, 10)
        X_raw, y_raw = [], []
        for r in rows:
            dt = r["last_purchase_date"]
            if isinstance(dt, str):
                dt = datetime.strptime(dt[:10], "%Y-%m-%d")
            elif not isinstance(dt, datetime):
                dt = anchor
            recency = max((anchor - dt).days, 0)
            monetary = max(float(r["net_monetary_value"]), 0.0)
            ret_rate = float(r["return_rate_pct"])
            # Predictors exclude total_orders to avoid direct label leakage against target (total_orders >= 2)
            X_raw.append([float(recency), math.log1p(monetary), ret_rate])
            y_raw.append(1.0 if int(r["total_orders"]) >= 2 else 0.0)

        X = np.array(X_raw, dtype=np.float64)
        y = np.array(y_raw, dtype=np.float64)
        rng = np.random.default_rng(random_seed)
        perm = rng.permutation(len(X))
        split = int(len(X) * 0.8)
        tr_idx, te_idx = perm[:split], perm[split:]

        x_mean = X[tr_idx].mean(axis=0)
        x_std = np.where(X[tr_idx].std(axis=0) < 1e-6, 1.0, X[tr_idx].std(axis=0))
        X_tr = np.column_stack([np.ones(len(tr_idx)), (X[tr_idx] - x_mean) / x_std])
        X_te = np.column_stack([np.ones(len(te_idx)), (X[te_idx] - x_mean) / x_std])
        y_tr, y_te = y[tr_idx], y[te_idx]

        w = np.zeros(X_tr.shape[1], dtype=np.float64)
        lr, l2 = 0.2, 0.01
        for _ in range(300):
            z = np.clip(X_tr @ w, -30, 30)
            p = 1.0 / (1.0 + np.exp(-z))
            grad = (X_tr.T @ (p - y_tr)) / len(y_tr) + l2 * np.r_[0.0, w[1:]]
            w -= lr * grad

        p_te = 1.0 / (1.0 + np.exp(-np.clip(X_te @ w, -30, 30)))
        acc = float(np.mean((p_te >= 0.5) == (y_te >= 0.5)))
        brier = float(np.mean((p_te - y_te) ** 2))

        hyperparams = {"learning_rate": lr, "l2_penalty": l2, "epochs": 300, "random_seed": random_seed}
        metrics = {
            "train_size": len(tr_idx),
            "test_size": len(te_idx),
            "holdout_accuracy": round(acc, 4),
            "holdout_brier_score": round(brier, 4),
        }
        artifact = {
            "model_type": "logistic_propensity_v1",
            "weights": w.tolist(),
            "x_mean": x_mean.tolist(),
            "x_std": x_std.tolist(),
        }
        notes = f"L2 Logistic Regression trained on {len(tr_idx)} customers (excluding order-count target leakage); holdout acc={acc:.3f}."
        return "L2-Regularized Logistic Regression (NumPy)", hyperparams, metrics, artifact, notes

    @staticmethod
    async def _train_product_recommender(
        db: AsyncSession,
    ) -> Tuple[str, Dict[str, Any], Dict[str, Any], Dict[str, Any], str]:
        res_v = await db.execute(
            text(
                """
                SELECT stock_code, description, net_revenue, orders_count
                FROM v_gold_product_performance
                ORDER BY net_revenue DESC
                LIMIT 100;
                """
            )
        )
        v_rows = res_v.mappings().all()
        if not v_rows:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No product performance records found to build recommender artifact.",
            )
        max_rev = max(float(r["net_revenue"]) for r in v_rows) or 1.0
        top_items = [
            {
                "stock_code": r["stock_code"],
                "description": r["description"],
                "score": round(min(max(float(r["net_revenue"]) / max_rev, 0.1), 0.99), 4),
                "orders_count": int(r["orders_count"]),
            }
            for r in v_rows
        ]
        hyperparams = {"catalog_top_k": 100, "scoring": "normalized_net_revenue_velocity"}
        metrics = {"catalog_items_indexed": len(top_items), "top_sku_orders": top_items[0]["orders_count"]}
        artifact = {"model_type": "catalog_velocity_ranker_v1", "ranked_items": top_items}
        notes = f"Versioned SKU popularity & revenue ranker trained across top {len(top_items)} commercial SKUs."
        return "Normalized SKU Revenue & Velocity Ranker", hyperparams, metrics, artifact, notes
