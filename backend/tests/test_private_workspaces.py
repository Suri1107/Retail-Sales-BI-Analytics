"""Unit tests for Milestone 16: Private Customer Workspaces & RBAC isolation."""

from __future__ import annotations

import httpx
import pytest
from fastapi import HTTPException

from backend.app.api.deps import require_workspace_owner_or_roles
from backend.app.api.v1.endpoints.auth import signup_rate_limiter
from backend.app.core.database import get_db_session
from backend.app.core.security import TokenPayload, create_access_token
from backend.app.main import app


@pytest.mark.asyncio
async def test_two_customers_same_region_receive_distinct_private_workspaces():
    signup_rate_limiter.clear_all()
    tenants_store = {
        "TENANT_DEFAULT": {"tenant_id": "TENANT_DEFAULT", "tenant_name": "Primary", "is_active": True, "settings_json": {"region": "Global"}},
    }
    users_store = {}

    class WorkspaceMockDB:
        async def execute(self, stmt, params=None):
            sql = str(stmt)
            p = params or {}

            class _Res:
                def __init__(self, rows):
                    self._rows = rows

                def mappings(self):
                    class _Map:
                        def __init__(self, r):
                            self._r = r

                        def first(self):
                            return self._r[0] if self._r else None

                        def all(self):
                            return self._r

                    return _Map(self._rows)

            if "SELECT user_id FROM app_users" in sql:
                u = users_store.get(p.get("email"))
                return _Res([{"user_id": u["user_id"]}] if u else [])
            if "INSERT INTO app_tenants" in sql:
                tenants_store[p["tenant_id"]] = {
                    "tenant_id": p["tenant_id"],
                    "tenant_name": p["tenant_name"],
                    "is_active": True,
                    "settings_json": None,
                }
                return _Res([])
            if "INSERT INTO app_users" in sql:
                users_store[p["email"]] = dict(p)
                return _Res([])
            if "FROM app_tenants t" in sql and "NOT LIKE 'WS" in sql:
                return _Res([t for tid, t in tenants_store.items() if not tid.startswith("WS_")])
            if "FROM app_users u" in sql and "JOIN app_tenants t" in sql:
                u = users_store.get(p.get("email"))
                if not u:
                    return _Res([])
                t = tenants_store[u["tenant_id"]]
                return _Res([{**u, "is_active": True, "tenant_is_active": t["is_active"]}])
            return _Res([])

        async def commit(self):
            return None

        async def rollback(self):
            return None

    app.dependency_overrides[get_db_session] = lambda: WorkspaceMockDB()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            c1 = await client.post(
                "/api/v1/auth/signup",
                json={
                    "full_name": "Customer Alpha",
                    "email": "alpha.india@example.com",
                    "password": "StrongPassword!2026",
                    "confirm_password": "StrongPassword!2026",
                    "tenant_id": "PRIVATE_WORKSPACE",
                },
            )
            c2 = await client.post(
                "/api/v1/auth/signup",
                json={
                    "full_name": "Customer Beta",
                    "email": "beta.india@example.com",
                    "password": "StrongPassword!2026",
                    "confirm_password": "StrongPassword!2026",
                    "tenant_id": "PRIVATE_WORKSPACE",
                },
            )
            assert c1.status_code == 201, c1.text
            assert c2.status_code == 201, c2.text

            b1, b2 = c1.json(), c2.json()
            assert b1["tenant_id"].startswith("WS_")
            assert b2["tenant_id"].startswith("WS_")
            assert b1["tenant_id"] != b2["tenant_id"]
            assert b1["role"] == "OPERATOR"
            assert b2["role"] == "OPERATOR"

            # Public tenant directory must NOT leak private customer workspaces
            directory = await client.get("/api/v1/auth/tenants")
            assert directory.status_code == 200
            dir_ids = {t["tenant_id"] for t in directory.json()["items"]}
            assert b1["tenant_id"] not in dir_ids
            assert b2["tenant_id"] not in dir_ids
            assert "TENANT_DEFAULT" in dir_ids
    finally:
        app.dependency_overrides.clear()
        signup_rate_limiter.clear_all()


@pytest.mark.asyncio
async def test_workspace_owner_privileges_are_strictly_scoped_without_global_admin():
    guard = require_workspace_owner_or_roles(["ADMIN", "TENANT_ADMIN"])

    ws_owner = TokenPayload(sub="usr_1", email="owner@example.com", tenant_id="WS_ABC123DEF456", role="OPERATOR", iat=1000, exp=9999999999)
    resolved = await guard(current_user=ws_owner)
    assert resolved.tenant_id == "WS_ABC123DEF456"

    shared_operator = TokenPayload(sub="usr_2", email="op@example.com", tenant_id="TENANT_DEFAULT", role="OPERATOR", iat=1000, exp=9999999999)
    with pytest.raises(HTTPException) as exc:
        await guard(current_user=shared_operator)
    assert exc.value.status_code == 403

    # Verify global /auth/users rejects private workspace OPERATOR (no global admin access)
    ws_token = create_access_token(subject="usr_1", email="owner@example.com", tenant_id="WS_ABC123DEF456", role="OPERATOR")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        resp = await client.get("/api/v1/auth/users", headers={"Authorization": f"Bearer {ws_token}"})
        assert resp.status_code == 403
