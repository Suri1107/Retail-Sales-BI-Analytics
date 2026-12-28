"""Milestone 25 — Unit & RBAC tests for Live Data Lineage Graph API."""

from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient
import pytest

from backend.app.api.deps import get_current_active_user
from backend.app.api.v1.endpoints.admin_access import AdminAccessContext, require_admin_access_actor
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app


def _make_mapping_result(first_row=None):
    res = MagicMock()
    mapping = MagicMock()
    mapping.first.return_value = first_row
    res.mappings.return_value = mapping
    return res


def test_non_admin_rbac_returns_403_on_lineage_endpoint():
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
            resp = client.get("/api/v1/admin/ops/lineage")
            assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_lineage_endpoint_returns_all_9_nodes_and_is_failsafe_on_query_errors():
    owner = decode_access_token(
        create_access_token("USR_OWNER", "TENANT_DEFAULT", "ADMIN", "surajkrishnagowda1107@gmail.com")
    )
    mock_db = AsyncMock()
    # Simulate DB error on every optional query to prove fail-safe degradation
    mock_db.execute.side_effect = RuntimeError("Simulated least-privilege or missing table")

    async def _override_db():
        yield mock_db

    app.dependency_overrides[require_admin_access_actor] = lambda: AdminAccessContext(
        user=owner, is_root=True, access_type="ROOT_ADMIN"
    )
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/admin/ops/lineage")
            assert resp.status_code == 200
            data = resp.json()
            assert "nodes" in data and "edges" in data and "generated_at" in data
            node_ids = {n["id"] for n in data["nodes"]}
            expected_ids = {
                "sources",
                "telemetry",
                "contracts",
                "silver",
                "quarantine",
                "gold",
                "bi_snapshots",
                "ml_models",
                "lakehouse",
            }
            assert node_ids == expected_ids
            assert len(data["edges"]) >= 6
            for edge in data["edges"]:
                assert edge["source"] in expected_ids
                assert edge["target"] in expected_ids
    finally:
        app.dependency_overrides.clear()
