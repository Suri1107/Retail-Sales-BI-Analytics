"""Milestone 11 — Complete Data Persistence Architecture Tests.

Validates:
1. SQL migration 007 and grant script 04 (no surajdb, no Bronze/Silver modifications, 9 tables).
2. User registration, login history, activity audit logs, user preferences, tenant settings.
3. Original dataset file archival, SHA-256 checksums, path traversal protection, and recovery.
4. Saved analytics filter configs and generated CSV report persistence/recovery.
5. Reproducible ML model training (K-Means, Ridge forecast, L2 Logistic propensity, velocity ranker),
   artifact persistence under storage/models/ (isolated to tmp_path), and prediction history.
6. Strict tenant isolation and RBAC enforcement across all persistence endpoints.
"""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
import pytest
from fastapi import HTTPException

from backend.app.api.deps import require_roles
from backend.app.api.v1.endpoints.auth import (
    get_activity_logs,
    get_login_history,
    get_tenant_settings,
    get_user_preferences,
    login_for_access_token,
    register_tenant_user,
    save_user_preferences,
    update_tenant_settings,
    update_tenant_user,
)
from backend.app.core.config import settings
from backend.app.core.security import TokenPayload, hash_password
from backend.app.schemas.persistence import (
    GenerateReportRequest,
    MLTrainRequest,
    SavedAnalyticsConfigCreate,
    TenantSettingsRequest,
    UserPreferencesRequest,
    UserRegisterRequest,
    UserRoleUpdateRequest,
)
from backend.app.services.analytics_persistence_service import AnalyticsPersistenceService
from backend.app.services.dataset_service import DatasetService, _archive_upload_to_disk, _sanitize_filename
from backend.app.services.ml_service import MLService
from backend.app.services.ml_training_service import MLTrainingService


class MockMappingsResult:
    def __init__(self, rows):
        self._rows = rows

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return self._rows


class MockExecuteResult:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return MockMappingsResult(self._rows)

    def scalar(self):
        if self._rows and isinstance(self._rows[0], dict):
            return next(iter(self._rows[0].values()), None)
        return None


class MockPersistenceDB:
    """Async DB mock supporting parameter capture, commit/rollback, and dynamic responders."""

    def __init__(self, responder):
        self.responder = responder
        self.queries = []
        self.committed = 0
        self.rolled_back = 0

    async def execute(self, statement, params=None):
        sql = str(statement)
        self.queries.append((sql, params or {}))
        rows = self.responder(sql, params or {})
        return MockExecuteResult(rows or [])

    async def commit(self):
        self.committed += 1

    async def rollback(self):
        self.rolled_back += 1


def _make_request(host: str = "127.0.0.1", ua: str = "pytest-agent/1.0"):
    req = MagicMock()
    req.client = SimpleNamespace(host=host)
    req.headers = {"user-agent": ua}
    return req


def _make_token(sub: str = "usr_admin", tenant: str = "DEFAULT", role: str = "ADMIN", email: str = "admin@tenant.local") -> TokenPayload:
    return TokenPayload(sub=sub, tenant_id=tenant, role=role, email=email, exp=9999999999, iat=1700000000)


# ==============================================================================
# 1. SQL Migration 007 & Grant 04 Static Safety Verification
# ==============================================================================
def test_migration_007_and_grants_static_safety():
    repo_root = Path(__file__).resolve().parents[2]
    mig_path = repo_root / "sql" / "migrations" / "007_create_persistence_architecture.sql"
    grant_path = repo_root / "sql" / "provisioning" / "04_grant_persistence_tables.sql"

    assert mig_path.exists(), "007_create_persistence_architecture.sql must exist"
    assert grant_path.exists(), "04_grant_persistence_tables.sql must exist"

    mig_sql = mig_path.read_text(encoding="utf-8")
    grant_sql = grant_path.read_text(encoding="utf-8")
    combined_lower = (mig_sql + "\n" + grant_sql).lower()

    # Forbidden database & immutable tables must never be modified or queried here
    assert "surajdb" not in combined_lower
    assert "drop table" not in combined_lower
    assert "truncate" not in combined_lower
    assert "delete from retail_transactions" not in combined_lower
    assert "delete from silver_retail_transactions" not in combined_lower
    assert "alter table retail_transactions" not in combined_lower
    assert "alter table silver_retail_transactions" not in combined_lower

    expected_tables = [
        "app_user_login_history",
        "app_user_activity_logs",
        "app_user_preferences",
        "app_tenant_settings",
        "tenant_dataset_file_archive",
        "analytics_saved_configs",
        "analytics_generated_reports",
        "ml_model_registry",
        "ml_prediction_history",
    ]
    for tbl in expected_tables:
        assert f"CREATE TABLE IF NOT EXISTS {tbl}" in mig_sql
        assert tbl in grant_sql


# ==============================================================================
# 2. User Persistence, Registration, Login History, Audit & Settings Tests
# ==============================================================================
@pytest.mark.asyncio
async def test_login_records_last_login_and_audit_history():
    pw_hash = hash_password("StrongTestPass!2026")

    def responder(sql, params):
        if "FROM app_users u" in sql and "u.user_id" in sql:
            return [{
                "user_id": "usr_01",
                "tenant_id": "DEFAULT",
                "email": "analyst@default.local",
                "password_hash": pw_hash,
                "full_name": "Analyst User",
                "user_role": "ANALYST",
                "is_active": True,
                "tenant_is_active": True,
            }]
        return []

    db = MockPersistenceDB(responder)
    form = SimpleNamespace(username="analyst@default.local", password="StrongTestPass!2026")
    resp = await login_for_access_token(_make_request(), form, db)

    assert resp.access_token
    assert resp.user_id == "usr_01"
    assert resp.tenant_id == "DEFAULT"
    executed_sql = "\n".join(q for q, _ in db.queries)
    assert "UPDATE app_users SET last_login_at" in executed_sql
    assert "INSERT INTO app_user_login_history" in executed_sql
    assert "INSERT INTO app_user_activity_logs" in executed_sql
    assert db.committed >= 1


@pytest.mark.asyncio
async def test_login_bad_password_records_failed_attempt():
    pw_hash = hash_password("StrongTestPass!2026")

    def responder(sql, params):
        if "FROM app_users u" in sql:
            return [{
                "user_id": "usr_01",
                "tenant_id": "DEFAULT",
                "email": "analyst@default.local",
                "password_hash": pw_hash,
                "full_name": "Analyst User",
                "user_role": "ANALYST",
                "is_active": True,
                "tenant_is_active": True,
            }]
        return []

    db = MockPersistenceDB(responder)
    form = SimpleNamespace(username="analyst@default.local", password="WrongPassword!999")
    with pytest.raises(HTTPException) as exc:
        await login_for_access_token(_make_request(), form, db)

    assert exc.value.status_code == 401
    login_inserts = [p for q, p in db.queries if "INSERT INTO app_user_login_history" in q]
    assert len(login_inserts) == 1
    assert login_inserts[0]["login_status"] == "FAILED_CREDENTIALS"


@pytest.mark.asyncio
async def test_register_tenant_user_enforces_tenant_boundary_and_logs_activity():
    def responder(sql, params):
        if "SELECT user_id FROM app_users WHERE email" in sql:
            return []
        return []

    db = MockPersistenceDB(responder)
    admin = _make_token(sub="usr_admin", tenant="ACME", role="ADMIN")
    payload = UserRegisterRequest(
        email="new.analyst@acme-retail.com",
        password="VeryStrong!Pass2026",
        full_name="New Analyst",
        role="ANALYST",
    )
    created = await register_tenant_user(_make_request(), payload, admin, db)
    assert created.tenant_id == "ACME"
    assert created.email == "new.analyst@acme-retail.com"
    assert created.role == "ANALYST"

    inserts = [p for q, p in db.queries if "INSERT INTO app_users" in q]
    assert len(inserts) == 1
    assert inserts[0]["tenant_id"] == "ACME"
    assert inserts[0]["password_hash"] != payload.password
    assert db.committed == 1


@pytest.mark.asyncio
async def test_non_admin_blocked_from_admin_user_registration_rbac():
    checker = require_roles(["ADMIN", "TENANT_ADMIN"])
    analyst = _make_token(role="ANALYST")
    with pytest.raises(HTTPException) as exc:
        await checker(current_user=analyst)
    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_user_update_cross_tenant_returns_404():
    db = MockPersistenceDB(lambda sql, params: [])
    admin = _make_token(tenant="TENANT_A", role="ADMIN")
    with pytest.raises(HTTPException) as exc:
        await update_tenant_user("usr_in_tenant_b", UserRoleUpdateRequest(role="AUDITOR"), _make_request(), admin, db)
    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_login_history_activity_preferences_and_tenant_settings():
    pref_state = {
        "tenant_id": "DEFAULT",
        "user_id": "usr_01",
        "default_tab": "ml-hub",
        "default_date_range": "LAST_90_DAYS",
        "default_sort_by": "net_revenue",
        "filters_json": '{"country":"United Kingdom"}',
        "ui_settings_json": '{"compact":true}',
        "updated_at": "2026-12-04 12:00:00",
    }
    tenant_state = {
        "tenant_id": "DEFAULT",
        "default_currency": "GBP",
        "timezone": "Europe/London",
        "retention_days": 365,
        "max_upload_mb": 50,
        "settings_json": '{"dq_strict":true}',
        "updated_by_user": "usr_admin",
        "updated_at": "2026-12-04 12:00:00",
    }

    def responder(sql, params):
        if "INSERT INTO app_user_preferences" in sql:
            pref_state["default_tab"] = params["default_tab"]
            pref_state["default_date_range"] = params["default_date_range"]
            pref_state["default_sort_by"] = params["default_sort_by"]
            return []
        if "INSERT INTO app_tenant_settings" in sql:
            tenant_state["default_currency"] = params["default_currency"]
            tenant_state["timezone"] = params["timezone"]
            tenant_state["retention_days"] = params["retention_days"]
            tenant_state["max_upload_mb"] = params["max_upload_mb"]
            return []
        if "FROM app_user_login_history" in sql:
            return [{
                "login_id": 10,
                "tenant_id": "DEFAULT",
                "user_id": "usr_01",
                "email": "analyst@default.local",
                "login_status": "SUCCESS",
                "failure_reason": None,
                "ip_address": "127.0.0.1",
                "user_agent": "pytest",
                "logged_at": "2026-12-04 12:00:00",
            }]
        if "FROM app_user_activity_logs" in sql:
            return [{
                "activity_id": 20,
                "tenant_id": "DEFAULT",
                "user_id": "usr_01",
                "user_role": "ANALYST",
                "action_type": "LOGIN",
                "resource_type": "AUTH_SESSION",
                "resource_id": "usr_01",
                "details_json": '{"email":"analyst@default.local"}',
                "ip_address": "127.0.0.1",
                "created_at": "2026-12-04 12:00:00",
            }]
        if "FROM app_user_preferences" in sql:
            return [pref_state]
        if "FROM app_tenant_settings" in sql:
            return [tenant_state]
        return []

    db = MockPersistenceDB(responder)
    analyst = _make_token(sub="usr_01", tenant="DEFAULT", role="ANALYST")
    admin = _make_token(sub="usr_admin", tenant="DEFAULT", role="ADMIN")

    lh = await get_login_history(50, analyst, db)
    assert lh.total_count == 1 and lh.items[0].login_status == "SUCCESS"

    act = await get_activity_logs(50, None, analyst, db)
    assert act.total_count == 1 and act.items[0].details_json == {"email": "analyst@default.local"}

    prefs = await get_user_preferences(analyst, db)
    assert prefs.default_tab == "ml-hub" and prefs.filters_json["country"] == "United Kingdom"

    saved_prefs = await save_user_preferences(
        UserPreferencesRequest(default_tab="reports", default_date_range="ALL_TIME"),
        _make_request(),
        analyst,
        db,
    )
    assert saved_prefs.default_tab == "reports"

    ts = await get_tenant_settings(analyst, db)
    assert ts.timezone == "Europe/London"

    ts_upd = await update_tenant_settings(
        TenantSettingsRequest(default_currency="USD", timezone="UTC", retention_days=180, max_upload_mb=100),
        _make_request(),
        admin,
        db,
    )
    assert ts_upd.default_currency == "USD"


# ==============================================================================
# 3. Dataset Archival, Path Traversal Safety & Upload History Tests
# ==============================================================================
def test_archive_upload_to_disk_sanitizes_traversal_and_computes_sha256(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "STORAGE_ROOT", tmp_path)
    raw_bytes = b"InvoiceNo,StockCode,Quantity,UnitPrice\n536365,85123A,6,2.55\n"
    expected_sha = hashlib.sha256(raw_bytes).hexdigest().lower()

    assert _sanitize_filename("../../../../etc/passwd") == "passwd"
    rel_path, actual_sha = _archive_upload_to_disk(
        tenant_id="TENANT_1",
        dataset_id="ONLINE_RETAIL",
        upload_id="UPL_20261204_ABC123",
        filename="../../../malicious/retail_upload.csv",
        content=raw_bytes,
    )

    assert actual_sha == expected_sha
    saved_file = settings.UPLOAD_ARCHIVE_DIR / rel_path
    assert saved_file.exists()
    assert saved_file.read_bytes() == raw_bytes
    assert settings.UPLOAD_ARCHIVE_DIR.resolve() in saved_file.resolve().parents


@pytest.mark.asyncio
async def test_dataset_upload_history_and_archive_recovery(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "STORAGE_ROOT", tmp_path)
    raw = b"InvoiceNo,StockCode\n500001,22423\n"
    rel_path, sha = _archive_upload_to_disk("DEFAULT", "ONLINE_RETAIL", "UPL_99", "sample.csv", raw)

    def responder(sql, params):
        if "FROM tenant_dataset_upload_registry" in sql:
            return [{
                "tenant_id": "DEFAULT",
                "dataset_id": "ONLINE_RETAIL",
                "upload_id": "UPL_99",
                "fencing_token": 1,
                "upload_source_type": "CSV",
                "source_file_name": "sample.csv",
                "source_file_size_bytes": len(raw),
                "created_at": "2026-12-04 10:00:00",
                "status": "ACTIVE",
                "staged_record_count": 1,
                "valid_work_record_count": 1,
                "quarantine_record_count": 0,
                "activated_at": "2026-12-04 10:01:00",
                "storage_relative_path": rel_path,
                "file_sha256": sha,
                "uploaded_by_user": "usr_admin",
            }]
        if "FROM tenant_dataset_file_archive" in sql:
            if params.get("tenant_id") == "DEFAULT" and params.get("upload_id") == "UPL_99":
                return [{"original_file_name": "sample.csv", "storage_relative_path": rel_path}]
            return []
        return []

    db = MockPersistenceDB(responder)
    history = await DatasetService.list_upload_history(db, "DEFAULT", "ONLINE_RETAIL")
    assert history.total_count == 1
    assert history.items[0].archive_available is True
    assert history.items[0].file_sha256 == sha

    recovered_path, fname = await DatasetService.resolve_archived_file(db, "DEFAULT", "UPL_99")
    assert fname == "sample.csv"
    assert recovered_path.read_bytes() == raw

    # Cross-tenant isolation: OTHER_TENANT must receive 404
    with pytest.raises(HTTPException) as exc:
        await DatasetService.resolve_archived_file(db, "OTHER_TENANT", "UPL_99")
    assert exc.value.status_code == 404


# ==============================================================================
# 4. Analytics Saved Configs & Report Snapshot Persistence Tests
# ==============================================================================
@pytest.mark.asyncio
async def test_analytics_saved_configs_and_report_generation(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "STORAGE_ROOT", tmp_path)

    def responder(sql, params):
        if "FROM analytics_saved_configs" in sql:
            return [{
                "config_id": 7,
                "tenant_id": "DEFAULT",
                "user_id": "usr_analyst",
                "config_name": "UK High Value Filter",
                "section_tab": "countries",
                "filters_json": '{"country":"United Kingdom","min_revenue":1000}',
                "is_shared": True,
                "created_at": "2026-12-04 11:00:00",
                "updated_at": "2026-12-04 11:00:00",
            }]
        if "FROM v_gold_sales_overview" in sql:
            return [{
                "total_orders": 18536,
                "total_customers": 4339,
                "guest_orders": 1400,
                "total_units_sold": 5176450,
                "gross_sales": 9747747.93,
                "credit_note_refunds": 896812.49,
                "net_sales": 8850935.44,
                "average_order_value": 477.50,
                "return_rate_pct": 9.20,
            }]
        if "FROM tenant_dataset_active_version" in sql:
            return [{"active_upload_id": "BOOTSTRAP_V1", "active_fencing_token": 1}]
        if "FROM v_gold_data_quality_metrics" in sql:
            return [{
                "total_staged_records": 541909,
                "quarantined_records_count": 32,
                "missing_customer_id_count": 135080,
                "missing_description_count": 1454,
                "zero_unit_price_count": 2515,
                "negative_quantity_count": 10624,
            }]
        return []

    db = MockPersistenceDB(responder)

    cfg = await AnalyticsPersistenceService.save_config(
        db,
        tenant_id="DEFAULT",
        user_id="usr_analyst",
        user_role="ANALYST",
        payload=SavedAnalyticsConfigCreate(
            config_name="UK High Value Filter",
            section_tab="countries",
            filters_json={"country": "United Kingdom", "min_revenue": 1000},
            is_shared=True,
        ),
    )
    assert cfg.config_id == 7
    assert cfg.filters_json["country"] == "United Kingdom"

    report = await AnalyticsPersistenceService.generate_and_persist_report(
        db,
        tenant_id="DEFAULT",
        user_id="usr_analyst",
        user_role="ANALYST",
        payload=GenerateReportRequest(
            report_type="AUDIT_LINEAGE",
            report_title="Q4 Audit Snapshot",
            dataset_id="ONLINE_RETAIL",
        ),
    )
    assert report.download_available is True
    assert report.active_upload_id == "BOOTSTRAP_V1"
    assert report.snapshot_metrics_json["net_sales"] == 8850935.44
    assert report.snapshot_metrics_json["data_quality"]["total_staged_records"] == 541909

    # Verify generated CSV exists on disk inside REPORT_ARCHIVE_DIR with matching SHA-256
    report_files = list(settings.REPORT_ARCHIVE_DIR.rglob(f"{report.report_id}.csv"))
    assert len(report_files) == 1
    csv_bytes = report_files[0].read_bytes()
    assert hashlib.sha256(csv_bytes).hexdigest().lower() == report.file_sha256
    assert b"net_sales,8850935.44" in csv_bytes


# ==============================================================================
# 5. ML Training, Artifact Persistence & Prediction History Tests
# ==============================================================================
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "model_name,expected_file",
    [
        ("CUSTOMER_SEGMENTATION", "model_artifact.json"),
        ("SALES_FORECAST", "model_artifact.json"),
        ("PURCHASE_PROPENSITY", "model_artifact.json"),
        ("PRODUCT_RECOMMENDATION", "model_artifact.json"),
    ],
)
async def test_reproducible_ml_training_and_artifact_storage(monkeypatch, tmp_path, model_name, expected_file):
    monkeypatch.setattr(settings, "STORAGE_ROOT", tmp_path)

    # Deterministic synthetic Gold-view & temporal rows sufficient for all 4 trainers
    cust_rows = [
        {
            "customer_id": 1000 + i,
            "first_purchase_date": f"2011-05-{(i % 28) + 1:02d}",
            "last_purchase_date": f"2011-11-{(i % 28) + 1:02d}",
            "total_orders": (i % 15) + 1,
            "net_monetary_value": float(-50 if i == 0 else 120 + i * 55),
            "return_rate_pct": float((i % 5) * 2.5),
        }
        for i in range(45)
    ]
    ts_rows = [
        {
            "sales_date": f"2011-{10 + (d // 28):02d}-{(d % 28) + 1:02d}",
            "net_commercial_revenue": float(2000 + d * 80 + (d % 5) * 120),
            "total_invoices": 20 + (d % 7),
        }
        for d in range(56)
    ]
    prod_rows = [
        {
            "stock_code": f"SKU{100 + idx}",
            "description": f"Regency Gift Tea Cup {idx}" if idx % 2 == 0 else f"Vintage Ceramic Vase {idx}",
            "total_quantity_sold": 200 - idx * 5,
            "gross_revenue": float(5500 - idx * 140),
            "total_quantity_refunded": idx % 4,
            "refund_value": float((idx % 4) * 10),
            "net_revenue": float(5000 - idx * 140),
            "orders_count": 100 - idx * 3,
            "average_selling_price": float(12.5 + idx * 0.5),
        }
        for idx in range(25)
    ]
    # Chronological temporal transactions spanning 2011-05-01 .. 2011-11-28 (over 200 days)
    temporal_rows = []
    for cid_idx in range(35):
        cid = 1000 + cid_idx
        for m in (5, 7, 9, 10, 11):
            if (cid_idx + m) % 2 == 0 or m == 5:
                temporal_rows.append({
                    "customer_id": cid,
                    "sales_date": f"2011-{m:02d}-{(cid_idx % 25) + 1:02d}",
                    "commercial_orders": 1 + (cid_idx % 3),
                    "gross_spend": float(150 + cid_idx * 10),
                    "refund_amount": float((cid_idx % 3) * 5),
                    "net_spend": float(140 + cid_idx * 10),
                })

    def responder(sql, params):
        if "SHOW FULL TABLES LIKE 'v_gold_ml_customer_daily_activity'" in sql:
            return [{"Tables_in_retail_sales_db": "v_gold_ml_customer_daily_activity"}]
        if "FROM v_gold_ml_customer_daily_activity" in sql:
            return temporal_rows
        if "FROM tenant_dataset_active_version" in sql:
            return [{"active_upload_id": "BOOTSTRAP_V1", "active_fencing_token": 1}]
        if "FROM v_gold_customer_rfm_segmentation" in sql:
            return cust_rows
        if "FROM v_gold_executive_daily_sales" in sql:
            return ts_rows
        if "FROM v_gold_product_performance" in sql:
            return prod_rows
        if "FROM ml_model_registry" in sql:
            return [{
                "model_version_id": "MDL_TEST_V1",
                "tenant_id": "DEFAULT",
                "model_name": model_name,
                "version_tag": "v1.test",
                "algorithm": "TestAlgo",
                "is_heuristic": False,
                "artifact_relative_path": f"DEFAULT/{model_name}/v1.test/model_artifact.json",
                "artifact_sha256": "abc123",
                "training_dataset_upload_id": "BOOTSTRAP_V1",
                "training_fencing_token": 1,
                "hyperparameters_json": "{}",
                "evaluation_metrics_json": '{"accuracy": 0.91}',
                "training_notes": "pytest run",
                "training_status": "READY",
                "is_active": True,
                "trained_by_user": "usr_admin",
                "trained_at": "2026-12-04 12:30:00",
            }]
        return []

    db = MockPersistenceDB(responder)
    req = MLTrainRequest(model_name=model_name, version_tag="v1.test", activate=True, random_seed=42, n_clusters=4)
    resp = await MLTrainingService.train_and_register(db, "DEFAULT", "usr_admin", "ADMIN", req)

    artifact_dir = settings.MODEL_ARTIFACT_DIR / "DEFAULT" / model_name / "v1.test"
    artifact_file = artifact_dir / expected_file
    manifest_file = artifact_dir / "experiment_manifest.json"
    assert artifact_file.exists(), f"{artifact_file} should be persisted outside Git"
    assert manifest_file.exists(), f"{manifest_file} should track reproducible hyperparameters"

    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    actual_sha = hashlib.sha256(artifact_file.read_bytes()).hexdigest().lower()
    assert manifest["artifact_sha256"] == actual_sha
    assert manifest["random_seed"] == 42
    assert resp.model.training_status == "ACTIVE"
    assert resp.model.is_active is True


@pytest.mark.asyncio
async def test_ml_registry_activation_and_prediction_history_tenant_isolation():
    def responder(sql, params):
        if "SELECT model_version_id, model_name" in sql:
            if params.get("tenant_id") == "DEFAULT" and params.get("mvid") == "MDL_CUSTOM_V2":
                return [{"model_version_id": "MDL_CUSTOM_V2", "model_name": "SALES_FORECAST"}]
            return []
        if "FROM ml_model_registry" in sql:
            return [{
                "model_version_id": "MDL_CUSTOM_V2",
                "tenant_id": "DEFAULT",
                "model_name": "SALES_FORECAST",
                "version_tag": "v2.0",
                "algorithm": "RidgeLagTimeSeries",
                "is_heuristic": False,
                "artifact_relative_path": "DEFAULT/SALES_FORECAST/v2.0/model_artifact.json",
                "artifact_sha256": "deadbeef",
                "training_dataset_upload_id": "BOOTSTRAP_V1",
                "training_fencing_token": 1,
                "hyperparameters_json": '{"alpha":1.0}',
                "evaluation_metrics_json": '{"holdout_r2":0.87}',
                "training_notes": "Ridge lag split",
                "training_status": "READY",
                "is_active": True,
                "trained_by_user": "usr_admin",
                "trained_at": "2026-12-04 12:45:00",
            }]
        if "FROM ml_prediction_history" in sql:
            return [{
                "prediction_id": "PRD_001",
                "tenant_id": "DEFAULT",
                "model_version_id": "MDL_CUSTOM_V2",
                "model_name": "SALES_FORECAST",
                "version_tag": "v2.0",
                "is_heuristic": False,
                "requested_by_user": "usr_analyst",
                "prediction_type": "SALES_FORECAST",
                "input_params_json": '{"horizon_days":30}',
                "output_summary_json": '{"projected_revenue":125000.0}',
                "latency_ms": 14.2,
                "dataset_upload_id": "BOOTSTRAP_V1",
                "dataset_fencing_token": 1,
                "created_at": "2026-12-04 12:50:00",
            }]
        return []

    db = MockPersistenceDB(responder)
    activated = await MLService.activate_model(db, "DEFAULT", "usr_admin", "ADMIN", "MDL_CUSTOM_V2")
    assert activated.is_active is True
    assert activated.model_version_id == "MDL_CUSTOM_V2"

    # Cross-tenant activation blocked
    with pytest.raises(HTTPException) as exc:
        await MLService.activate_model(db, "TENANT_B", "usr_b", "ADMIN", "MDL_CUSTOM_V2")
    assert exc.value.status_code == 404

    hist = await MLService.list_prediction_history(db, "DEFAULT", limit=20)
    assert hist.total_count == 1
    assert hist.items[0].model_version_id == "MDL_CUSTOM_V2"
    assert hist.items[0].is_heuristic is False
