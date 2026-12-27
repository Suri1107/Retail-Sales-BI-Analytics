"""Milestone 20C — Unit & RBAC tests for Admin User 360° read-only endpoints."""

from unittest.mock import AsyncMock, MagicMock

from fastapi.testclient import TestClient

from backend.app.api.deps import get_current_active_user, require_platform_owner
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app


def _make_mapping_result(rows=None, first_row=None, scalar_val=None):
    res = MagicMock()
    mapping = MagicMock()
    mapping.all.return_value = rows if rows is not None else []
    mapping.first.return_value = first_row
    res.mappings.return_value = mapping
    res.scalar.return_value = scalar_val
    return res


def test_non_owner_rbac_returns_403_on_all_user360_endpoints():
    analyst = decode_access_token(
        create_access_token("USR_ANALYST", "TENANT_DEFAULT", "ANALYST", "analyst@example.com")
    )
    ws_operator = decode_access_token(
        create_access_token("USR_WS", "WS_PRIVATE_1", "OPERATOR", "owner@example.com")
    )

    async def _override_db():
        yield AsyncMock()

    app.dependency_overrides[get_db_session] = _override_db
    endpoints = [
        "/api/v1/admin/user360/overview",
        "/api/v1/admin/user360/users",
        "/api/v1/admin/user360/users/USR_1",
        "/api/v1/admin/user360/users/USR_1/datasets/D:U:1/output",
        "/api/v1/admin/user360/sessions",
        "/api/v1/admin/user360/datasets",
        "/api/v1/admin/user360/activity",
        "/api/v1/admin/user360/system-health",
    ]
    try:
        with TestClient(app) as client:
            for user in (analyst, ws_operator):
                app.dependency_overrides[get_current_active_user] = lambda u=user: u
                for ep in endpoints:
                    resp = client.get(ep)
                    assert resp.status_code == 403, f"Expected 403 for {user.role} on {ep}, got {resp.status_code}"
    finally:
        app.dependency_overrides.clear()


def test_users_endpoint_returns_strictly_one_row_per_user_id():
    owner = decode_access_token(
        create_access_token(
            "USR_OWNER", "TENANT_DEFAULT", "ADMIN", "owner@retailbi.local", is_platform_owner=True, mfa_verified=True
        )
    )
    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _make_mapping_result(scalar_val=2),
        _make_mapping_result(
            rows=[
                {
                    "user_id": "USR_A",
                    "email": "a@example.com",
                    "full_name": "Alice Analyst",
                    "user_role": "ANALYST",
                    "tenant_id": "TENANT_DEFAULT",
                    "is_active": 1,
                    "is_online": 1,
                    "session_count": 4,
                    "last_sign_in": "2026-12-27 10:00:00",
                    "last_sign_out": None,
                    "dataset_count": 2,
                    "total_tab_opens": 18,
                },
                {
                    "user_id": "USR_B",
                    "email": "b@example.com",
                    "full_name": "Bob Operator",
                    "user_role": "OPERATOR",
                    "tenant_id": "WS_BOB",
                    "is_active": 1,
                    "is_online": 0,
                    "session_count": 1,
                    "last_sign_in": "2026-12-26 12:00:00",
                    "last_sign_out": "2026-12-26 12:30:00",
                    "dataset_count": 1,
                    "total_tab_opens": 5,
                },
            ]
        ),
    ]

    async def _override_db():
        yield mock_db

    app.dependency_overrides[require_platform_owner] = lambda: owner
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/admin/user360/users")
            assert resp.status_code == 200
            data = resp.json()
            assert data["total_count"] == 2
            ids = [item["user_id"] for item in data["items"]]
            assert ids == ["USR_A", "USR_B"]
            assert len(ids) == len(set(ids))
            assert data["items"][0]["is_online"] is True
            assert data["items"][0]["session_count"] == 4
            assert data["items"][0]["dataset_count"] == 2
            # Verify SQL uses GROUP BY user_id subqueries (no cartesian row multiplication)
            users_sql = str(mock_db.execute.call_args_list[1].args[0])
            assert users_sql.count("GROUP BY user_id") >= 3
    finally:
        app.dependency_overrides.clear()


def test_dataset_output_endpoint_returns_snapshot_and_logs_audit():
    owner = decode_access_token(
        create_access_token(
            "USR_OWNER", "TENANT_DEFAULT", "ADMIN", "owner@retailbi.local", is_platform_owner=True, mfa_verified=True
        )
    )
    snapshot_row = {
        "snapshot_id": "SNP_123",
        "user_id": "USR_B",
        "tenant_id": "WS_BOB",
        "dataset_version_id": "ONLINE_RETAIL:UPL_1:1",
        "upload_id": "UPL_1",
        "filename": "bob_sales.csv",
        "file_format": "CSV",
        "file_size_bytes": 4096,
        "raw_row_count": 50,
        "silver_row_count": 48,
        "quarantine_row_count": 2,
        "date_range_start": "2026-01-01",
        "date_range_end": "2026-06-30",
        "total_revenue_gbp": 1234.56,
        "captured_at": "2026-12-27 11:00:00",
        "schema_json": '[{"column": "invoice_no", "type": "VARCHAR(64)"}]',
        "sample_rows_json": '[{"invoice_no": "536365", "total_amount": 15.3}]',
        "kpi_summary_json": '{"total_revenue_gbp": 1234.56, "total_orders": 12}',
        "chart_payload_json": '{"monthly_revenue_series": [{"label": "2026-01", "net_revenue": 500.0, "orders": 5}]}',
    }
    mock_db = AsyncMock()
    mock_db.execute.side_effect = [
        _make_mapping_result(first_row=snapshot_row),
        _make_mapping_result(),  # INSERT INTO admin_telemetry_audit
    ]

    async def _override_db():
        yield mock_db

    app.dependency_overrides[require_platform_owner] = lambda: owner
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.get("/api/v1/admin/user360/users/USR_B/datasets/ONLINE_RETAIL:UPL_1:1/output")
            assert resp.status_code == 200
            body = resp.json()
            assert body["snapshot_id"] == "SNP_123"
            assert body["schema_json"] == [{"column": "invoice_no", "type": "VARCHAR(64)"}]
            assert body["sample_rows_json"] == [{"invoice_no": "536365", "total_amount": 15.3}]
            assert body["kpi_summary_json"]["total_revenue_gbp"] == 1234.56
            assert body["chart_payload_json"]["monthly_revenue_series"][0]["label"] == "2026-01"

            # Verify audit insert + commit happened
            audit_sql = str(mock_db.execute.call_args_list[1].args[0])
            audit_params = mock_db.execute.call_args_list[1].args[1]
            assert "INSERT INTO admin_telemetry_audit" in audit_sql
            assert "VIEW_DATASET_OUTPUT" in audit_sql
            assert audit_params["admin_user_id"] == "USR_OWNER"
            assert audit_params["target_user_id"] == "USR_B"
            assert "ONLINE_RETAIL:UPL_1:1" in audit_params["meta_json"]
            mock_db.commit.assert_awaited_once()
    finally:
        app.dependency_overrides.clear()
