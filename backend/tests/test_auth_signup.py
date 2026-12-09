"""Tests for self-service Create Account (Argon2id hashing, safe default ANALYST role, & Log In flow)."""

import httpx
import pytest
from pydantic import ValidationError

from backend.app.api.v1.endpoints.auth import signup_rate_limiter
from backend.app.core.database import get_db_session
from backend.app.core.security import verify_password
from backend.app.main import app
from backend.app.schemas.persistence import PublicSignupRequest


def test_public_signup_schema_forbids_role_and_mismatched_passwords():
    # Rejects client-supplied privilege escalation field
    with pytest.raises(ValidationError):
        PublicSignupRequest(
            full_name="Test User",
            email="test@example.com",
            password="StrongPassword!2026",
            confirm_password="StrongPassword!2026",
            role="ADMIN",
        )

    # Rejects mismatched confirm_password
    with pytest.raises(ValidationError):
        PublicSignupRequest(
            full_name="Test User",
            email="test@example.com",
            password="StrongPassword!2026",
            confirm_password="DifferentPassword!2026",
        )


@pytest.mark.asyncio
async def test_signup_argon2id_duplicate_and_tenant_isolation():
    signup_rate_limiter.clear_all()
    users_store = {}
    tenants_store = {"TENANT_DEFAULT": {"tenant_id": "TENANT_DEFAULT", "is_active": True}}

    class SignupMockDB:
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

            if "FROM app_tenants" in sql:
                t = tenants_store.get(p.get("tenant_id"))
                return _Res([t] if t else [])
            if "SELECT user_id FROM app_users" in sql:
                em = p.get("email")
                u = users_store.get(em)
                return _Res([{"user_id": u["user_id"]}] if u else [])
            if "INSERT INTO app_users" in sql:
                users_store[p["email"]] = dict(p)
                return _Res([])
            return _Res([])

        async def commit(self):
            return None

        async def rollback(self):
            return None

    app.dependency_overrides[get_db_session] = lambda: SignupMockDB()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            # 1. Weak password rejected (400)
            weak = await client.post(
                "/api/v1/auth/signup",
                json={
                    "full_name": "Jane Doe",
                    "email": "jane@example.com",
                    "password": "weakpassword123",
                    "confirm_password": "weakpassword123",
                    "tenant_id": "TENANT_DEFAULT",
                },
            )
            assert weak.status_code == 400

            # 2. Invalid/inactive tenant rejected (403)
            bad_tenant = await client.post(
                "/api/v1/auth/signup",
                json={
                    "full_name": "Jane Doe",
                    "email": "jane@example.com",
                    "password": "StrongPassword!2026",
                    "confirm_password": "StrongPassword!2026",
                    "tenant_id": "TENANT_BLOCKED",
                },
            )
            assert bad_tenant.status_code == 403

            # 3. Valid signup creates user with Argon2id hash & safe ANALYST role
            ok = await client.post(
                "/api/v1/auth/signup",
                json={
                    "full_name": "Jane Doe",
                    "email": "Jane@Example.com",
                    "password": "StrongPassword!2026",
                    "confirm_password": "StrongPassword!2026",
                    "tenant_id": "TENANT_DEFAULT",
                },
            )
            assert ok.status_code == 201, ok.text
            body = ok.json()
            assert body["email"] == "jane@example.com"
            assert body["role"] == "ANALYST"
            assert body["tenant_id"] == "TENANT_DEFAULT"
            stored = users_store["jane@example.com"]
            assert stored["password_hash"].startswith("$argon2id$")
            assert verify_password("StrongPassword!2026", stored["password_hash"]) is True

            # 4. Duplicate email rejected (409)
            dup = await client.post(
                "/api/v1/auth/signup",
                json={
                    "full_name": "Jane Duplicate",
                    "email": "jane@example.com",
                    "password": "StrongPassword!2026",
                    "confirm_password": "StrongPassword!2026",
                    "tenant_id": "TENANT_DEFAULT",
                },
            )
            assert dup.status_code == 409
    finally:
        app.dependency_overrides.clear()
        signup_rate_limiter.clear_all()
