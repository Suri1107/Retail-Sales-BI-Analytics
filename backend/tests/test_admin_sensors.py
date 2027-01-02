"""Unit & RBAC tests for Primary + Backup Failover Sensor Engine."""

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from backend.app.api.deps import get_current_active_user
from backend.app.api.v1.endpoints.admin_access import AdminAccessContext, require_admin_access_actor
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app
from backend.app.services.sensor_service import run_sensor_with_failover


def _make_mapping_result(first_row=None):
    res = MagicMock()
    mapping = MagicMock()
    mapping.first.return_value = first_row
    res.mappings.return_value = mapping
    return res


@pytest.mark.parametrize("role", ["OPERATOR", "ANALYST", "AUDITOR"])
def test_non_admin_roles_receive_403_on_sensors_endpoint(role: str):
    user = decode_access_token(
        create_access_token(f"USR_{role}", "WS_TEST", role, f"{role.lower()}@example.com")
    )
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(first_row=None)

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_current_active_user] = lambda: user
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/admin/ops/sensors")
            assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_admin_sensors_normal_primary_healthy_and_no_store_header():
    owner = decode_access_token(
        create_access_token("USR_OWNER", "TENANT_DEFAULT", "ADMIN", "surajkrishnagowda1107@gmail.com")
    )
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(
        first_row={
            "reqs": 100,
            "err5": 0,
            "tot_lat": 4500,
            "silver_rows": 1000,
            "quar_rows": 2,
            "open_sessions": 3,
            "audit_cnt": 10,
            "total_rev": 25000.0,
        }
    )

    async def _override_db():
        yield mock_db

    app.dependency_overrides[require_admin_access_actor] = lambda: AdminAccessContext(
        user=owner, is_root=True, access_type="ROOT_ADMIN"
    )
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/admin/ops/sensors")
            assert resp.status_code == 200
            assert "no-store" in resp.headers.get("Cache-Control", "")
            data = resp.json()
            assert len(data["sensors"]) == 4
            assert {s["sensor_id"] for s in data["sensors"]} == {
                "api_health",
                "data_freshness",
                "auth_security",
                "revenue_anomaly",
            }
            for s in data["sensors"]:
                assert s["active_source"] == "PRIMARY"
                assert s["primary_ok"] is True
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_sensor_automatic_failover_when_primary_raises():
    db = AsyncMock()

    async def _primary():
        raise RuntimeError("Primary table lock timeout")

    async def _backup():
        return 42.5, "Backup ring buffer"

    with patch("backend.app.services.sensor_service.create_alert", new=AsyncMock(return_value=None)):
        res = await run_sensor_with_failover(
            db=db,
            sensor_id="api_health",
            name="API Latency & Health",
            unit="ms",
            threshold=800.0,
            higher_is_worse=True,
            primary_label="primary",
            backup_label="backup",
            primary_probe=_primary,
            backup_probe=_backup,
        )
    assert res["active_source"] == "BACKUP"
    assert res["primary_ok"] is False
    assert res["backup_ok"] is True
    assert res["value"] == 42.5
    assert "RuntimeError" in (res["failover_reason"] or "")


@pytest.mark.asyncio
async def test_sensor_dual_failure_degrades_gracefully():
    db = AsyncMock()

    async def _primary():
        raise RuntimeError("Primary down")

    async def _backup():
        raise RuntimeError("Backup down")

    res = await run_sensor_with_failover(
        db=db,
        sensor_id="data_freshness",
        name="Data Freshness",
        unit="%",
        threshold=5.0,
        higher_is_worse=True,
        primary_label="primary",
        backup_label="backup",
        primary_probe=_primary,
        backup_probe=_backup,
    )
    assert res["active_source"] == "NONE"
    assert res["status"] == "DEGRADED"
    assert res["primary_ok"] is False
    assert res["backup_ok"] is False
    assert res["value"] is None


def test_simulate_primary_failure_triggers_backup_cleanly():
    owner = decode_access_token(
        create_access_token("USR_OWNER", "TENANT_DEFAULT", "ADMIN", "surajkrishnagowda1107@gmail.com")
    )
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(
        first_row={
            "reqs": 50,
            "err5": 0,
            "tot_lat": 1000,
            "silver_rows": 500,
            "quar_rows": 0,
            "open_sessions": 1,
            "audit_cnt": 5,
            "total_rev": 1000.0,
        }
    )

    async def _override_db():
        yield mock_db

    app.dependency_overrides[require_admin_access_actor] = lambda: AdminAccessContext(
        user=owner, is_root=True, access_type="ROOT_ADMIN"
    )
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/admin/ops/sensors?simulate_primary_failure=api_health")
            assert resp.status_code == 200
            by_id = {s["sensor_id"]: s for s in resp.json()["sensors"]}
            assert by_id["api_health"]["active_source"] == "BACKUP"
            assert by_id["api_health"]["primary_ok"] is False
            assert by_id["api_health"]["backup_ok"] is True
            assert by_id["data_freshness"]["active_source"] == "PRIMARY"
    finally:
        app.dependency_overrides.clear()
