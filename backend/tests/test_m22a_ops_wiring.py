"""Milestone 22A — Unit tests for live action tracking, quotas, auto-alerts, and schema_json fix."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
import warnings

from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from backend.app.api.deps import get_current_active_user, get_tenant_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app
from backend.app.schemas.admin_user360 import AdminDatasetOutputSnapshotResponse
from backend.app.schemas.dataset import DatasetProcessResponse
from backend.app.services.admin_ops_service import enforce_workspace_quota, record_user_action


def _mock_first_row(row):
    res = MagicMock()
    mapping = MagicMock()
    mapping.first.return_value = row
    res.mappings.return_value = mapping
    return res


def test_schema_json_warning_silenced_and_key_preserved():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        model = AdminDatasetOutputSnapshotResponse(
            snapshot_id="SNP_1",
            user_id="USR_1",
            tenant_id="TENANT_DEFAULT",
            dataset_version_id="D:U:1",
            filename="sales.csv",
            file_format="CSV",
            captured_at="2026-12-27 10:00:00",
            schema_json=[{"column": "invoice_no", "type": "VARCHAR(64)"}],
        )
        dumped = model.model_dump(by_alias=True)

    shadow_warnings = [w for w in caught if "schema_json" in str(w.message)]
    assert len(shadow_warnings) == 0
    assert dumped["schema_json"] == [{"column": "invoice_no", "type": "VARCHAR(64)"}]


@pytest.mark.asyncio
async def test_suspended_user_blocked_403_on_quota_check():
    db = AsyncMock()
    db.execute.return_value = _mock_first_row(
        {
            "user_id": "USR_SUSP",
            "email": "susp@example.com",
            "tenant_id": "WS_SUSP",
            "max_datasets": 25,
            "max_storage_mb": 500,
            "used_storage_mb": 10.0,
            "daily_ai_limit": 100,
            "is_suspended": 1,
            "suspension_reason": "Abuse",
            "updated_by_email": "surajkrishnagowda1107@gmail.com",
            "updated_at": "2026-12-27 10:00:00",
        }
    )
    with pytest.raises(HTTPException) as exc_info:
        await enforce_workspace_quota(db, "USR_SUSP", "WS_SUSP", check_upload=True)
    assert exc_info.value.status_code == 403
    assert "suspended" in exc_info.value.detail.lower()


def test_high_quarantine_ratio_triggers_data_quality_alert():
    user = decode_access_token(
        create_access_token("USR_OP", "WS_OP", "OPERATOR", "op@example.com")
    )
    mock_db = AsyncMock()

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_current_active_user] = lambda: user
    app.dependency_overrides[get_tenant_db_session] = _override_db

    fake_res = DatasetProcessResponse(
        tenant_id="WS_OP",
        dataset_id="ONLINE_RETAIL",
        upload_id="UPL_Q",
        fencing_token=1,
        status="PREPARED",
        staged_record_count=100,
        valid_work_record_count=90,
        quarantine_record_count=10,
        stage1_reconciled=True,
        stage2_reconciled=True,
        stage3_reconciled=True,
    )

    with (
        patch("backend.app.api.v1.endpoints.datasets.DatasetService.process_dataset", new=AsyncMock(return_value=fake_res)),
        patch("backend.app.api.v1.endpoints.datasets.capture_dataset_snapshot_from_db", new=AsyncMock(return_value="SNP_1")),
        patch("backend.app.api.v1.endpoints.datasets.create_alert", new=AsyncMock(return_value={"alert_id": "ALT_1"})) as mock_alert,
    ):
        try:
            with TestClient(app) as client:
                resp = client.post(
                    "/api/v1/datasets/process",
                    json={"dataset_id": "ONLINE_RETAIL", "upload_id": "UPL_Q", "fencing_token": 1},
                )
                assert resp.status_code == 200
                mock_alert.assert_awaited_once()
                kw = mock_alert.call_args.kwargs
                assert kw["category"] == "DATA_QUALITY"
                assert kw["severity"] == "WARNING"
        finally:
            app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_record_user_action_non_blocking_on_db_error():
    broken_db = AsyncMock()
    broken_db.execute.side_effect = RuntimeError("DB down")
    res = await record_user_action(broken_db, "USR_1", "TENANT_DEFAULT", "EXPORT_CSV", target_ref="test.csv")
    assert res is None
