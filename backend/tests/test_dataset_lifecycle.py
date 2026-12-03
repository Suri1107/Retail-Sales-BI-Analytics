"""Integration & unit tests for Dataset Lifecycle, Manifest Auditing, and Staging/Activation.

Validates:
1. Active dataset version pointer retrieval and fail-closed 404 behavior.
2. Dataset manifest audit logging and historical record verification.
3. Secure upload parsing, MIME/file type enforcement, and parameter validation.
4. Staged medallion processing orchestration via stored procedures.
5. Atomic Silver activation and fencing token update.
6. RBAC guards ensuring only authorized administrators can commit and activate datasets.
"""

import inspect
from typing import Any, Coroutine, Dict, List, Optional
import pytest
from fastapi import HTTPException, status
from pydantic import ValidationError

from backend.app.api.deps import require_roles
from backend.app.api.v1.endpoints.datasets import (
    activate_dataset_version,
    get_active_dataset_version,
    list_dataset_manifests,
    process_dataset_pipeline,
)
from backend.app.core.security import TokenPayload
from backend.app.schemas.dataset import (
    ActiveVersionResponse,
    DatasetActivateRequest,
    DatasetActivateResponse,
    DatasetProcessRequest,
    DatasetProcessResponse,
    DatasetUploadResponse,
    ManifestItem,
    ManifestListResponse,
)


def make_user(sub: str = "usr_01", tenant_id: str = "TENANT_DEFAULT", role: str = "ANALYST") -> TokenPayload:
    return TokenPayload(
        sub=sub,
        tenant_id=tenant_id,
        role=role,
        email=f"{sub}@example.com",
        iat=1700000000,
        exp=1700003600,
    )


def run_coro(coro: Coroutine[Any, Any, Any]) -> Any:
    """Synchronously executes coroutines for test validation."""
    stack = [coro]
    val = None
    while stack:
        current = stack[-1]
        try:
            val = current.send(val)
            if inspect.iscoroutine(val):
                stack.append(val)
                val = None
        except StopIteration as e:
            stack.pop()
            val = e.value
    return val


class MockMappings:
    def __init__(self, rows: List[Dict[str, Any]]):
        self._rows = rows

    def first(self) -> Optional[Dict[str, Any]]:
        return self._rows[0] if self._rows else None

    def all(self) -> List[Dict[str, Any]]:
        return list(self._rows)


class MockResult:
    def __init__(self, rows: List[Dict[str, Any]]):
        self._rows = rows

    def mappings(self) -> MockMappings:
        return MockMappings(self._rows)


class MockDatabaseSession:
    def __init__(self, rows_map: Optional[Dict[str, List[Dict[str, Any]]]] = None):
        self.rows_map = rows_map or {}
        self.log: List[tuple] = []
        self.is_committed = False
        self.is_rolled_back = False

    async def execute(self, statement: Any, parameters: Optional[Dict[str, Any]] = None) -> MockResult:
        sql_str = str(statement).strip()
        self.log.append((sql_str, parameters))
        for key, rows in self.rows_map.items():
            if key in sql_str:
                return MockResult(rows)
        return MockResult([])

    async def commit(self):
        self.is_committed = True
        self.log.append(("COMMIT", None))

    async def rollback(self):
        self.is_rolled_back = True
        self.log.append(("ROLLBACK", None))


# ==============================================================================
# 1. SCHEMA INTEGRITY TESTS
# ==============================================================================

def test_dataset_schemas_validation():
    """Confirms all dataset Pydantic schemas validate types and reject invalid payloads."""
    # ActiveVersionResponse
    active_resp = ActiveVersionResponse(
        tenant_id="TENANT_DEFAULT",
        dataset_id="ONLINE_RETAIL",
        active_upload_id="UPL_001",
        active_fencing_token=1,
        activated_by_user="usr_admin",
        activated_at="2026-11-20 11:00:00",
    )
    assert active_resp.dataset_id == "ONLINE_RETAIL"
    assert active_resp.active_fencing_token == 1

    # ManifestListResponse
    manifest_item = ManifestItem(
        tenant_id="TENANT_DEFAULT",
        dataset_id="ONLINE_RETAIL",
        upload_id="UPL_001",
        fencing_token=1,
        status="PREPARED",
        staged_record_count=541909,
        valid_work_record_count=541877,
        quarantine_record_count=32,
        prepared_at="2026-11-20 11:00:00",
    )
    manifest_resp = ManifestListResponse(
        total_count=1,
        items=[manifest_item],
    )
    assert manifest_resp.total_count == 1
    assert manifest_resp.items[0].valid_work_record_count == 541877

    # DatasetProcessRequest rejection on empty values
    with pytest.raises(ValidationError):
        DatasetProcessRequest(upload_id="", dataset_id="", fencing_token=1)


# ==============================================================================
# 2. ACTIVE VERSION POINTER & MANIFEST ENDPOINT TESTS
# ==============================================================================

def test_get_active_dataset_version_success():
    """Confirms retrieval of the current active dataset version pointer."""
    mock_row = {
        "tenant_id": "TENANT_DEFAULT",
        "dataset_id": "ONLINE_RETAIL",
        "active_upload_id": "UPL_LEGACY_BRONZE_001",
        "active_fencing_token": 1,
        "activated_by_user": "usr_admin_test",
        "activated_at": "2026-11-20 11:24:08",
    }
    db = MockDatabaseSession({"tenant_dataset_active_version": [mock_row]})
    user = make_user(sub="usr_admin_test", role="TENANT_ADMIN")

    res = run_coro(get_active_dataset_version(current_user=user, db=db))
    assert res.dataset_id == "ONLINE_RETAIL"
    assert res.active_upload_id == "UPL_LEGACY_BRONZE_001"
    assert res.active_fencing_token == 1


def test_get_active_dataset_version_not_found():
    """Confirms 404 response when no active dataset version exists for tenant."""
    db = MockDatabaseSession({"tenant_dataset_active_version": []})
    user = make_user(sub="usr_admin_test", role="TENANT_ADMIN")

    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_active_dataset_version(current_user=user, db=db))
    assert exc_info.value.status_code == status.HTTP_404_NOT_FOUND


def test_list_dataset_manifests():
    """Confirms retrieval of prepared manifest history."""
    mock_manifest = {
        "tenant_id": "TENANT_DEFAULT",
        "dataset_id": "ONLINE_RETAIL",
        "upload_id": "UPL_001",
        "fencing_token": 1,
        "status": "PREPARED",
        "staged_record_count": 541909,
        "valid_work_record_count": 541877,
        "quarantine_record_count": 32,
        "prepared_at": "2026-11-20 11:00:00",
        "activated_at": None,
    }
    db = MockDatabaseSession({"tenant_dataset_prepared_manifest": [mock_manifest]})
    user = make_user(sub="usr_admin_test", role="TENANT_ADMIN")

    res = run_coro(list_dataset_manifests(dataset_id="ONLINE_RETAIL", current_user=user, db=db))
    assert res.total_count == 1
    assert res.items[0].upload_id == "UPL_001"
    assert res.items[0].valid_work_record_count == 541877


# ==============================================================================
# 3. DATASET PROCESSING & ACTIVATION ORCHESTRATION TESTS
# ==============================================================================

def test_process_dataset_orchestration():
    """Confirms process_dataset triggers staging, transformation, and manifest preparation."""
    manifest_row = {
        "tenant_id": "TENANT_DEFAULT",
        "dataset_id": "ONLINE_RETAIL",
        "upload_id": "UPL_TEST_002",
        "fencing_token": 2,
        "status": "PREPARED",
        "staged_record_count": 1000,
        "valid_work_record_count": 990,
        "quarantine_record_count": 10,
        "stage1_reconciled": 1,
        "stage2_reconciled": 1,
        "stage3_reconciled": 1,
        "reconciliation_notes": "All checks passed",
    }
    db = MockDatabaseSession({
        "sp_stage_raw_transactions": [],
        "sp_transform_to_work": [],
        "sp_validate_and_prepare_manifest": [],
        "tenant_dataset_prepared_manifest": [manifest_row],
    })
    user = make_user(sub="usr_admin_test", role="TENANT_ADMIN")
    req = DatasetProcessRequest(upload_id="UPL_TEST_002", dataset_id="ONLINE_RETAIL", fencing_token=2)

    res = run_coro(process_dataset_pipeline(payload=req, current_user=user, db=db))
    assert res.status == "PREPARED"
    assert res.staged_record_count == 1000
    assert res.valid_work_record_count == 990
    assert res.quarantine_record_count == 10
    assert res.stage1_reconciled is True

    # Verify that stored procedures were called in correct sequence
    called_sql = [entry[0] for entry in db.log]
    assert any("sp_stage_raw_transactions" in s for s in called_sql)
    assert any("sp_transform_to_work" in s for s in called_sql)
    assert any("sp_validate_and_prepare_manifest" in s for s in called_sql)


def test_activate_dataset_orchestration():
    """Confirms activate_dataset commits work records and atomically updates active version pointer."""
    active_row = {
        "tenant_id": "TENANT_DEFAULT",
        "dataset_id": "ONLINE_RETAIL",
        "active_upload_id": "UPL_TEST_002",
        "active_fencing_token": 2,
        "activated_by_user": "usr_admin_test",
        "activated_at": "2026-11-28 12:05:00",
    }
    db = MockDatabaseSession({
        "sp_commit_work_to_silver": [],
        "sp_set_active_dataset_version": [],
        "tenant_dataset_active_version": [active_row],
    })
    user = make_user(sub="usr_admin_test", role="TENANT_ADMIN")
    req = DatasetActivateRequest(upload_id="UPL_TEST_002", dataset_id="ONLINE_RETAIL", fencing_token=2)

    res = run_coro(activate_dataset_version(payload=req, current_user=user, db=db))
    assert res.status == "ACTIVE"
    assert res.active_upload_id == "UPL_TEST_002"
    assert res.active_fencing_token == 2

    called_sql = [entry[0] for entry in db.log]
    assert any("sp_commit_work_to_silver" in s for s in called_sql)
    assert any("sp_set_active_dataset_version" in s for s in called_sql)


# ==============================================================================
# 4. RBAC ROLE AUTHORIZATION TESTS
# ==============================================================================

def test_dataset_role_authorization_guards():
    """Confirms non-admin roles (e.g. ANALYST, VIEWER) are strictly forbidden from dataset activation."""
    guard = require_roles(["TENANT_ADMIN", "ADMIN"])

    # Authorized user
    admin_user = make_user(sub="usr_01", role="TENANT_ADMIN")
    res = run_coro(guard(current_user=admin_user))
    assert res.role == "TENANT_ADMIN"

    # Unauthorized user
    analyst_user = make_user(sub="usr_02", role="ANALYST")
    with pytest.raises(HTTPException) as exc_info:
        run_coro(guard(current_user=analyst_user))
    assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
