"""Milestone 27 — Unit & RBAC tests for Role-Based Signup & Login Portals."""

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from backend.app.core.database import get_db_session
from backend.app.core.security import hash_password
from backend.app.main import app


def _make_mapping_result(first_row=None):
    res = MagicMock()
    mapping = MagicMock()
    mapping.first.return_value = first_row
    res.mappings.return_value = mapping
    return res


@pytest.mark.parametrize("requested_role", ["ANALYST", "OPERATOR", "AUDITOR"])
def test_signup_allows_standard_roles_and_assigns_requested_role(requested_role: str):
    mock_db = AsyncMock()
    # First execute = duplicate email check -> None; subsequent executes -> empty mapping
    mock_db.execute.return_value = _make_mapping_result(first_row=None)

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/auth/signup",
                json={
                    "full_name": "Portal Tester",
                    "email": f"tester.{requested_role.lower()}@example.com",
                    "password": "StrongPassword!123",
                    "confirm_password": "StrongPassword!123",
                    "tenant_id": "PRIVATE_WORKSPACE",
                    "requested_role": requested_role,
                },
            )
            assert resp.status_code == 201, resp.text
            data = resp.json()
            assert data["role"] == requested_role
            assert data["tenant_id"].startswith("WS_")
    finally:
        app.dependency_overrides.clear()


def test_signup_unapproved_email_requesting_admin_returns_403():
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(first_row=None)

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_db_session] = _override_db
    try:
        with patch(
            "backend.app.api.v1.endpoints.auth.is_root_admin", return_value=False
        ), patch(
            "backend.app.api.v1.endpoints.auth.has_active_admin_access",
            new=AsyncMock(return_value=(False, None, None)),
        ):
            with TestClient(app) as client:
                resp = client.post(
                    "/api/v1/auth/signup",
                    json={
                        "full_name": "Unauthorized Admin",
                        "email": "attacker@example.com",
                        "password": "StrongPassword!123",
                        "confirm_password": "StrongPassword!123",
                        "tenant_id": "PRIVATE_WORKSPACE",
                        "requested_role": "ADMIN",
                    },
                )
                assert resp.status_code == 403
                assert "Admin Access Grant" in resp.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_signup_approved_email_with_grant_or_root_can_create_admin():
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(first_row=None)

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_db_session] = _override_db
    try:
        with patch(
            "backend.app.api.v1.endpoints.auth.is_root_admin", return_value=False
        ), patch(
            "backend.app.api.v1.endpoints.auth.has_active_admin_access",
            new=AsyncMock(return_value=(True, "DELEGATED_GRANT", {"grant_id": "GRT_1"})),
        ):
            with TestClient(app) as client:
                resp = client.post(
                    "/api/v1/auth/signup",
                    json={
                        "full_name": "Granted Admin",
                        "email": "granted.admin@example.com",
                        "password": "StrongPassword!123",
                        "confirm_password": "StrongPassword!123",
                        "tenant_id": "PRIVATE_WORKSPACE",
                        "requested_role": "ADMIN",
                    },
                )
                assert resp.status_code == 201, resp.text
                assert resp.json()["role"] == "ADMIN"
    finally:
        app.dependency_overrides.clear()


def test_login_mismatched_expected_role_returns_403():
    pw_hash = hash_password("StrongPassword!123")
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(
        first_row={
            "user_id": "USR_ANALYST_1",
            "tenant_id": "WS_ABC",
            "email": "analyst@example.com",
            "password_hash": pw_hash,
            "full_name": "Analyst User",
            "user_role": "ANALYST",
            "is_active": True,
            "tenant_is_active": True,
        }
    )

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/auth/login",
                data={
                    "username": "analyst@example.com",
                    "password": "StrongPassword!123",
                    "expected_role": "OPERATOR",
                },
            )
            assert resp.status_code == 403
            assert "registered as ANALYST" in resp.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_admin_login_succeeds_without_expected_role_name_error():
    pw_hash = hash_password("StrongPassword!123")
    mock_db = AsyncMock()
    mock_db.execute.return_value = _make_mapping_result(
        first_row={
            "user_id": "USR_OWNER",
            "tenant_id": "TENANT_DEFAULT",
            "email": "surajkrishnagowda1107@gmail.com",
            "password_hash": pw_hash,
            "full_name": "Root Owner",
            "user_role": "ADMIN",
            "is_active": True,
            "tenant_is_active": True,
        }
    )

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_db_session] = _override_db
    try:
        with (
            patch("backend.app.api.v1.endpoints.auth.has_active_admin_access", new=AsyncMock(return_value=(True, "ROOT_ADMIN", None))),
            patch("backend.app.api.v1.endpoints.auth.settings.ADMIN_MFA_REQUIRED", False),
            patch("backend.app.api.v1.endpoints.auth.settings.ADMIN_MFA_SECRET", ""),
        ):
            with TestClient(app) as client:
                resp = client.post(
                    "/api/v1/auth/admin/login",
                    json={"email": "surajkrishnagowda1107@gmail.com", "password": "StrongPassword!123"},
                )
                assert resp.status_code == 200, resp.text
                data = resp.json()
                assert data["is_platform_owner"] is True
                assert data["role"] == "ADMIN"
    finally:
        app.dependency_overrides.clear()
