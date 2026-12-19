"""Unit & RBAC tests for Milestone 17: Private Appsmith Administration APIs."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest

from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token
from backend.app.main import app


@pytest.mark.asyncio
async def test_appsmith_admin_endpoints_reject_non_platform_owners():
    ws_owner_token = create_access_token(
        subject="usr_ws1", email="owner@example.com", tenant_id="WS_ABC123DEF456", role="OPERATOR"
    )
    analyst_token = create_access_token(
        subject="usr_an1", email="analyst@example.com", tenant_id="TENANT_DEFAULT", role="ANALYST"
    )
    other_tenant_admin = create_access_token(
        subject="usr_adm2", email="admin@eur.example.com", tenant_id="TENANT_EUR", role="ADMIN"
    )
    default_admin = create_access_token(
        subject="usr_adm1", email="owner@retailbi.internal", tenant_id="TENANT_DEFAULT", role="ADMIN"
    )

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
        # Unauthenticated -> 401
        r0 = await client.get("/api/v1/admin/appsmith/overview")
        assert r0.status_code == 401

        # Private workspace OPERATOR -> 403
        r1 = await client.get(
            "/api/v1/admin/appsmith/overview",
            headers={"Authorization": f"Bearer {ws_owner_token}"},
        )
        assert r1.status_code == 403

        # TENANT_DEFAULT ANALYST -> 403
        r2 = await client.get(
            "/api/v1/admin/appsmith/users",
            headers={"Authorization": f"Bearer {analyst_token}"},
        )
        assert r2.status_code == 403

        # Non-default tenant ADMIN -> 403
        r3 = await client.get(
            "/api/v1/admin/appsmith/uploads",
            headers={"Authorization": f"Bearer {other_tenant_admin}"},
        )
        assert r3.status_code == 403

        # PLATFORM_OWNER_EMAILS allowlist enforcement -> 403 if email not allowlisted
        with patch("backend.app.api.deps.settings.PLATFORM_OWNER_EMAILS", ["specific.owner@example.com"]):
            r4 = await client.get(
                "/api/v1/admin/appsmith/overview",
                headers={"Authorization": f"Bearer {default_admin}"},
            )
            assert r4.status_code == 403


@pytest.mark.asyncio
async def test_appsmith_admin_redacts_secrets_and_omits_password_hash():
    owner_token = create_access_token(
        subject="usr_owner", email="owner@retailbi.internal", tenant_id="TENANT_DEFAULT", role="ADMIN"
    )

    class AdminMockDB:
        async def execute(self, stmt, params=None):
            sql = str(stmt)

            class _Res:
                def __init__(self, rows, scalar_val=0):
                    self._rows = rows
                    self._scalar = scalar_val

                def scalar_one(self):
                    return self._scalar

                def mappings(self):
                    class _Map:
                        def __init__(self, r):
                            self._r = r

                        def first(self):
                            return self._r[0] if self._r else None

                        def all(self):
                            return self._r

                    return _Map(self._rows)

            if "SELECT COUNT(*)" in sql and "total_tenants" not in sql:
                return _Res([], scalar_val=1)
            if "total_tenants" in sql:
                return _Res([{
                    "total_tenants": 6, "active_tenants": 6, "private_workspaces": 1,
                    "total_users": 3, "active_users": 3, "total_logins": 5, "failed_logins": 1,
                    "total_activity_logs": 4, "total_uploads": 1, "active_uploads": 1,
                    "quarantined_rows_total": 32, "total_reports": 2, "total_ml_models": 4,
                    "active_ml_models": 3, "total_ml_predictions": 10, "total_ai_events": 2,
                }])
            if "GROUP BY user_role" in sql:
                return _Res([{"user_role": "ADMIN", "cnt": 1}, {"user_role": "OPERATOR", "cnt": 2}])
            if "GROUP BY st" in sql:
                return _Res([{"st": "ACTIVE", "cnt": 1}])
            if "FROM app_users u" in sql:
                return _Res([{
                    "user_id": "usr_owner",
                    "tenant_id": "TENANT_DEFAULT",
                    "tenant_name": "Primary",
                    "email": "owner@retailbi.internal",
                    "full_name": "Platform Owner",
                    "user_role": "ADMIN",
                    "is_active": True,
                    "created_at": "2026-12-19 10:00:00",
                    "last_login_at": "2026-12-19 11:00:00",
                }])
            if "FROM app_user_activity_logs" in sql:
                return _Res([{
                    "activity_id": 1,
                    "tenant_id": "TENANT_DEFAULT",
                    "user_id": "usr_owner",
                    "user_role": "ADMIN",
                    "action_type": "AUTH_LOGIN",
                    "resource_type": "SESSION",
                    "resource_id": "ses_1",
                    "details_json": json.dumps({"api_key": "secret123", "token": "abc", "note": "ok"}),
                    "ip_address": "127.0.0.1",
                    "created_at": "2026-12-19 11:00:00",
                }])
            return _Res([])

        async def commit(self):
            return None

        async def rollback(self):
            return None

    app.dependency_overrides[get_db_session] = lambda: AdminMockDB()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            headers = {"Authorization": f"Bearer {owner_token}"}
            ov = await client.get("/api/v1/admin/appsmith/overview", headers=headers)
            assert ov.status_code == 200
            assert ov.json()["stats"]["private_workspaces"] == 1

            users = await client.get("/api/v1/admin/appsmith/users", headers=headers)
            assert users.status_code == 200
            assert "password_hash" not in users.text

            act = await client.get("/api/v1/admin/appsmith/activity", headers=headers)
            assert act.status_code == 200
            details = act.json()["items"][0]["details_json"]
            assert details["api_key"] == "[REDACTED]"
            assert details["token"] == "[REDACTED]"
            assert details["note"] == "ok"
    finally:
        app.dependency_overrides.clear()


def test_appsmith_export_json_is_valid_and_secret_free():
    app_json_path = Path("deploy/appsmith/retail_bi_admin_dashboard.json")
    raw = app_json_path.read_text(encoding="utf-8")
    parsed = json.loads(raw)
    assert parsed["artifactJsonType"] == "APPLICATION"
    assert len(parsed["pageList"]) == 5
    assert "AdminAutoRefresh" in raw
    assert "password_hash" not in raw
    assert "surajdb" not in raw.lower()


@pytest.mark.asyncio
async def test_platform_owner_admin_login_mfa_and_health_telemetry():
    import base64
    import hashlib
    import hmac
    import struct
    import time
    from backend.app.api.v1.endpoints.auth import login_rate_limiter
    from backend.app.core.security import hash_password

    login_rate_limiter.clear_all()
    totp_secret = "JBSWY3DPEHPK3PXP"
    key = base64.b32decode(totp_secret)
    step = int(time.time() // 30)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    pos = digest[-1] & 0x0F
    valid_code = f"{(struct.unpack('>I', digest[pos : pos + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"

    pw_hash = hash_password("OwnerStrongPass!2026")
    users = {
        "owner@retailbi.internal": {
            "user_id": "usr_owner_1",
            "tenant_id": "TENANT_DEFAULT",
            "email": "owner@retailbi.internal",
            "password_hash": pw_hash,
            "user_role": "ADMIN",
            "is_active": True,
            "tenant_is_active": True,
        },
        "ws.user@example.com": {
            "user_id": "usr_ws_1",
            "tenant_id": "WS_1234567890AB",
            "email": "ws.user@example.com",
            "password_hash": pw_hash,
            "user_role": "OPERATOR",
            "is_active": True,
            "tenant_is_active": True,
        },
    }

    class MfaMockDB:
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

            if "FROM app_users u" in sql:
                u = users.get(str(p.get("email", "")).lower())
                return _Res([u] if u else [])
            return _Res([])

        async def commit(self):
            return None

        async def rollback(self):
            return None

    app.dependency_overrides[get_db_session] = lambda: MfaMockDB()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            with patch("backend.app.api.v1.endpoints.auth.settings.ADMIN_MFA_SECRET", totp_secret), \
                 patch("backend.app.api.deps.settings.ADMIN_MFA_REQUIRED", True):
                # 1. Customer workspace user blocked from Admin Portal -> 403
                r_ws = await client.post(
                    "/api/v1/auth/admin/login",
                    json={"email": "ws.user@example.com", "password": "OwnerStrongPass!2026", "mfa_code": valid_code},
                )
                assert r_ws.status_code == 403

                # 2. Owner with bad MFA code rejected -> 401
                r_bad_mfa = await client.post(
                    "/api/v1/auth/admin/login",
                    json={"email": "owner@retailbi.internal", "password": "OwnerStrongPass!2026", "mfa_code": "000000"},
                )
                assert r_bad_mfa.status_code == 401

                # 3. Owner with valid TOTP succeeds & accesses /health telemetry
                r_ok = await client.post(
                    "/api/v1/auth/admin/login",
                    json={"email": "owner@retailbi.internal", "password": "OwnerStrongPass!2026", "mfa_code": valid_code},
                )
                assert r_ok.status_code == 200, r_ok.text
                body = r_ok.json()
                assert body["is_platform_owner"] is True
                assert body["mfa_verified"] is True

                hl = await client.get(
                    "/api/v1/admin/appsmith/health",
                    headers={"Authorization": f"Bearer {body['access_token']}"},
                )
                assert hl.status_code == 200
                assert "avg_latency_ms" in hl.json()["api_metrics"]
    finally:
        app.dependency_overrides.clear()
        login_rate_limiter.clear_all()

