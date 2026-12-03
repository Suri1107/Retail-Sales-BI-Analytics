"""Pytest configuration and reusable test fixtures."""

import pytest
from backend.app.core.security import create_access_token


@pytest.fixture
def test_admin_token() -> str:
    """Generates a valid JWT token for an admin user in TENANT_EUR."""
    return create_access_token(
        subject="usr_admin_001",
        tenant_id="TENANT_EUR",
        role="ADMIN",
        email="admin@eur.retailcorp.com",
    )


@pytest.fixture
def test_analyst_token() -> str:
    """Generates a valid JWT token for an analyst user in TENANT_EUR."""
    return create_access_token(
        subject="usr_analyst_001",
        tenant_id="TENANT_EUR",
        role="ANALYST",
        email="analyst@eur.retailcorp.com",
    )


@pytest.fixture
def test_tenant_b_analyst_token() -> str:
    """Generates a valid JWT token for an analyst user in TENANT_USA."""
    return create_access_token(
        subject="usr_analyst_002",
        tenant_id="TENANT_USA",
        role="ANALYST",
        email="analyst@usa.retailcorp.com",
    )


def make_test_user(
    sub: str = "usr_01",
    tenant_id: str = "TENANT_DEFAULT",
    role: str = "ANALYST",
    email: str = "test@example.com",
):
    from backend.app.core.security import TokenPayload
    return TokenPayload(
        sub=sub,
        tenant_id=tenant_id,
        role=role,
        email=email,
        iat=1700000000,
        exp=1700003600,
    )
