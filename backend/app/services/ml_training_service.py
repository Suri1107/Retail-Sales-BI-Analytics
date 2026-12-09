"""Reproducible Machine Learning Model Training & Artifact Registry Service.

Delegates model-specific benchmarking, leakage checks, evaluation, and chart export to:
- ml_trainers/forecasting.py
- ml_trainers/segmentation.py
- ml_trainers/propensity.py
- ml_trainers/recommendation.py

Preserves tenant isolation, Bronze/Silver immutability, SHA-256 artifact integrity,
and registers trained candidates WITHOUT auto-activating unless explicitly requested.
"""

import json
import time
import uuid
from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.schemas.persistence import MLModelRegistryItem, MLTrainRequest, MLTrainResponse
from backend.app.services.audit_service import parse_json_field, record_activity
from backend.app.services.ml_trainers.common import save_trained_artifacts
from backend.app.services.ml_trainers.forecasting import train_sales_forecast_suite
from backend.app.services.ml_trainers.propensity import train_purchase_propensity_suite
from backend.app.services.ml_trainers.recommendation import train_product_recommendation_suite
from backend.app.services.ml_trainers.segmentation import train_customer_segmentation_suite


class MLTrainingService:
    @staticmethod
    async def train_and_register(
        db: AsyncSession,
        tenant_id: str,
        user_id: str,
        user_role: str,
        req: MLTrainRequest,
    ) -> MLTrainResponse:
        t0 = time.perf_counter()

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
            algo, hyperparams, metrics, artifact, pipe_obj, notes = await train_customer_segmentation_suite(
                db, tenant_id, version_tag, req.n_clusters, req.random_seed, req.candidate_algorithm
            )
        elif req.model_name == "SALES_FORECAST":
            algo, hyperparams, metrics, artifact, pipe_obj, notes = await train_sales_forecast_suite(
                db, tenant_id, version_tag, req.random_seed, req.candidate_algorithm
            )
        elif req.model_name == "PURCHASE_PROPENSITY":
            algo, hyperparams, metrics, artifact, pipe_obj, notes = await train_purchase_propensity_suite(
                db, tenant_id, version_tag, req.random_seed, req.candidate_algorithm
            )
        else:
            algo, hyperparams, metrics, artifact, pipe_obj, notes = await train_product_recommendation_suite(
                db, tenant_id, version_tag, req.random_seed, req.candidate_algorithm
            )

        duration_sec = round(time.perf_counter() - t0, 2)
        metrics["training_duration_sec"] = duration_sec

        manifest = {
            "model_version_id": model_version_id,
            "tenant_id": tenant_id,
            "model_name": req.model_name,
            "version_tag": version_tag,
            "algorithm": algo,
            "random_seed": req.random_seed,
            "training_dataset_upload_id": upload_id,
            "training_fencing_token": fencing_token,
            "training_duration_sec": duration_sec,
            "hyperparameters": hyperparams,
            "evaluation_metrics": metrics,
            "limitations": artifact.get("limitations", []),
            "trained_by_user": user_id,
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        rel_path, artifact_sha = save_trained_artifacts(
            tenant_id, req.model_name, version_tag, artifact, manifest, pipeline_obj=pipe_obj
        )

        # Preserve currently active models unless explicit activation was approved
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
                    "hyperparams": json.dumps(hyperparams, default=str),
                    "metrics": json.dumps(metrics, default=str),
                    "notes": notes,
                    "status_val": status_val,
                    "is_active": req.activate,
                    "trained_by_user": user_id,
                },
            )
            await record_activity(
                db,
                tenant_id,
                user_id,
                user_role,
                action_type="ML_MODEL_TRAIN",
                resource_type="ML_MODEL",
                resource_id=model_version_id,
                details={
                    "model_name": req.model_name,
                    "version_tag": version_tag,
                    "activated": req.activate,
                    "duration_sec": duration_sec,
                },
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
            message=f"Trained and registered {req.model_name} ({version_tag}) [status={status_val}, SHA-256={artifact_sha[:12]}...].",
        )
