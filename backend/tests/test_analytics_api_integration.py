"""Integration tests for Multi-Tenant Gold Analytics Layer, JWT Auth, and Database Connectivity.

Validates:
1. Secure database connectivity configuration using environment variables (no hardcoded passwords).
2. Complete JWT authentication and dual-mode tenant isolation engine (sp_set/sp_clear lifecycle).
3. Integration testing of all 8 analytics endpoints against schema and business rules.
4. Prevention of cross-tenant data leakage.
5. RBAC role authorization guards.
6. Absolute protection of Bronze data and isolation from surajdb.
"""

import inspect
from typing import Any, Coroutine, Dict, List, Optional
import pytest
from fastapi import HTTPException, status
from sqlalchemy import text

from backend.app.api.deps import (
    get_current_active_user,
    get_current_token_payload,
    get_tenant_db_session,
    require_roles,
)
from backend.app.api.v1.endpoints.analytics import (
    get_cancellations_analysis,
    get_country_performance,
    get_customer_rfm,
    get_daily_sales,
    get_data_quality_metrics,
    get_monthly_sales,
    get_product_performance,
    get_sales_overview,
)
from backend.app.core.config import Settings, settings
from backend.app.core.security import (
    TokenPayload,
    create_access_token,
    decode_access_token,
)
from backend.app.schemas.analytics import (
    CancellationChurnResponse,
    CountryPerformanceResponse,
    CustomerRFMResponse,
    DailySalesResponse,
    DataQualityResponse,
    MonthlySalesResponse,
    ProductPerformanceResponse,
    SalesOverviewResponse,
)


def run_coro(coro: Coroutine[Any, Any, Any]) -> Any:
    """Executes a coroutine chain to completion without event loops or socket dependencies."""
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
    """Simulates SQLAlchemy result.mappings() interface."""
    def __init__(self, rows: List[Dict[str, Any]]):
        self._rows = rows

    def first(self) -> Optional[Dict[str, Any]]:
        return self._rows[0] if self._rows else None

    def all(self) -> List[Dict[str, Any]]:
        return list(self._rows)


class MockResult:
    """Simulates SQLAlchemy CursorResult interface."""
    def __init__(self, rows: List[Dict[str, Any]]):
        self._rows = rows

    def mappings(self) -> MockMappings:
        return MockMappings(self._rows)


class MockDatabaseSession:
    """Mock asynchronous database session capturing executed SQL and parameter bindings."""
    def __init__(self, rows_map: Optional[Dict[str, List[Dict[str, Any]]]] = None):
        self.rows_map = rows_map or {}
        self.log: List[tuple] = []
        self.is_closed = False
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

    async def close(self):
        self.is_closed = True
        self.log.append(("CLOSE", None))

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            await self.rollback()
        await self.close()


# ==============================================================================
# PART 1: DATABASE & ENVIRONMENT CONFIGURATION VALIDATION
# ==============================================================================

def test_database_configuration_and_uri_construction():
    """Confirms that database connectivity is derived strictly from environment variables

    with dedicated connection pooling and secure URL formatting.
    """
    assert settings.MYSQL_USER == "fastapi_app"
    assert settings.MYSQL_DATABASE == "retail_sales_db"
    assert settings.MYSQL_HOST == "localhost"
    assert settings.MYSQL_PORT == 3306

    uri = settings.SQLALCHEMY_DATABASE_URI
    assert uri.startswith("mysql+aiomysql://fastapi_app:")
    assert "@localhost:3306/retail_sales_db?charset=utf8mb4" in uri

    # Connection pool configuration
    assert settings.DB_POOL_SIZE >= 5
    assert settings.DB_MAX_OVERFLOW >= 10
    assert settings.DB_POOL_RECYCLE >= 300
    assert settings.DB_POOL_TIMEOUT >= 10


def test_database_configuration_blocks_surajdb():
    """Confirms that any attempt to configure or point to 'surajdb' is rejected."""
    with pytest.raises(ValueError) as exc_info:
        Settings(MYSQL_DATABASE="surajdb")
    assert "surajdb" in str(exc_info.value).lower()
    assert "CRITICAL SECURITY VIOLATION" in str(exc_info.value)


def test_database_credentials_masked_in_repr():
    """Confirms that passwords and cryptographic secrets are never leaked in string representations."""
    repr_str = repr(settings)
    assert "MYSQL_PASSWORD" not in repr_str
    assert "JWT_SECRET_KEY" not in repr_str
    assert "APP_INTERNAL_SECRET" not in repr_str


# ==============================================================================
# PART 2: JWT AUTHENTICATION & DUAL-MODE TENANT ISOLATION ENGINE
# ==============================================================================

def test_jwt_valid_bearer_token_extraction(test_analyst_token: str, test_tenant_b_analyst_token: str):
    """Verifies that cryptographically signed JWT tokens extract tenant context reliably."""
    payload_eur = run_coro(get_current_token_payload(test_analyst_token))
    user_eur = run_coro(get_current_active_user(payload_eur))
    assert user_eur.tenant_id == "TENANT_EUR"
    assert user_eur.role == "ANALYST"
    assert user_eur.email == "analyst@eur.retailcorp.com"

    payload_usa = run_coro(get_current_token_payload(test_tenant_b_analyst_token))
    user_usa = run_coro(get_current_active_user(payload_usa))
    assert user_usa.tenant_id == "TENANT_USA"
    assert user_usa.email == "analyst@usa.retailcorp.com"


def test_jwt_tampered_signature_rejected():
    """Verifies that modified bearer tokens fail cryptographic verification with HTTP 401."""
    tampered_token = create_access_token("usr_001", "TENANT_EUR", "ANALYST", "a@corp.com") + "TAMPERED"
    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_current_token_payload(tampered_token))
    assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED


def test_jwt_missing_or_empty_token_rejected():
    """Verifies that unauthenticated calls without token receive HTTP 401."""
    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_current_token_payload(""))
    assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED


def test_jwt_empty_tenant_boundary_rejected():
    """Verifies that tokens lacking a valid tenant_id claim are rejected with HTTP 403."""
    empty_tenant_payload = TokenPayload(
        sub="usr_rogue",
        tenant_id="   ",
        role="ANALYST",
        email="rogue@corp.com",
        iat=1700000000,
        exp=1700003600,
    )
    with pytest.raises(HTTPException) as exc_info:
        run_coro(get_current_active_user(empty_tenant_payload))
    assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN


def test_tenant_db_session_lifecycle_hygiene():
    """Verifies that get_tenant_db_session guarantees:

    1. CALL sp_set_app_tenant_context(:tenant_id) on connection checkout.
    2. CALL sp_clear_app_tenant_context() and session close on connection release.
    """
    from unittest.mock import patch

    mock_db = MockDatabaseSession()
    user = TokenPayload(
        sub="usr_01",
        tenant_id="TENANT_EUR",
        role="ANALYST",
        email="a@eur.com",
        iat=1700000000,
        exp=1700003600,
    )

    with patch("backend.app.api.deps.async_session_factory", return_value=mock_db):
        gen = get_tenant_db_session(current_user=user)

        # Checkout step: connection checked out and tenant bound
        session = run_coro(gen.__anext__())
        assert session is mock_db
        assert len(mock_db.log) == 1
        call_stmt, call_params = mock_db.log[0]
        assert "CALL sp_set_app_tenant_context(:tenant_id)" in call_stmt
        assert call_params == {"tenant_id": "TENANT_EUR"}

        # Release step: connection cleaned and returned to pool
        try:
            run_coro(gen.__anext__())
        except StopAsyncIteration:
            pass

        assert any("CALL sp_clear_app_tenant_context()" in entry[0] for entry in mock_db.log)
        assert mock_db.is_committed is True
        assert mock_db.is_closed is True


# ==============================================================================
# PART 3: INTEGRATION TESTING ALL 8 ANALYTICS ENDPOINTS
# ==============================================================================

@pytest.fixture
def active_eur_user() -> TokenPayload:
    return TokenPayload(
        sub="usr_analyst_eur",
        tenant_id="TENANT_EUR",
        role="ANALYST",
        email="analyst@eur.retailcorp.com",
        iat=1700000000,
        exp=1700003600,
    )


def test_endpoint_1_sales_overview_populated(active_eur_user: TokenPayload):
    """Endpoint 1: GET /api/v1/analytics/overview (Executive KPI Summary)."""
    mock_row = {
        "tenant_id": "TENANT_EUR",
        "total_orders": 2450,
        "total_customers": 890,
        "guest_orders": 45,
        "total_units_sold": 85000,
        "gross_sales": 250000.00,
        "credit_note_refunds": 7500.00,
        "net_sales": 242500.00,
        "average_order_value": 98.98,
        "return_rate_pct": 3.00,
    }
    db = MockDatabaseSession({"v_gold_sales_overview": [mock_row]})
    response = run_coro(get_sales_overview(current_user=active_eur_user, db=db))

    assert isinstance(response, SalesOverviewResponse)
    assert response.tenant_id == "TENANT_EUR"
    assert response.total_orders == 2450
    assert response.total_customers == 890
    assert response.guest_orders == 45
    assert response.gross_sales == 250000.00
    assert response.credit_note_refunds == 7500.00
    assert response.net_sales == 242500.00
    assert response.average_order_value == 98.98
    assert response.return_rate_pct == 3.00


def test_endpoint_1_sales_overview_empty_tenant(active_eur_user: TokenPayload):
    """Endpoint 1: Returns zero-default KPIs when tenant has no transactions."""
    db = MockDatabaseSession({"v_gold_sales_overview": []})
    response = run_coro(get_sales_overview(current_user=active_eur_user, db=db))

    assert response.tenant_id == "TENANT_EUR"
    assert response.total_orders == 0
    assert response.net_sales == 0.0
    assert response.average_order_value == 0.0


def test_endpoint_2_daily_sales_trends(active_eur_user: TokenPayload):
    """Endpoint 2: GET /api/v1/analytics/daily (Daily Revenue Trends with Filters)."""
    mock_rows = [
        {
            "tenant_id": "TENANT_EUR",
            "sales_date": "2026-11-17",
            "total_invoices": 45,
            "total_customers": 38,
            "total_units_sold": 1200,
            "gross_commercial_revenue": 4500.00,
            "credit_note_refunds": 150.00,
            "net_commercial_revenue": 4350.00,
            "average_order_value": 96.67,
        },
        {
            "tenant_id": "TENANT_EUR",
            "sales_date": "2026-11-16",
            "total_invoices": 40,
            "total_customers": 35,
            "total_units_sold": 1100,
            "gross_commercial_revenue": 4000.00,
            "credit_note_refunds": 100.00,
            "net_commercial_revenue": 3900.00,
            "average_order_value": 97.50,
        },
    ]
    db = MockDatabaseSession({"v_gold_executive_daily_sales": mock_rows})
    response = run_coro(get_daily_sales(
        start_date="2026-11-01",
        end_date="2026-11-17",
        limit=50,
        offset=0,
        current_user=active_eur_user,
        db=db,
    ))

    assert isinstance(response, DailySalesResponse)
    assert response.total_count == 2
    assert response.items[0].sales_date == "2026-11-17"
    assert response.items[0].net_commercial_revenue == 4350.00

    # Verify query filter binding
    executed_sql, params = db.log[0]
    assert "sales_date >= :start_date" in executed_sql
    assert "sales_date <= :end_date" in executed_sql
    assert params["start_date"] == "2026-11-01"
    assert params["end_date"] == "2026-11-17"


def test_endpoint_3_monthly_sales_trends(active_eur_user: TokenPayload):
    """Endpoint 3: GET /api/v1/analytics/monthly (Monthly Aggregated Trends)."""
    mock_rows = [
        {
            "tenant_id": "TENANT_EUR",
            "sales_year": 2026,
            "sales_month": 10,
            "year_month_label": "2026-10",
            "total_invoices": 850,
            "total_customers": 520,
            "total_units_sold": 28000,
            "gross_commercial_revenue": 82000.00,
            "credit_note_refunds": 2400.00,
            "net_commercial_revenue": 79600.00,
            "average_order_value": 93.65,
        },
    ]
    db = MockDatabaseSession({"v_gold_monthly_sales_trends": mock_rows})
    response = run_coro(get_monthly_sales(current_user=active_eur_user, db=db))

    assert isinstance(response, MonthlySalesResponse)
    assert response.total_count == 1
    assert response.items[0].year_month_label == "2026-10"
    assert response.items[0].net_commercial_revenue == 79600.00


def test_endpoint_4_product_performance_velocity(active_eur_user: TokenPayload):
    """Endpoint 4: GET /api/v1/analytics/products (Product Sales, Returns & ASP)."""
    mock_rows = [
        {
            "tenant_id": "TENANT_EUR",
            "stock_code": "85123A",
            "description": "WHITE HANGING HEART T-LIGHT HOLDER",
            "total_quantity_sold": 5400,
            "gross_revenue": 13770.00,
            "total_quantity_refunded": 120,
            "refund_value": 306.00,
            "net_revenue": 13464.00,
            "orders_count": 680,
            "average_selling_price": 2.55,
        },
    ]
    db = MockDatabaseSession({"v_gold_product_performance": mock_rows})
    response = run_coro(get_product_performance(
        limit=25,
        offset=0,
        sort_by="net_revenue",
        current_user=active_eur_user,
        db=db,
    ))

    assert isinstance(response, ProductPerformanceResponse)
    assert response.total_count == 1
    assert response.items[0].stock_code == "85123A"
    assert response.items[0].net_revenue == 13464.00
    assert response.items[0].average_selling_price == 2.55

    # Check sort order clause
    executed_sql, _ = db.log[0]
    assert "ORDER BY net_revenue DESC" in executed_sql


def test_endpoint_5_customer_rfm_segmentation(active_eur_user: TokenPayload):
    """Endpoint 5: GET /api/v1/analytics/customers (RFM & Repeat Customer Analytics)."""
    mock_rows = [
        {
            "tenant_id": "TENANT_EUR",
            "customer_id": 14646,
            "first_purchase_date": "2026-01-10",
            "last_purchase_date": "2026-11-12",
            "total_orders": 35,
            "is_repeat_customer": True,
            "total_units_purchased": 15000,
            "total_monetary_value": 78000.00,
            "total_refunds": 1200.00,
            "net_monetary_value": 76800.00,
            "return_rate_pct": 1.54,
        },
    ]
    db = MockDatabaseSession({"v_gold_customer_rfm_segmentation": mock_rows})
    response = run_coro(get_customer_rfm(
        limit=20,
        offset=0,
        repeat_only=True,
        current_user=active_eur_user,
        db=db,
    ))

    assert isinstance(response, CustomerRFMResponse)
    assert response.total_count == 1
    assert response.items[0].customer_id == 14646
    assert response.items[0].is_repeat_customer is True
    assert response.items[0].net_monetary_value == 76800.00

    executed_sql, _ = db.log[0]
    assert "AND is_repeat_customer = TRUE" in executed_sql


def test_endpoint_6_country_performance(active_eur_user: TokenPayload):
    """Endpoint 6: GET /api/v1/analytics/countries (Geographical Revenue Breakdown)."""
    mock_rows = [
        {
            "tenant_id": "TENANT_EUR",
            "country": "United Kingdom",
            "total_orders": 1850,
            "total_customers": 720,
            "total_units_sold": 72000,
            "gross_revenue": 210000.00,
            "refund_value": 6500.00,
            "net_revenue": 203500.00,
            "average_order_value": 110.00,
        },
        {
            "tenant_id": "TENANT_EUR",
            "country": "Germany",
            "total_orders": 250,
            "total_customers": 85,
            "total_units_sold": 8500,
            "gross_revenue": 25000.00,
            "refund_value": 600.00,
            "net_revenue": 24400.00,
            "average_order_value": 97.60,
        },
    ]
    db = MockDatabaseSession({"v_gold_country_performance": mock_rows})
    response = run_coro(get_country_performance(current_user=active_eur_user, db=db))

    assert isinstance(response, CountryPerformanceResponse)
    assert response.total_count == 2
    assert response.items[0].country == "United Kingdom"
    assert response.items[1].country == "Germany"


def test_endpoint_7_cancellations_and_churn(active_eur_user: TokenPayload):
    """Endpoint 7: GET /api/v1/analytics/cancellations (Credit Notes & Returns Analysis)."""
    mock_rows = [
        {
            "tenant_id": "TENANT_EUR",
            "customer_id": 12346,
            "return_year": 2026,
            "return_month": 11,
            "return_value": 77183.60,
            "return_invoice_count": 1,
            "sale_value": 77183.60,
            "sale_invoice_count": 1,
            "return_rate_pct": 100.00,
            "adjustment_type_note": "COMPLETE_CANCELLATION",
        },
    ]
    db = MockDatabaseSession({"v_gold_cancellation_and_churn_analysis": mock_rows})
    response = run_coro(get_cancellations_analysis(current_user=active_eur_user, db=db))

    assert isinstance(response, CancellationChurnResponse)
    assert response.total_count == 1
    assert response.items[0].customer_id == 12346
    assert response.items[0].return_value == 77183.60
    assert response.items[0].adjustment_type_note == "COMPLETE_CANCELLATION"


def test_endpoint_8_data_quality_metrics(active_eur_user: TokenPayload):
    """Endpoint 8: GET /api/v1/analytics/data-quality (Staging Audit & Quarantine Summary)."""
    mock_rows = [
        {
            "tenant_id": "TENANT_EUR",
            "dataset_id": "ds_retail_prod",
            "upload_id": "up_batch_20261117",
            "total_staged_records": 541909,
            "quarantined_records_count": 48,
            "missing_customer_id_count": 135080,
            "missing_description_count": 1454,
            "zero_unit_price_count": 2515,
            "negative_quantity_count": 10624,
        },
    ]
    db = MockDatabaseSession({"v_gold_data_quality_metrics": mock_rows})
    response = run_coro(get_data_quality_metrics(current_user=active_eur_user, db=db))

    assert isinstance(response, DataQualityResponse)
    assert response.total_count == 1
    assert response.items[0].total_staged_records == 541909
    assert response.items[0].quarantined_records_count == 48
    assert response.items[0].missing_customer_id_count == 135080


# ==============================================================================
# PART 4: CROSS-TENANT ISOLATION GUARANTEE
# ==============================================================================

def test_cross_tenant_session_binding_isolation():
    """Confirms that independent API sessions for different tenants strictly bind

    their own verified tenant identifiers via sp_set_app_tenant_context, preventing
    cross-tenant data leakage.
    """
    from unittest.mock import patch

    session_eur = MockDatabaseSession()
    session_usa = MockDatabaseSession()

    user_eur = TokenPayload(
        sub="usr_eur", tenant_id="TENANT_EUR", role="ANALYST", email="e@eur.com",
        iat=1700000000, exp=1700003600
    )
    user_usa = TokenPayload(
        sub="usr_usa", tenant_id="TENANT_USA", role="ANALYST", email="u@usa.com",
        iat=1700000000, exp=1700003600
    )

    # Execute EUR checkout
    with patch("backend.app.api.deps.async_session_factory", return_value=session_eur):
        gen_eur = get_tenant_db_session(current_user=user_eur)
        run_coro(gen_eur.__anext__())
        eur_call = session_eur.log[0]
        assert eur_call[1] == {"tenant_id": "TENANT_EUR"}

    # Execute USA checkout
    with patch("backend.app.api.deps.async_session_factory", return_value=session_usa):
        gen_usa = get_tenant_db_session(current_user=user_usa)
        run_coro(gen_usa.__anext__())
        usa_call = session_usa.log[0]
        assert usa_call[1] == {"tenant_id": "TENANT_USA"}

    # Confirm complete isolation
    assert eur_call[1]["tenant_id"] != usa_call[1]["tenant_id"]


# ==============================================================================
# PART 5: ROLE-BASED ACCESS CONTROL (RBAC) GUARDS
# ==============================================================================

def test_rbac_guards_permit_authorized_roles(active_eur_user: TokenPayload):
    """Verifies that require_roles permits users with designated roles."""
    guard = require_roles(["ADMIN", "ANALYST"])
    validated_user = run_coro(guard(current_user=active_eur_user))
    assert validated_user.sub == active_eur_user.sub
    assert validated_user.role == "ANALYST"


def test_rbac_guards_reject_unauthorized_roles(active_eur_user: TokenPayload):
    """Verifies that require_roles rejects unauthorized user roles with HTTP 403."""
    admin_only_guard = require_roles(["ADMIN"])
    with pytest.raises(HTTPException) as exc_info:
        run_coro(admin_only_guard(current_user=active_eur_user))
    assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
    assert "Forbidden" in exc_info.value.detail


# ==============================================================================
# PART 6: LIVE INTEGRATION SCRIPT & SECURITY ERROR HANDLING VALIDATION
# ==============================================================================

def test_normalize_mysql_errno_signed_wire_conversion():
    """Verifies that negative 16-bit signed MySQL wire errors normalize to canonical unsigned codes."""
    from scripts.verify_live_mysql_integration import normalize_mysql_errno

    assert normalize_mysql_errno(-20326) == 45210  # sp_set unset context
    assert normalize_mysql_errno(-20323) == 45213  # inactive/nonexistent tenant
    assert normalize_mysql_errno(-20333) == 45203  # blank tenant parameter
    assert normalize_mysql_errno(-20336) == 45200  # unmapped direct user
    assert normalize_mysql_errno(1142) == 1142      # access denied
    assert normalize_mysql_errno(None) is None


def test_verify_expected_mysql_error_validation():
    """Verifies that error validator accepts matching MySQL errors and rejects code or message mismatches."""
    import pymysql
    from scripts.verify_live_mysql_integration import verify_expected_mysql_error

    # Matching case
    matching_err = pymysql.err.InternalError(-20326, "Security Violation: Application tenant context unset on pooled connection.")
    assert verify_expected_mysql_error(
        matching_err, 45210, "Application tenant context unset", "Test Case 1"
    ) is True

    # Code mismatch
    assert verify_expected_mysql_error(
        matching_err, 45299, "Application tenant context unset", "Test Case 2"
    ) is False

    # Message mismatch
    assert verify_expected_mysql_error(
        matching_err, 45210, "Different Message Text", "Test Case 3"
    ) is False

    # Non-MySQL error
    assert verify_expected_mysql_error(
        ValueError("Standard python error"), 45210, "error", "Test Case 4"
    ) is False


def test_live_integration_script_safety_invariants():
    """Verifies that scripts/verify_live_mysql_integration.py adheres to strict safety boundaries."""
    from pathlib import Path
    import re

    script_path = Path("scripts/verify_live_mysql_integration.py")
    assert script_path.exists()
    content = script_path.read_text(encoding="utf-8")

    # surajdb strictly forbidden
    assert "surajdb" in content.lower()
    assert re.search(r'database\s*!=\s*"retail_sales_db"', content)

    # All 10 views audited
    from scripts.verify_live_mysql_integration import EXPECTED_10_GOLD_VIEWS, RESTRICTED_BASE_TABLES
    assert len(EXPECTED_10_GOLD_VIEWS) == 10
    assert len(RESTRICTED_BASE_TABLES) == 4
    assert "retail_transactions" in RESTRICTED_BASE_TABLES
    assert "silver_retail_transactions" in RESTRICTED_BASE_TABLES

    # Zero hardcoded passwords
    assert not re.search(r"password\s*=\s*['\"][^'\"]{4,}['\"]", content, re.IGNORECASE)


def test_inspect_tenants_directory_discovery():
    """Verifies that inspect_tenants_directory dynamically discovers active tenants

    and correctly handles empty or inactive tenant configurations.
    """
    from scripts.verify_live_mysql_integration import inspect_tenants_directory

    class MockCursor:
        def __init__(self, rows):
            self.rows = rows
            self._single_row = None

        def execute(self, stmt, params=None):
            if "WHERE tenant_id = " in stmt and params:
                t_id = params[0]
                matched = [r for r in self.rows if r[0] == t_id]
                self._single_row = matched[0] if matched else None
            else:
                self._single_row = None

        def fetchall(self):
            return self.rows

        def fetchone(self):
            return self._single_row

    # Scenario 1: Active registered tenant exists
    c1 = MockCursor([("TENANT_DEFAULT", "Primary Commercial Tenant", True, "2026-01-01")])
    t_id, t_name, all_t = inspect_tenants_directory(c1)
    assert t_id == "TENANT_DEFAULT"
    assert t_name == "Primary Commercial Tenant"
    assert len(all_t) == 1

    # Scenario 2: app_tenants is completely empty
    c2 = MockCursor([])
    t_id_empty, t_name_empty, all_t_empty = inspect_tenants_directory(c2)
    assert t_id_empty is None
    assert t_name_empty is None
    assert len(all_t_empty) == 0

    # Scenario 3: app_tenants has only inactive tenant
    c3 = MockCursor([("TENANT_INACTIVE", "Deactivated Tenant", False, "2026-01-01")])
    t_id_inact, _, all_t_inact = inspect_tenants_directory(c3)
    assert t_id_inact is None
    assert len(all_t_inact) == 1


def test_initialize_default_tenant_script_schema_validation():
    """Validates sql/provisioning/03_initialize_default_tenant.sql:

    1. Strictly targets retail_sales_db.app_tenants and no other table.
    2. Uses WHERE NOT EXISTS (SELECT 1 ... WHERE tenant_id = 'TENANT_DEFAULT').
    3. Contains zero UPDATE or ON DUPLICATE KEY UPDATE clauses (never modifies existing records).
    4. Conforms to app_tenants schema column definitions.
    5. Contains zero references to surajdb or retail_transactions.
    """
    from pathlib import Path
    import re

    script_path = Path("sql/provisioning/03_initialize_default_tenant.sql")
    assert script_path.exists(), "03_initialize_default_tenant.sql must exist."
    content = script_path.read_text(encoding="utf-8")

    # Target database check
    assert "USE retail_sales_db" in content
    assert "surajdb" not in content.lower()

    # Confirm only app_tenants is referenced for modification
    assert "INSERT INTO app_tenants" in content
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE)\b.*?\bretail_transactions\b", content, re.IGNORECASE)
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE)\b.*?\bsilver_retail_transactions\b", content, re.IGNORECASE)

    # Confirm conditional check: WHERE NOT EXISTS
    assert re.search(r"WHERE\s+NOT\s+EXISTS\s*\(\s*SELECT\s+1\s+FROM\s+app_tenants\s+WHERE\s+tenant_id\s*=\s*'TENANT_DEFAULT'\s*\)", content, re.IGNORECASE)

    # Confirm NO update clauses (never update, rename, or reactivate)
    assert not re.search(r"\bUPDATE\b", content, re.IGNORECASE)
    assert "ON DUPLICATE KEY" not in content.upper()



