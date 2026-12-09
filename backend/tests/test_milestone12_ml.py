"""Milestone 12 — ML Training, Leakage Prevention, Artifact Integrity & Agentic Schema Tests."""

from pathlib import Path
from fastapi import HTTPException
import joblib
import pytest

from backend.app.core.config import settings
from backend.app.schemas.persistence import MLTrainRequest
from backend.app.services.ml_service import MLService
from backend.app.services.ml_trainers.common import save_trained_artifacts, verify_and_load_pipeline
from backend.app.services.ml_training_service import MLTrainingService
from backend.tests.test_milestone11_persistence import MockPersistenceDB


def test_migration_008_views_and_rollback_safety():
    root = Path(__file__).resolve().parents[2]
    mig = (root / "sql" / "migrations" / "008_create_ml_temporal_views.sql").read_text(encoding="utf-8")
    grant = (root / "sql" / "provisioning" / "05_grant_ml_temporal_views.sql").read_text(encoding="utf-8")
    rb = (root / "sql" / "rollback" / "008_drop_ml_temporal_views.sql").read_text(encoding="utf-8")
    combined = (mig + "\n" + grant + "\n" + rb).lower()

    assert "surajdb" not in combined
    assert "v_gold_ml_customer_daily_activity" in mig and "v_gold_ml_customer_daily_activity" in rb
    assert "v_gold_ml_invoice_baskets" in mig and "v_gold_ml_invoice_baskets" in rb
    assert "fn_get_effective_tenant()" in mig
    assert "sql security definer" in mig.lower()
    assert "drop table" not in combined
    assert "delete from" not in combined


def test_ml_train_request_defaults_to_non_auto_activation():
    req = MLTrainRequest(model_name="SALES_FORECAST")
    assert req.activate is False


def test_trusted_pipeline_sha256_tamper_detection(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "STORAGE_ROOT", tmp_path)
    artifact = {"model_type": "test"}
    manifest = {"model_name": "SALES_FORECAST"}
    rel, _ = save_trained_artifacts("DEFAULT", "SALES_FORECAST", "v_tamper", artifact, manifest, pipeline_obj={"w": [1, 2]})

    json_path = settings.MODEL_ARTIFACT_DIR / rel
    loaded = verify_and_load_pipeline(json_path, artifact)
    assert loaded == {"w": [1, 2]}

    # Tamper with model_pipeline.joblib -> checksum check MUST block deserialization
    pipe_path = json_path.parent / "model_pipeline.joblib"
    joblib.dump({"w": [999]}, pipe_path)
    with pytest.raises(ValueError, match="integrity check failed"):
        verify_and_load_pipeline(json_path, artifact)


@pytest.mark.asyncio
async def test_propensity_refuses_to_fake_temporal_prediction_without_temporal_view(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "STORAGE_ROOT", tmp_path)

    def responder(sql, params):
        if "FROM tenant_dataset_active_version" in sql:
            return [{"active_upload_id": "UPL_1", "active_fencing_token": 1}]
        if "SHOW FULL TABLES LIKE 'v_gold_ml_customer_daily_activity'" in sql:
            return []
        return []

    db = MockPersistenceDB(responder)
    with pytest.raises(HTTPException) as exc:
        await MLTrainingService.train_and_register(
            db, "DEFAULT", "usr_admin", "ADMIN", MLTrainRequest(model_name="PURCHASE_PROPENSITY")
        )
    assert exc.value.status_code == 412
    assert "TEMPORAL_SNAPSHOT_VIEW_REQUIRED" in str(exc.value.detail)


@pytest.mark.asyncio
async def test_agentic_ai_metadata_present_on_inference_responses():
    def responder(sql, params):
        if "FROM v_gold_executive_daily_sales" in sql:
            return [{"sales_date": "2011-12-01", "net_commercial_revenue": 28000.0}]
        if "FROM tenant_dataset_active_version" in sql:
            return [{"active_upload_id": "UPL_LEGACY_BRONZE_001", "active_fencing_token": 1}]
        return []

    db = MockPersistenceDB(responder)
    fc = await MLService.get_sales_forecast(db, "TENANT_DEFAULT", horizon_days=7, user_id="usr_1")
    assert fc.model_name == "SALES_FORECAST"
    assert fc.is_heuristic is True
    assert fc.prediction_timestamp is not None
    assert fc.dataset_upload_id == "UPL_LEGACY_BRONZE_001"
    assert len(fc.model_limitations) >= 1
    assert len(fc.suggested_actions) >= 1
    assert all(a.advisory_only is True for a in fc.suggested_actions)
