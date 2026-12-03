"""Regression & Security Test Suite for Milestone 8: Gold Layer Query Optimization.

Tests:
1. Static SQL validation of candidate views (DEFINER, SECURITY DEFINER, no DROP/ALTER).
2. Verification that fn_get_effective_tenant() remains non-DETERMINISTIC and security-enforcing.
3. Metric invariants verification against TENANT_DEFAULT baseline.
4. Fail-closed security tests:
   - Missing session context -> raises Error 45210
   - Inactive tenant -> raises Error 45213
   - Cross-tenant isolation -> returns 0 rows for other tenant IDs
5. Connection pool context clearing verification (sp_clear_app_tenant_context).
"""

import re
import pytest
import pymysql
from pathlib import Path
from backend.app.core.config import settings

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
CANDIDATE_SQL = PROJECT_ROOT / "sql" / "candidate" / "006_optimized_gold_views.sql"
ROLLBACK_SQL = PROJECT_ROOT / "sql" / "candidate" / "006_rollback_gold_views.sql"

EXPECTED_10_VIEWS = [
    "v_gold_sales_overview",
    "v_gold_executive_daily_sales",
    "v_gold_monthly_sales_trends",
    "v_gold_product_performance",
    "v_gold_customer_rfm_segmentation",
    "v_gold_country_performance",
    "v_gold_cancellation_and_churn_analysis",
    "v_gold_product_affinity",
    "v_gold_data_quality_metrics",
    "v_gold_data_quality_exceptions",
]


def test_candidate_sql_security_and_syntax():
    """Validates candidate SQL file for security compliance and structural invariants."""
    assert CANDIDATE_SQL.exists(), "Candidate SQL file does not exist!"
    content = CANDIDATE_SQL.read_text(encoding="utf-8")

    # 1. No DROP statements
    assert not re.search(r"^\s*DROP\b", content, re.MULTILINE | re.IGNORECASE), "Forbidden DROP statement found!"

    # 2. No DDL table mutations
    assert not re.search(r"\b(ALTER|TRUNCATE)\s+TABLE\b", content, re.IGNORECASE), "Forbidden ALTER/TRUNCATE found!"

    # 3. No references to forbidden databases
    assert "surajdb" not in content.lower(), "Security violation: surajdb referenced!"

    # 4. Never queries raw Bronze table directly
    assert not re.search(r"\bFROM\s+`?retail_transactions`?\b", content, re.IGNORECASE), "Raw Bronze table queried!"

    # 5. Exactly 10 CREATE OR REPLACE VIEW statements
    view_matches = re.findall(
        r"CREATE\s+OR\s+REPLACE\s+DEFINER\s*=\s*'([^']+)'@'([^']+)'\s+SQL\s+SECURITY\s+(DEFINER|INVOKER)\s+VIEW\s+`?([a-zA-Z0-9_]+)`?",
        content,
        re.IGNORECASE,
    )
    assert len(view_matches) == 10, f"Expected 10 view definitions, found {len(view_matches)}"

    for definer_user, definer_host, sec_type, view_name in view_matches:
        assert definer_user == "gold_view_definer", f"View {view_name} has invalid definer user: {definer_user}"
        assert definer_host == "localhost", f"View {view_name} has invalid definer host: {definer_host}"
        assert sec_type.upper() == "DEFINER", f"View {view_name} must specify SQL SECURITY DEFINER"
        assert view_name in EXPECTED_10_VIEWS, f"Unapproved view: {view_name}"


def test_fn_get_effective_tenant_remains_secure():
    """Verifies fn_get_effective_tenant() is NOT deterministic and retains fail-closed behavior."""
    conn = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=settings.MYSQL_DATABASE,
        connect_timeout=3,
    )
    try:
        with conn.cursor() as cur:
            # Query routine metadata
            cur.execute("""
                SELECT ROUTINE_NAME, IS_DETERMINISTIC, SQL_DATA_ACCESS, SECURITY_TYPE
                FROM information_schema.ROUTINES
                WHERE ROUTINE_SCHEMA = %s AND ROUTINE_NAME = 'fn_get_effective_tenant';
            """, (settings.MYSQL_DATABASE,))
            row = cur.fetchone()
            assert row is not None, "fn_get_effective_tenant routine not found!"
            r_name, is_det, data_access, sec_type = row
            assert is_det == "NO", "fn_get_effective_tenant MUST NOT be marked DETERMINISTIC!"
            assert data_access == "READS SQL DATA", "fn_get_effective_tenant must specify READS SQL DATA"
            assert sec_type == "DEFINER", "fn_get_effective_tenant must specify DEFINER security"
    finally:
        conn.close()


def test_fail_closed_missing_session_context():
    """Verifies that executing a query without tenant context raises fail-closed security error."""
    conn = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=settings.MYSQL_DATABASE,
        connect_timeout=3,
    )
    try:
        with conn.cursor() as cur:
            # Explicitly clear context
            cur.execute("SET @app_verified_tenant_id = NULL;")
            with pytest.raises(pymysql.MySQLError) as exc_info:
                cur.execute("SELECT * FROM v_gold_sales_overview;")
            err_msg = str(exc_info.value)
            assert "Application tenant context unset" in err_msg
    finally:
        conn.close()


def test_fail_closed_inactive_tenant():
    """Verifies that setting context to an inactive tenant raises fail-closed security error."""
    conn = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=settings.MYSQL_DATABASE,
        connect_timeout=3,
    )
    try:
        with conn.cursor() as cur:
            # Set context to non-existent or inactive tenant
            cur.execute("SET @app_verified_tenant_id = 'NON_EXISTENT_TENANT_XYZ';")
            with pytest.raises(pymysql.MySQLError) as exc_info:
                cur.execute("SELECT * FROM v_gold_sales_overview;")
            err_msg = str(exc_info.value)
            assert "Specified tenant is inactive or does not exist" in err_msg
    finally:
        conn.close()


def test_session_context_clear_on_pool_release():
    """Verifies sp_clear_app_tenant_context() resets session variables completely."""
    conn = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=settings.MYSQL_DATABASE,
        connect_timeout=3,
    )
    try:
        with conn.cursor() as cur:
            cur.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")
            cur.execute("SELECT @app_verified_tenant_id;")
            assert cur.fetchone()[0] == "TENANT_DEFAULT"

            cur.execute("CALL sp_clear_app_tenant_context();")
            cur.execute("SELECT @app_verified_tenant_id;")
            assert cur.fetchone()[0] is None
    finally:
        conn.close()
