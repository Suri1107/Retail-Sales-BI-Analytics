"""Milestone 23 — Unit tests for GZip compression, Cache-Control isolation, and JWT-only telemetry."""

from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from backend.app.api.deps import get_current_active_user
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app


def test_cache_control_no_store_on_auth_and_admin_routes():
    analyst = decode_access_token(
        create_access_token("USR_ANALYST", "TENANT_DEFAULT", "ANALYST", "analyst@example.com")
    )
    mock_db = AsyncMock()

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_current_active_user] = lambda: analyst
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            auth_resp = client.get("/api/v1/auth/admin/mfa-status")
            assert auth_resp.status_code == 200
            assert auth_resp.headers.get("cache-control") == "no-store, private"

            admin_resp = client.get("/api/v1/admin/user360/overview")
            assert admin_resp.status_code == 403
            assert admin_resp.headers.get("cache-control") == "no-store, private"
    finally:
        app.dependency_overrides.clear()


def test_telemetry_tab_open_ignores_spoofed_user_and_tenant():
    real_user = decode_access_token(
        create_access_token("USR_REAL_JWT", "WS_REAL_JWT", "OPERATOR", "real@example.com")
    )
    mock_db = AsyncMock()

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_current_active_user] = lambda: real_user
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/telemetry/tab-open",
                json={
                    "tab_key": "dashboard",
                    "subtab_key": "overview",
                    "dwell_ms": 1200,
                    "user_id": "USR_SPOOFED_ATTACKER",
                    "tenant_id": "TENANT_SPOOFED",
                },
            )
            assert resp.status_code == 200
            assert resp.json() == {"recorded": True}
            _, params = mock_db.execute.call_args.args
            assert params["user_id"] == "USR_REAL_JWT"
            assert params["tenant_id"] == "WS_REAL_JWT"
    finally:
        app.dependency_overrides.clear()


def test_gzip_middleware_compresses_large_responses():
    with TestClient(app) as client:
        resp = client.get("/api/v1/openapi.json", headers={"Accept-Encoding": "gzip"})
        assert resp.status_code == 200
        assert resp.headers.get("content-encoding") == "gzip"
