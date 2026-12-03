"""Unit tests for multi-tenant isolation, role-based authorization, and token derivation."""

import json
from typing import Any, Coroutine
import pytest
from fastapi import HTTPException, status

from backend.app.api.deps import (
    get_current_active_user,
    get_current_token_payload,
    require_roles,
)
from backend.app.api.v1.endpoints.auth import get_current_user_profile
from backend.app.core.security import TokenPayload, create_access_token
from backend.app.main import root


def run_coro(coro: Coroutine[Any, Any, Any]) -> Any:
    """Executes a non-blocking coroutine synchronously without socket loopback dependencies."""
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise RuntimeError("Coroutine did not finish synchronously")


def test_root_endpoint_metadata():
    """Verifies root endpoint delivers valid API metadata and routing links."""
    response = run_coro(root())
    assert response.status_code == status.HTTP_200_OK
    data = json.loads(response.body.decode())
    assert "app_name" in data
    assert data["documentation"] == "/api/v1/docs"
    assert data["health_check"] == "/api/v1/health"


def test_auth_me_with_valid_bearer_token(test_analyst_token: str):
    """Verifies that /me extracts tenant_id strictly from validated token claims."""
    payload = run_coro(get_current_token_payload(test_analyst_token))
    user = run_coro(get_current_active_user(payload))
    profile = run_coro(get_current_user_profile(user))
    assert profile.user_id == "usr_analyst_001"
    assert profile.tenant_id == "TENANT_EUR"
    assert profile.email == "analyst@eur.retailcorp.com"
    assert profile.role == "ANALYST"


def test_auth_me_rejects_unauthenticated_request():
    """Verifies that accessing protected endpoints without a token returns HTTP 401."""
    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_current_token_payload(""))
    assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED


def test_auth_me_rejects_invalid_token():
    """Verifies that passing a malformed bearer token returns HTTP 401."""
    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_current_token_payload("invalid_gibberish_token_string"))
    assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED


def test_cross_tenant_token_isolation(
    test_analyst_token: str, test_tenant_b_analyst_token: str
):
    """Verifies two different tenant users resolve strictly to their respective tenant boundaries."""
    payload_a = run_coro(get_current_token_payload(test_analyst_token))
    payload_b = run_coro(get_current_token_payload(test_tenant_b_analyst_token))
    user_a = run_coro(get_current_active_user(payload_a))
    user_b = run_coro(get_current_active_user(payload_b))
    profile_a = run_coro(get_current_user_profile(user_a))
    profile_b = run_coro(get_current_user_profile(user_b))
    assert profile_a.tenant_id == "TENANT_EUR"
    assert profile_b.tenant_id == "TENANT_USA"
    assert profile_a.tenant_id != profile_b.tenant_id


def test_role_authorization_guard(test_admin_token: str, test_analyst_token: str):
    """Verifies that require_roles enforces RBAC boundaries."""
    admin_guard = require_roles(["ADMIN"])

    # Admin access on admin guard -> Allowed
    admin_payload = run_coro(get_current_token_payload(test_admin_token))
    admin_user = run_coro(get_current_active_user(admin_payload))
    resolved_admin = run_coro(admin_guard(admin_user))
    assert resolved_admin.tenant_id == "TENANT_EUR"

    # Analyst access on admin guard -> Forbidden (403)
    analyst_payload = run_coro(get_current_token_payload(test_analyst_token))
    analyst_user = run_coro(get_current_active_user(analyst_payload))
    with pytest.raises(HTTPException) as exc_info:
        run_coro(admin_guard(analyst_user))
    assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
    assert "unauthorized for this endpoint" in exc_info.value.detail


def test_empty_tenant_id_in_token_rejected():
    """Verifies that tokens without a tenant_id boundary trigger HTTP 403 Forbidden."""
    empty_tenant_token = create_access_token(
        subject="usr_no_tenant",
        tenant_id="   ",  # Blank tenant
        role="ANALYST",
        email="notenant@retail.com",
    )
    payload = run_coro(get_current_token_payload(empty_tenant_token))
    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_current_active_user(payload))

    assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
