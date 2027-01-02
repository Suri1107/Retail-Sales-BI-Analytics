"""Milestone 32 — Regression & RBAC tests for Admin Ops Sensors, Lineage, and Role Portals."""

import math
from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
import pytest

from backend.app.api.deps import get_current_active_user
from backend.app.api.v1.endpoints.admin_access import AdminAccessContext, require_admin_access_actor
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app


def _make_mapping_result(rows=None, first_row=None):
    res = MagicMock()
    mapping = MagicMock()
    mapping.all.return_value = rows if rows is not None else []
    mapping.first.return_value = first_row
    res.mappings.return_value = mapping
    return res


@pytest.mark.parametrize("role", ["OPERATOR", "ANALYST", "AUDITOR"])
def test_non_admin_roles_receive_403_on_lineage_and_api_metrics(role: str):
    user = decode_access_token(
        create_access_token(f"USR_{role}", "WS_TEST", role, f"{role.lower()}@example.com")
    )
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(rows=[], first_row=None)

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_current_active_user] = lambda: user
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            for path in ["/api/v1/admin/ops/lineage", "/api/v1/admin/ops/api-metrics"]:
                resp = client.get(path)
                assert resp.status_code == 403, f"Expected 403 for {role} on {path}, got {resp.status_code}"
    finally:
        app.dependency_overrides.clear()


def test_admin_lineage_and_api_metrics_handle_zero_traffic_and_empty_tables_safely():
    owner = decode_access_token(
        create_access_token("USR_OWNER", "TENANT_DEFAULT", "ADMIN", "surajkrishnagowda1107@gmail.com")
    )
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(
        rows=[
            {
                "metric_hour": "2027-01-02 20:00:00",
                "method": "GET",
                "route_pattern": "/api/v1/analytics/overview",
                "request_count": 0,
                "error_4xx_count": 0,
                "error_5xx_count": 0,
                "total_latency_ms": 0,
                "max_latency_ms": 0,
            }
        ],
        first_row=None,
    )

    async def _override_db():
        yield mock_db

    app.dependency_overrides[require_admin_access_actor] = lambda: AdminAccessContext(
        user=owner, is_root=True, access_type="ROOT_ADMIN"
    )
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            m_resp = client.get("/api/v1/admin/ops/api-metrics")
            assert m_resp.status_code == 200
            m_data = m_resp.json()
            assert m_data["total_count"] == 1
            assert m_data["items"][0]["avg_latency_ms"] == 0.0
            assert not math.isnan(m_data["items"][0]["avg_latency_ms"])

            l_resp = client.get("/api/v1/admin/ops/lineage")
            assert l_resp.status_code == 200
            l_data = l_resp.json()
            assert len(l_data["nodes"]) == 9
            assert len(l_data["edges"]) >= 6
    finally:
        app.dependency_overrides.clear()


def test_admin_api_metrics_degrades_gracefully_on_db_error():
    owner = decode_access_token(
        create_access_token("USR_OWNER", "TENANT_DEFAULT", "ADMIN", "surajkrishnagowda1107@gmail.com")
    )
    mock_db = AsyncMock()
    mock_db.execute.side_effect = RuntimeError("Simulated table lock or missing table")

    async def _override_db():
        yield mock_db

    app.dependency_overrides[require_admin_access_actor] = lambda: AdminAccessContext(
        user=owner, is_root=True, access_type="ROOT_ADMIN"
    )
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/admin/ops/api-metrics")
            assert resp.status_code == 200
            data = resp.json()
            assert data == {"items": [], "total_count": 0}
    finally:
        app.dependency_overrides.clear()
