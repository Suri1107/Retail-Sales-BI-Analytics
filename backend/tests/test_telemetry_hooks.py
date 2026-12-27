"""Milestone 20B — Focused unit tests for telemetry helpers, hooks, and endpoint."""

from datetime import date
import json
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
import pytest

from backend.app.api.deps import get_current_active_user
from backend.app.core.database import get_db_session
from backend.app.core.security import create_access_token, decode_access_token
from backend.app.main import app
from backend.app.services.telemetry_service import (
    MAX_SAMPLE_ROWS,
    record_sign_in,
    record_sign_out,
    truncate_ip_prefix,
    upsert_dataset_output_snapshot,
    upsert_tab_open,
)


@pytest.mark.asyncio
async def test_sign_in_out_and_ip_prefix_truncation():
    assert truncate_ip_prefix("192.168.10.42") == "192.168.10.0/24"
    assert truncate_ip_prefix("2001:0db8:85a3:0000:0000:8a2e:0370:7334") == "2001:db8:85a3::/48"
    assert truncate_ip_prefix("unknown") is None

    db = AsyncMock()
    sid = await record_sign_in(
        db,
        user_id="USR_TEST_1",
        tenant_id="WS_TEST_1",
        ip_address="203.0.113.77",
        user_agent="Mozilla/5.0",
    )
    assert sid is not None and sid.startswith("SES_")
    sql_text, params = str(db.execute.call_args.args[0]), db.execute.call_args.args[1]
    assert "INSERT INTO user_auth_sessions" in sql_text
    assert params["ip_prefix"] == "203.0.113.0/24"
    assert params["workspace_id"] == "WS_TEST_1"

    token = create_access_token(
        subject="USR_TEST_1",
        tenant_id="WS_TEST_1",
        role="OPERATOR",
        email="t@example.com",
        sid=sid,
    )
    decoded = decode_access_token(token)
    assert decoded.sid == sid

    ok = await record_sign_out(db, user_id="USR_TEST_1", session_id=sid, reason="MANUAL")
    assert ok is True
    out_sql, out_params = str(db.execute.call_args.args[0]), db.execute.call_args.args[1]
    assert "UPDATE user_auth_sessions" in out_sql
    assert out_params["reason"] == "MANUAL"
    assert out_params["session_id"] == sid


@pytest.mark.asyncio
async def test_tab_open_upsert_deduplication_sql():
    db = AsyncMock()
    ok = await upsert_tab_open(
        db,
        user_id="USR_TEST_1",
        tenant_id="TENANT_DEFAULT",
        tab_key="dashboard",
        subtab_key="overview",
        dwell_ms=4250,
        activity_date=date(2026, 12, 27),
    )
    assert ok is True
    sql_text, params = str(db.execute.call_args.args[0]), db.execute.call_args.args[1]
    assert "ON DUPLICATE KEY UPDATE" in sql_text
    assert "open_count = open_count + 1" in sql_text
    assert "total_dwell_ms = total_dwell_ms + VALUES(total_dwell_ms)" in sql_text
    assert params["dwell_ms"] == 4250
    assert params["tab_key"] == "dashboard"
    assert params["subtab_key"] == "overview"


@pytest.mark.asyncio
async def test_dataset_snapshot_uniqueness_and_25_row_cap():
    db = AsyncMock()
    oversized_samples = [{"invoice_no": f"INV_{i}", "total_amount": float(i)} for i in range(60)]
    snap_id = await upsert_dataset_output_snapshot(
        db,
        user_id="USR_TEST_1",
        tenant_id="WS_TEST_1",
        dataset_version_id="ONLINE_RETAIL:UPL_1:1",
        upload_id="UPL_1",
        filename="sales.csv",
        file_format="CSV",
        file_size_bytes=12345,
        raw_row_count=100,
        silver_row_count=98,
        quarantine_row_count=2,
        date_range_start="2026-01-01",
        date_range_end="2026-12-01",
        total_revenue_gbp=9876.54,
        schema_json=[{"column": "invoice_no", "type": "VARCHAR(64)"}],
        sample_rows_json=oversized_samples,
        kpi_summary_json={"total_revenue_gbp": 9876.54, "total_orders": 50},
        chart_payload_json={"monthly_revenue_series": [{"label": "2026-01", "net_revenue": 100.0, "orders": 2}]},
    )
    assert snap_id is not None and snap_id.startswith("SNP_")
    sql_text, params = str(db.execute.call_args.args[0]), db.execute.call_args.args[1]
    assert "INSERT INTO user_dataset_output_snapshots" in sql_text
    assert "ON DUPLICATE KEY UPDATE" in sql_text
    assert params["dataset_version_id"] == "ONLINE_RETAIL:UPL_1:1"
    stored_samples = json.loads(params["sample_rows_json"])
    assert len(stored_samples) == MAX_SAMPLE_ROWS == 25


@pytest.mark.asyncio
async def test_telemetry_failures_are_non_blocking():
    broken_db = AsyncMock()
    broken_db.execute.side_effect = RuntimeError("simulated DB outage")

    assert await record_sign_in(broken_db, "U1", "T1") is None
    assert await record_sign_out(broken_db, "U1", "S1", reason="MANUAL") is False
    assert await upsert_tab_open(broken_db, "U1", "T1", "dashboard", "overview", 100) is False
    assert await upsert_dataset_output_snapshot(broken_db, "U1", "T1", "D:U:1") is None


def test_tab_open_endpoint_authenticated():
    mock_db = AsyncMock()
    token_payload = decode_access_token(
        create_access_token("USR_TEST_1", "TENANT_DEFAULT", "ANALYST", "a@example.com", sid="SES_ABC")
    )

    async def _override_db():
        yield mock_db

    app.dependency_overrides[get_current_active_user] = lambda: token_payload
    app.dependency_overrides[get_db_session] = _override_db
    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/telemetry/tab-open",
                json={"tab_key": "dashboard", "subtab_key": "cancellations", "dwell_ms": 1500},
            )
            assert resp.status_code == 200
            assert resp.json() == {"recorded": True}
    finally:
        app.dependency_overrides.clear()
