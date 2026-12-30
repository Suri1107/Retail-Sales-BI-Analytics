"""Milestone 28 — Unit tests verifying sub-second overview cache invalidation on telemetry writes."""

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from backend.app.api.deps import get_current_active_user, require_platform_owner
from backend.app.api.v1.endpoints.admin_user360 import invalidate_user360_overview_cache
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app


def _make_overview_mock_db(tab_opens_count: int):
    db = AsyncMock()
    kpi_res = MagicMock()
    kpi_res.mappings.return_value.first.return_value = {
        "total_users": 3,
        "online_users": 1,
        "active_sessions": 1,
        "total_datasets": 1,
        "total_raw_rows": 100,
        "total_silver_rows": 100,
        "total_quarantined_rows": 0,
        "total_tab_opens": tab_opens_count,
    }
    top_res = MagicMock()
    top_res.mappings.return_value.all.return_value = []
    ev_res = MagicMock()
    ev_res.mappings.return_value.all.return_value = []
    db.execute.side_effect = [kpi_res, top_res, ev_res]
    return db


def test_tab_open_write_immediately_invalidates_admin_overview_cache():
    invalidate_user360_overview_cache()

    owner = decode_access_token(
        create_access_token("USR_OWNER", "TENANT_DEFAULT", "ADMIN", "surajkrishnagowda1107@gmail.com")
    )
    analyst = decode_access_token(
        create_access_token("USR_A", "WS_A", "ANALYST", "a@example.com")
    )

    state = {"opens": 10}

    async def _override_db():
        yield _make_overview_mock_db(state["opens"])

    app.dependency_overrides[require_platform_owner] = lambda: owner
    app.dependency_overrides[get_current_active_user] = lambda: analyst
    app.dependency_overrides[get_db_session] = _override_db

    try:
        with patch("backend.app.api.v1.endpoints.telemetry.upsert_tab_open", new=AsyncMock(return_value=True)):
            with TestClient(app) as client:
                # 1. Populate overview cache with opens=10
                r1 = client.get("/api/v1/admin/user360/overview")
                assert r1.status_code == 200
                assert r1.json()["total_tab_opens"] == 10

                # 2. Simulate backend count incrementing + telemetry tab-open write
                state["opens"] = 11
                tw = client.post(
                    "/api/v1/telemetry/tab-open",
                    json={"tab_key": "dashboard", "subtab_key": "trends", "dwell_ms": 0},
                )
                assert tw.status_code == 200
                assert tw.json()["recorded"] is True

                # 3. Immediately read overview again — must NOT return stale cached 10
                r2 = client.get("/api/v1/admin/user360/overview")
                assert r2.status_code == 200
                assert r2.json()["total_tab_opens"] == 11
    finally:
        invalidate_user360_overview_cache()
        app.dependency_overrides.clear()
