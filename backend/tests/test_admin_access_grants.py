"""Milestone 20D — Unit & RBAC tests for Root Admin & Delegated Admin Access Grants."""

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from backend.app.api.deps import get_current_active_user
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app
from backend.app.services.admin_access_service import (
    compute_expires_at,
    grant_admin_access,
    has_active_admin_access,
    is_root_admin,
    revoke_admin_access,
)


def _mock_first_result(row):
    res = MagicMock()
    mapping = MagicMock()
    mapping.first.return_value = row
    res.mappings.return_value = mapping
    return res


def test_root_admin_detection_and_expiry_tiers():
    assert is_root_admin("surajkrishnagowda1107@gmail.com") is True
    assert is_root_admin("SurajKrishnaGowda1107@GMAIL.COM") is True
    assert is_root_admin("delegate@example.com") is False

    base = datetime(2026, 12, 1, 10, 0, 0)
    assert compute_expires_at("1_WEEK", now=base) == base + timedelta(days=7)
    assert compute_expires_at("4_WEEKS", now=base) == base + timedelta(days=28)
    assert compute_expires_at("6_WEEKS", now=base) == base + timedelta(days=42)
    assert compute_expires_at("PERMANENT", now=base) is None


@pytest.mark.asyncio
async def test_expired_temporary_grant_is_denied_access():
    now = datetime(2026, 12, 27, 12, 0, 0)
    db = AsyncMock()
    db.execute.return_value = _mock_first_result(
        {
            "grant_id": "GRT_EXP_1",
            "email": "temp@example.com",
            "duration_tier": "1_WEEK",
            "granted_by_email": "surajkrishnagowda1107@gmail.com",
            "granted_at": now - timedelta(days=10),
            "expires_at": now - timedelta(days=3),
            "revoked_at": None,
            "revoked_by_email": None,
            "status": "ACTIVE",
            "notes": None,
        }
    )

    allowed, acc_type, grant = await has_active_admin_access(db, "temp@example.com", now=now)
    assert allowed is False
    assert acc_type is None
    assert grant is None


@pytest.mark.asyncio
async def test_non_root_admin_cannot_revoke_permanent_grant_but_root_can():
    perm_grant = {
        "grant_id": "GRT_PERM_1",
        "email": "perm_delegate@example.com",
        "duration_tier": "PERMANENT",
        "granted_by_email": "surajkrishnagowda1107@gmail.com",
        "granted_at": datetime(2026, 12, 1, 0, 0, 0),
        "expires_at": None,
        "revoked_at": None,
        "revoked_by_email": None,
        "status": "ACTIVE",
        "notes": "Senior deputy",
    }

    db_non_root = AsyncMock()
    db_non_root.execute.return_value = _mock_first_result(perm_grant)
    with pytest.raises(HTTPException) as exc_info:
        await revoke_admin_access(db_non_root, "other_admin@example.com", "USR_OTHER", "GRT_PERM_1")
    assert exc_info.value.status_code == 403
    assert "root admin" in exc_info.value.detail.lower()

    db_root = AsyncMock()
    db_root.execute.side_effect = [
        _mock_first_result(perm_grant),
        MagicMock(),  # UPDATE
        MagicMock(),  # AUDIT INSERT
    ]
    revoked = await revoke_admin_access(
        db_root, "surajkrishnagowda1107@gmail.com", "USR_ROOT", "GRT_PERM_1"
    )
    assert revoked["status"] == "REVOKED"
    assert revoked["revoked_by_email"] == "surajkrishnagowda1107@gmail.com"
    db_root.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_nobody_can_revoke_or_overwrite_root_admin():
    db = AsyncMock()
    db.execute.return_value = _mock_first_result(
        {
            "grant_id": "GRT_ROOT_FAKE",
            "email": "surajkrishnagowda1107@gmail.com",
            "duration_tier": "PERMANENT",
            "granted_by_email": "surajkrishnagowda1107@gmail.com",
            "granted_at": datetime(2026, 12, 1, 0, 0, 0),
            "expires_at": None,
            "revoked_at": None,
            "revoked_by_email": None,
            "status": "ACTIVE",
            "notes": None,
        }
    )
    with pytest.raises(HTTPException) as rev_exc:
        await revoke_admin_access(db, "surajkrishnagowda1107@gmail.com", "USR_ROOT", "GRT_ROOT_FAKE")
    assert rev_exc.value.status_code == 403

    with pytest.raises(HTTPException) as grant_exc:
        await grant_admin_access(
            db, "surajkrishnagowda1107@gmail.com", "USR_ROOT", "surajkrishnagowda1107@gmail.com", "1_WEEK"
        )
    assert grant_exc.value.status_code == 400


def test_admin_access_me_endpoint_capabilities():
    root_user = decode_access_token(
        create_access_token("USR_ROOT", "TENANT_DEFAULT", "ADMIN", "surajkrishnagowda1107@gmail.com")
    )
    mock_db = AsyncMock()

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_current_active_user] = lambda: root_user
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/admin/access/me")
            assert resp.status_code == 200
            data = resp.json()
            assert data["is_root_admin"] is True
            assert data["access_type"] == "ROOT"
            assert data["can_revoke_permanent"] is True
    finally:
        app.dependency_overrides.clear()
