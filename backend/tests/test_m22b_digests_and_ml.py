"""Milestone 22B — Unit & RBAC tests for Scheduled Digests and ML Activation."""

from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
import pytest

from backend.app.api.deps import get_current_active_user
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app
from backend.app.services.admin_ops_service import compute_next_run_at, create_digest, run_digest_now


def _mock_first_row(row):
    res = MagicMock()
    mapping = MagicMock()
    mapping.first.return_value = row
    res.mappings.return_value = mapping
    return res


@pytest.mark.asyncio
async def test_digest_creation_and_next_run_at_frequencies():
    base = datetime(2026, 12, 27, 10, 0, 0)
    assert compute_next_run_at("DAILY", from_dt=base) == base + timedelta(days=1)
    assert compute_next_run_at("WEEKLY", from_dt=base) == base + timedelta(days=7)
    assert compute_next_run_at("MONTHLY", from_dt=base) == base + timedelta(days=30)

    db = AsyncMock()
    created = await create_digest(
        db=db,
        owner_user_id="USR_ROOT",
        tenant_id="TENANT_DEFAULT",
        title="Weekly Ops Brief",
        digest_type="ADMIN_OPS",
        frequency="WEEKLY",
        file_format="CSV",
        recipient_email="surajkrishnagowda1107@gmail.com",
        now=base,
    )
    assert created["digest_id"].startswith("DIG_")
    assert created["next_run_at"] == str(base + timedelta(days=7))
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_digest_now_writes_file_and_updates_timestamps(tmp_path: Path):
    base = datetime(2026, 12, 27, 12, 0, 0)
    digest_row = {
        "digest_id": "DIG_TEST_1",
        "owner_user_id": "USR_ROOT",
        "tenant_id": "TENANT_DEFAULT",
        "title": "Daily Ops",
        "digest_type": "ADMIN_OPS",
        "frequency": "DAILY",
        "file_format": "CSV",
        "recipient_email": "surajkrishnagowda1107@gmail.com",
        "is_active": 1,
        "last_run_at": None,
        "next_run_at": None,
        "created_at": base,
    }
    kpi_row = {"active_sessions": 3, "dataset_snapshots": 4, "open_alerts": 1}

    db = AsyncMock()
    db.execute.side_effect = [
        _mock_first_row(digest_row),
        _mock_first_row(kpi_row),
        MagicMock(),  # UPDATE scheduled_report_digests
        MagicMock(),  # INSERT admin_telemetry_audit
    ]

    out = await run_digest_now(
        db=db,
        digest_id="DIG_TEST_1",
        actor_user_id="USR_ROOT",
        output_dir=tmp_path,
        now=base,
    )
    report_file = Path(out["report_path"])
    assert report_file.exists()
    content = report_file.read_text(encoding="utf-8")
    assert "active_sessions,3" in content
    assert out["bytes_written"] > 0
    assert out["digest"]["last_run_at"] == str(base)
    assert out["digest"]["next_run_at"] == str(base + timedelta(days=1))
    db.commit.assert_awaited_once()


def test_digest_endpoints_block_non_admin_403():
    analyst = decode_access_token(
        create_access_token("USR_ANALYST", "TENANT_DEFAULT", "ANALYST", "analyst@example.com")
    )
    mock_db = AsyncMock()
    mock_db.execute.return_value = _mock_first_row(None)

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_current_active_user] = lambda: analyst
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            for method, path in [
                ("GET", "/api/v1/admin/ops/digests"),
                ("POST", "/api/v1/admin/ops/digests"),
                ("PATCH", "/api/v1/admin/ops/digests/DIG_1"),
                ("POST", "/api/v1/admin/ops/digests/DIG_1/run-now"),
            ]:
                resp = client.request(method, path)
                assert resp.status_code == 403, f"Expected 403 on {path}, got {resp.status_code}"
    finally:
        app.dependency_overrides.clear()
