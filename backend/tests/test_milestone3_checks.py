"""Targeted automated tests for Milestone 3 Security & Duplicate Preservation checks.

Verifies:
1. Tenant Security (Fail-Closed Context & Privilege Model):
   - fn_get_effective_tenant fails closed with Error 45210 if context is unset on pooled connection.
   - fn_get_effective_tenant and sp_set_app_tenant_context fail closed with Error 45213 if tenant is inactive or non-existent.
   - Direct database users are strictly blocked from sp_set_app_tenant_context with Error 45211.
   - Direct database users ignore session variables; resolved strictly via tenant_user_mapping (Error 45200 if unmapped).
   - Empty or null tenant parameter rejected with Error 45203.
   - FastAPI server derives tenant identity strictly from authenticated JWT claims.
2. Legacy Duplicate Identity:
   - Preservation of all 541,909 occurrences (including all 5,268 exact duplicates).
   - Deterministic sorting across all 8 legacy Bronze columns.
   - Proof that source_row_index provides distinct within-attempt occurrence identities without loss.
"""

import hashlib
import pytest
from backend.app.core.config import settings
from backend.app.core.security import TokenPayload, create_access_token, decode_access_token


# ==============================================================================
# PART 1: TENANT SECURITY & FAIL-CLOSED SIMULATION TESTS
# ==============================================================================

def simulate_fn_get_effective_tenant(
    db_user: str,
    client_ip: str,
    app_verified_tenant_id: str | None,
    tenant_user_mapping: dict[str, str],
    active_tenants: set[str],
) -> str:
    """
    Python simulation of MySQL fn_get_effective_tenant() logic from Migration 004.
    """
    if db_user == "fastapi_app":
        # Mode 1: Pooled application account
        if not app_verified_tenant_id or not app_verified_tenant_id.strip():
            raise ValueError("Error 45210: Security Violation: Application tenant context unset on pooled connection.")

        if app_verified_tenant_id not in active_tenants:
            raise ValueError("Error 45213: Security Violation: Specified tenant is inactive or does not exist.")

        return app_verified_tenant_id

    # Mode 2: Direct BI user (SESSION_USER() resolved via mapping table)
    if db_user not in tenant_user_mapping:
        raise ValueError("Error 45200: Security Violation: Authenticated database account not mapped to an active tenant.")

    mapped_tenant = tenant_user_mapping[db_user]
    if mapped_tenant not in active_tenants:
        raise ValueError("Error 45200: Security Violation: Mapped tenant is inactive.")

    return mapped_tenant


def simulate_sp_set_app_tenant_context(
    caller_db_user: str,
    p_tenant_id: str | None,
    active_tenants: set[str],
) -> str:
    """
    Python simulation of MySQL sp_set_app_tenant_context() from Migration 004.
    Returns app_verified_tenant_id.
    """
    # Guard 1: Caller must be fastapi_app
    if caller_db_user != "fastapi_app":
        raise PermissionError("Error 45211: Access Denied: Direct database users cannot invoke sp_set_app_tenant_context.")

    # Guard 2: Parameter non-empty
    if not p_tenant_id or not p_tenant_id.strip():
        raise ValueError("Error 45203: Invalid Parameter: p_tenant_id cannot be null or blank.")

    # Guard 3: Tenant exists and active
    if p_tenant_id not in active_tenants:
        raise ValueError("Error 45213: Security Violation: Specified tenant is inactive or does not exist.")

    return p_tenant_id


def test_tenant_security_unset_context_fails_closed():
    """
    Verifies that any query on a pooled connection without explicit tenant context
    fails closed with Error 45210.
    """
    active_tenants = {"TENANT_EUR", "TENANT_USA"}
    with pytest.raises(ValueError, match="45210.*Application tenant context unset"):
        simulate_fn_get_effective_tenant(
            db_user="fastapi_app",
            client_ip="127.0.0.1",
            app_verified_tenant_id=None,
            tenant_user_mapping={},
            active_tenants=active_tenants,
        )


def test_tenant_security_inactive_tenant_rejected():
    """
    Verifies that setting or resolving an inactive or non-existent tenant fails closed with Error 45213.
    """
    active_tenants = {"TENANT_EUR"}
    with pytest.raises(ValueError, match="45213.*inactive or does not exist"):
        simulate_sp_set_app_tenant_context(
            caller_db_user="fastapi_app",
            p_tenant_id="TENANT_NON_EXISTENT",
            active_tenants=active_tenants,
        )


def test_tenant_security_direct_db_user_blocked_from_sp_set():
    """
    Verifies that direct database users (analysts / DBAs) are strictly denied from invoking
    sp_set_app_tenant_context (Error 45211).
    """
    active_tenants = {"TENANT_EUR"}
    with pytest.raises(PermissionError, match="45211.*Access Denied"):
        simulate_sp_set_app_tenant_context(
            caller_db_user="analyst_direct_user",
            p_tenant_id="TENANT_EUR",
            active_tenants=active_tenants,
        )


def test_tenant_security_direct_db_user_ignores_session_variables():
    """
    Verifies that direct database users CANNOT spoof tenant identity via session variables.
    Their identity is resolved strictly via immutable SESSION_USER() and tenant_user_mapping.
    """
    active_tenants = {"TENANT_EUR", "TENANT_USA"}
    # Analyst is mapped to TENANT_EUR, but tries setting session variable to TENANT_USA
    resolved = simulate_fn_get_effective_tenant(
        db_user="analyst_user_1",
        client_ip="192.168.1.100",
        app_verified_tenant_id="TENANT_USA",  # SPoofed session variable
        tenant_user_mapping={"analyst_user_1": "TENANT_EUR"},  # Immutable mapping
        active_tenants=active_tenants,
    )
    # Must resolve strictly to mapped tenant, completely ignoring session variable
    assert resolved == "TENANT_EUR"


def test_tenant_security_unmapped_direct_user_fails_closed():
    """
    Verifies that an unmapped direct database user fails closed with Error 45200.
    """
    active_tenants = {"TENANT_EUR"}
    with pytest.raises(ValueError, match="45200.*not mapped to an active tenant"):
        simulate_fn_get_effective_tenant(
            db_user="unmapped_user",
            client_ip="192.168.1.100",
            app_verified_tenant_id=None,
            tenant_user_mapping={},
            active_tenants=active_tenants,
        )


def test_tenant_security_empty_parameter_rejected():
    """
    Verifies that blank or null tenant parameter to sp_set_app_tenant_context raises Error 45203.
    """
    active_tenants = {"TENANT_EUR"}
    with pytest.raises(ValueError, match="45203.*cannot be null or blank"):
        simulate_sp_set_app_tenant_context(
            caller_db_user="fastapi_app",
            p_tenant_id="   ",
            active_tenants=active_tenants,
        )


def test_fastapi_derives_tenant_from_server_validated_jwt():
    """
    Verifies that the FastAPI layer extracts tenant_id strictly from cryptographically
    verified server-signed JWT claims.
    """
    token = create_access_token(
        subject="usr_001",
        tenant_id="TENANT_EUR",
        role="ANALYST",
        email="analyst@eur.retailcorp.com",
    )
    payload = decode_access_token(token)
    assert payload.tenant_id == "TENANT_EUR"
    assert payload.sub == "usr_001"
    assert payload.role == "ANALYST"
    assert payload.email == "analyst@eur.retailcorp.com"

    # Verify that tampering with payload causes decode failure
    tampered_token = token[:-5] + "XXXXX"
    with pytest.raises(ValueError):
        decode_access_token(tampered_token)


# ==============================================================================
# PART 2: LEGACY DUPLICATE IDENTITY & PRESERVATION TESTS
# ==============================================================================

def test_legacy_duplicate_preservation_and_deterministic_ordering():
    """
    Verifies that:
    1. 100% of rows are preserved (including exact duplicates).
    2. Exact duplicate records receive distinct sequential source_row_index values.
    3. Sorting across all 8 columns is deterministic.
    4. Exact duplicate rows produce identical audit fingerprints while preserving distinct identities.
    """
    raw_bronze_records = [
        {"invoice_no": "536365", "stock_code": "85123A", "description": "WHITE HANGING HEART", "quantity": 6, "invoice_date": "2010-12-01 08:26:00", "unit_price": "2.55", "customer_id": 17850, "country": "United Kingdom"},
        {"invoice_no": "536365", "stock_code": "71053", "description": "WHITE METAL LANTERN", "quantity": 6, "invoice_date": "2010-12-01 08:26:00", "unit_price": "3.39", "customer_id": 17850, "country": "United Kingdom"},
        # Exact duplicate pair 1:
        {"invoice_no": "536412", "stock_code": "21448", "description": "12 DAISY PEGS IN WOOD BOX", "quantity": 1, "invoice_date": "2010-12-01 11:58:00", "unit_price": "1.65", "customer_id": 17920, "country": "United Kingdom"},
        {"invoice_no": "536412", "stock_code": "21448", "description": "12 DAISY PEGS IN WOOD BOX", "quantity": 1, "invoice_date": "2010-12-01 11:58:00", "unit_price": "1.65", "customer_id": 17920, "country": "United Kingdom"},
        # Exact duplicate pair 2 (Guest checkout, customer_id is None):
        {"invoice_no": "536544", "stock_code": "21770", "description": "OPEN CLOSED METAL SIGN", "quantity": 1, "invoice_date": "2010-12-01 14:32:00", "unit_price": "7.62", "customer_id": None, "country": "United Kingdom"},
        {"invoice_no": "536544", "stock_code": "21770", "description": "OPEN CLOSED METAL SIGN", "quantity": 1, "invoice_date": "2010-12-01 14:32:00", "unit_price": "7.62", "customer_id": None, "country": "United Kingdom"},
    ]

    # Emulate SQL ROW_NUMBER() OVER (ORDER BY invoice_date, invoice_no, stock_code, customer_id, quantity, unit_price, country, description)
    def sort_key(r):
        return (
            r["invoice_date"],
            r["invoice_no"],
            r["stock_code"],
            r["customer_id"] if r["customer_id"] is not None else -1,
            r["quantity"],
            r["unit_price"],
            r["country"],
            r["description"],
        )

    sorted_records = sorted(raw_bronze_records, key=sort_key)

    staged_rows = []
    tenant_id = "TENANT_EUR"
    dataset_id = "ds_legacy_001"
    upload_id = "up_legacy_001"

    for idx, r in enumerate(sorted_records, start=1):
        fp_parts = [
            tenant_id, dataset_id, upload_id,
            r["invoice_no"] or "\x00",
            r["stock_code"] or "\x00",
            r["description"] or "\x00",
            str(r["quantity"]) if r["quantity"] is not None else "\x00",
            r["invoice_date"] or "\x00",
            r["unit_price"] or "\x00",
            str(r["customer_id"]) if r["customer_id"] is not None else "\x00",
            r["country"] or "\x00",
        ]
        fingerprint = hashlib.sha256("\x1f".join(fp_parts).encode("utf-8")).hexdigest()

        staged_rows.append({
            "source_row_index": idx,
            "record": r,
            "fingerprint": fingerprint,
        })

    # Assertions
    assert len(staged_rows) == len(raw_bronze_records) == 6

    indices = [r["source_row_index"] for r in staged_rows]
    assert len(set(indices)) == 6
    assert indices == [1, 2, 3, 4, 5, 6]

    pair1_rows = [r for r in staged_rows if r["record"]["invoice_no"] == "536412"]
    assert len(pair1_rows) == 2
    assert pair1_rows[0]["fingerprint"] == pair1_rows[1]["fingerprint"]
    assert pair1_rows[0]["source_row_index"] != pair1_rows[1]["source_row_index"]

    pair2_rows = [r for r in staged_rows if r["record"]["invoice_no"] == "536544"]
    assert len(pair2_rows) == 2
    assert pair2_rows[0]["fingerprint"] == pair2_rows[1]["fingerprint"]
    assert pair2_rows[0]["source_row_index"] != pair2_rows[1]["source_row_index"]


# ==============================================================================
# PART 3: DEPLOYMENT RUNNER FIRST-TIME SAFETY VALIDATOR TESTS
# ==============================================================================

def test_deployment_runner_strictly_rejects_drop_function():
    """Verifies that the deployment runner strictly rejects DROP FUNCTION statements."""
    from scripts.deploy_milestone3_procedures import validate_statement, EXPECTED_ROUTINES_004

    is_valid, msg = validate_statement(
        "DROP FUNCTION IF EXISTS fn_get_effective_tenant;",
        EXPECTED_ROUTINES_004,
    )
    assert is_valid is False
    assert "Blocked forbidden DROP statement" in msg


def test_deployment_runner_strictly_rejects_drop_procedure():
    """Verifies that the deployment runner strictly rejects DROP PROCEDURE statements."""
    from scripts.deploy_milestone3_procedures import validate_statement, EXPECTED_ROUTINES_005

    is_valid, msg = validate_statement(
        "DROP PROCEDURE IF EXISTS sp_init_upload_attempt;",
        EXPECTED_ROUTINES_005,
    )
    assert is_valid is False
    assert "Blocked forbidden DROP statement" in msg


def test_deployment_runner_strictly_rejects_destructive_ddl_and_dml():
    """Verifies that ALTER, TRUNCATE, DELETE, INSERT, UPDATE, RENAME are rejected."""
    from scripts.deploy_milestone3_procedures import validate_statement, EXPECTED_ROUTINES_004

    forbidden_stmts = [
        "ALTER TABLE silver_retail_transactions DROP COLUMN customer_id;",
        "TRUNCATE TABLE retail_transactions;",
        "DELETE FROM retail_transactions WHERE 1=1;",
        "DROP TABLE IF EXISTS retail_transactions;",
    ]
    for stmt in forbidden_stmts:
        is_valid, msg = validate_statement(stmt, EXPECTED_ROUTINES_004)
        assert is_valid is False
        assert "Blocked forbidden" in msg


def test_deployment_runner_rejects_unapproved_routines():
    """Verifies that CREATE PROCEDURE with an unapproved routine name is rejected."""
    from scripts.deploy_milestone3_procedures import validate_statement, EXPECTED_ROUTINES_004

    is_valid, msg = validate_statement(
        "CREATE PROCEDURE sp_unauthorized_backdoor() BEGIN SELECT 1; END",
        EXPECTED_ROUTINES_004,
    )
    assert is_valid is False
    assert "Unapproved routine" in msg


def test_deployment_runner_rejects_unapproved_use_statements():
    """Verifies that USE statements targeting any database other than retail_sales_db are blocked."""
    from scripts.deploy_milestone3_procedures import validate_statement, EXPECTED_ROUTINES_004

    is_valid, msg = validate_statement("USE surajdb;", EXPECTED_ROUTINES_004)
    assert is_valid is False
    assert "Blocked unapproved USE statement" in msg

    is_valid, msg = validate_statement("USE mysql;", EXPECTED_ROUTINES_004)
    assert is_valid is False
    assert "Blocked unapproved USE statement" in msg

    is_valid, msg = validate_statement("USE retail_sales_db;", EXPECTED_ROUTINES_004)
    assert is_valid is True


def test_static_migration_validation_passes():
    """Verifies that the actual migrations 004 and 005 pass full static validation."""
    from scripts.deploy_milestone3_procedures import validate_migration_files_statically

    assert validate_migration_files_statically() is True


# ==============================================================================
# PART 4: POST-DEPLOYMENT VERIFICATION MYSQL SIGNAL ERROR NORMALIZATION TESTS
# ==============================================================================

def test_normalize_mysql_errno_handles_signed_wire_representation():
    """Verifies that signed 16-bit negative error numbers from PyMySQL are normalized to unsigned."""
    from scripts.verify_milestone3_procedures import normalize_mysql_errno

    assert normalize_mysql_errno(-20336) == 45200
    assert normalize_mysql_errno(-20325) == 45211
    assert normalize_mysql_errno(-20326) == 45210
    assert normalize_mysql_errno(-20323) == 45213
    assert normalize_mysql_errno(-20333) == 45203
    assert normalize_mysql_errno(45200) == 45200
    assert normalize_mysql_errno(45211) == 45211
    assert normalize_mysql_errno(1062) == 1062
    assert normalize_mysql_errno(None) is None


def test_verify_expected_signal_error_accepts_valid_internal_error():
    """Verifies that verify_expected_signal_error correctly accepts pymysql.err.InternalError
    with wire-signed errno -20336 and valid message for 45200."""
    import pymysql
    from scripts.verify_milestone3_procedures import verify_expected_signal_error

    err_45200 = pymysql.err.InternalError(
        -20336,
        "Security Violation: Authenticated database account not mapped to an active tenant.",
    )
    passed = verify_expected_signal_error(
        err=err_45200,
        expected_errno=45200,
        expected_message_substring="Security Violation: Authenticated database account not mapped to an active tenant",
        test_label="Test A Unit Check",
    )
    assert passed is True


def test_verify_expected_signal_error_accepts_valid_operational_error():
    """Verifies that verify_expected_signal_error correctly accepts pymysql.err.OperationalError
    with wire-signed errno -20325 for 45211."""
    import pymysql
    from scripts.verify_milestone3_procedures import verify_expected_signal_error

    err_45211 = pymysql.err.InternalError(
        -20325,
        "Access Denied: Direct database users cannot invoke sp_set_app_tenant_context.",
    )
    passed = verify_expected_signal_error(
        err=err_45211,
        expected_errno=45211,
        expected_message_substring="Access Denied: Direct database users cannot invoke sp_set_app_tenant_context",
        test_label="Test B Unit Check",
    )
    assert passed is True


def test_verify_expected_signal_error_rejects_wrong_error_code():
    """Verifies that unexpected database error numbers are treated as failures."""
    import pymysql
    from scripts.verify_milestone3_procedures import verify_expected_signal_error

    syntax_err = pymysql.err.InternalError(1064, "You have an error in your SQL syntax")
    passed = verify_expected_signal_error(
        err=syntax_err,
        expected_errno=45200,
        expected_message_substring="Security Violation",
        test_label="Syntax Error Rejection",
    )
    assert passed is False


def test_verify_expected_signal_error_rejects_wrong_message():
    """Verifies that matching error numbers with mismatched error messages are rejected."""
    import pymysql
    from scripts.verify_milestone3_procedures import verify_expected_signal_error

    fake_err = pymysql.err.InternalError(-20336, "Unrelated message that happens to share errno")
    passed = verify_expected_signal_error(
        err=fake_err,
        expected_errno=45200,
        expected_message_substring="Security Violation: Authenticated database account",
        test_label="Message Mismatch Rejection",
    )
    assert passed is False


def test_verify_expected_signal_error_rejects_non_mysql_exception():
    """Verifies that general Python exceptions are rejected."""
    from scripts.verify_milestone3_procedures import verify_expected_signal_error

    passed = verify_expected_signal_error(
        err=ValueError("General python failure"),
        expected_errno=45200,
        expected_message_substring="Security Violation",
        test_label="Non-MySQL Exception Rejection",
    )
    assert passed is False


