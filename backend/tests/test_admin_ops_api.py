"""Milestone 21A — Unit & RBAC tests for Enterprise Admin Operations APIs."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
import pytest

from backend.app.api.deps import get_current_active_user
from backend.app.api.v1.endpoints.admin_access import AdminAccessContext, require_admin_access_actor
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app
from backend.app.services.admin_ops_service import (
    create_alert,
    get_active_announcements,
    record_api_metric_hourly,
    update_alert_status,
    update_quota,
)


def _make_mapping_result(rows=None, first_row=None):
    res = MagicMock()
    mapping = MagicMock()
    mapping.all.return_value = rows if rows is not None else []
    mapping.first.return_value = first_row
    res.mappings.return_value = mapping
    return res


def test_non_admin_rbac_returns_403_on_admin_ops_endpoints():
    analyst = decode_access_token(
        create_access_token("USR_ANALYST", "TENANT_DEFAULT", "ANALYST", "analyst@example.com")
    )
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(first_row=None)

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_current_active_user] = lambda: analyst
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            for method, path in [
                ("GET", "/api/v1/admin/ops/alerts"),
                ("GET", "/api/v1/admin/ops/api-metrics"),
                ("GET", "/api/v1/admin/ops/user-actions"),
                ("GET", "/api/v1/admin/ops/quotas"),
                ("GET", "/api/v1/admin/ops/announcements"),
            ]:
                resp = client.request(method, path)
                assert resp.status_code == 403, f"Expected 403 on {path}, got {resp.status_code}"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_alert_create_and_status_transition():
    db = AsyncMock()
    created = await create_alert(
        db,
        severity="CRITICAL",
        category="DATA_QUALITY",
        title="High Quarantine Spike",
        message="Quarantine exceeded 5%",
        user_id="USR_1",
        tenant_id="WS_1",
    )
    assert created is not None
    assert created["alert_id"].startswith("ALT_")
    assert created["status"] == "OPEN"
    db.commit.assert_awaited()

    db2 = AsyncMock()
    db2.execute.side_effect = [
        _make_mapping_result(first_row=created),
        MagicMock(),
    ]
    resolved = await update_alert_status(
        db2,
        alert_id=created["alert_id"],
        new_status="RESOLVED",
        actor_email="surajkrishnagowda1107@gmail.com",
    )
    assert resolved["status"] == "RESOLVED"
    assert resolved["resolved_by_email"] == "surajkrishnagowda1107@gmail.com"
    assert resolved["resolved_at"] is not None


@pytest.mark.asyncio
async def test_api_hourly_metric_upsert_sql():
    db = AsyncMock()
    ok = await record_api_metric_hourly(
        db,
        method="GET",
        route_pattern="/api/v1/analytics/overview",
        status_code=502,
        latency_ms=142.7,
        metric_hour=datetime(2026, 12, 27, 15, 34, 12),
    )
    assert ok is True
    sql_text, params = str(db.execute.call_args.args[0]), db.execute.call_args.args[1]
    assert "INSERT INTO admin_api_request_metrics_hourly" in sql_text
    assert "ON DUPLICATE KEY UPDATE" in sql_text
    assert "GREATEST(max_latency_ms, VALUES(max_latency_ms))" in sql_text
    assert params["metric_hour"] == datetime(2026, 12, 27, 15, 0, 0)
    assert params["err_4xx"] == 0
    assert params["err_5xx"] == 1
    assert params["lat_ms"] == 143


@pytest.mark.asyncio
async def test_quota_update_and_suspend_flag():
    db = AsyncMock()
    db.execute.side_effect = [
        _make_mapping_result(first_row={"user_id": "USR_2", "email": "u2@example.com", "tenant_id": "WS_2"}),
        MagicMock(),  # UPSERT admin_workspace_quotas
        MagicMock(),  # INSERT admin_telemetry_audit
    ]
    res = await update_quota(
        db,
        user_id="USR_2",
        actor_email="surajkrishnagowda1107@gmail.com",
        actor_user_id="USR_ROOT",
        max_datasets=50,
        max_storage_mb=1024,
        daily_ai_limit=250,
        is_suspended=True,
        suspension_reason="Quota review",
    )
    assert res["is_suspended"] is True
    assert res["suspension_reason"] == "Quota review"
    assert res["max_datasets"] == 50
    db.commit.assert_awaited_once()


def test_active_announcements_public_endpoint_filters_active():
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(
        rows=[
            {
                "announcement_id": "ANN_1",
                "title": "Scheduled Maintenance",
                "body": "Window at 02:00 UTC",
                "level": "MAINTENANCE",
                "is_active": 1,
                "starts_at": None,
                "ends_at": None,
                "created_by_email": "surajkrishnagowda1107@gmail.com",
                "created_at": "2026-12-27 10:00:00",
            }
        ]
    )

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/announcements/active")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total_count"] == 1
            assert data["items"][0]["announcement_id"] == "ANN_1"
            sql_text = str(mock_db.execute.call_args.args[0])
            assert "WHERE is_active = TRUE" in sql_text
    finally:
        app.dependency_overrides.clear()
