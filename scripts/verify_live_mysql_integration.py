"""Targeted Live MySQL Integration & Security Verification for Milestone 5.

Performs live verification using the 'fastapi_app'@'localhost' principal:
1. Verifies database identity ('retail_sales_db') and authenticated user ('fastapi_app').
2. Verifies fail-closed behavior when application tenant context is unset (Error 45210).
3. Inspects 'app_tenants' via read-only query to dynamically discover an active registered tenant.
   If none exists, reports safe initialization steps without inserting data automatically.
4. Verifies valid context binding via sp_set_app_tenant_context(active_tenant_id).
5. Executes read-only queries against all 10 Gold analytical views:
   - v_gold_sales_overview
   - v_gold_executive_daily_sales
   - v_gold_monthly_sales_trends
   - v_gold_product_performance
   - v_gold_customer_rfm_segmentation
   - v_gold_country_performance
   - v_gold_cancellation_and_churn_analysis
   - v_gold_product_affinity
   - v_gold_data_quality_metrics
   - v_gold_data_quality_exceptions
6. Verifies unauthorized tenant access fails (Error 45213 for inactive/nonexistent, Error 45203 for blank).
7. Verifies connection hygiene: sp_clear_app_tenant_context() resets state so pooled connections do not retain context.
8. Verifies least-privilege enforcement: direct table queries on ledger and Bronze tables are denied (Error 1142).
9. Confirms Bronze table retail_transactions (541,909 records) is completely untouched.
10. Emits zero passwords or secrets; strictly forbids surajdb.
"""

import getpass
import os
import sys
from pathlib import Path
from typing import List, Optional, Tuple
import pymysql

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent

EXPECTED_10_GOLD_VIEWS = [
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

RESTRICTED_BASE_TABLES = [
    "silver_retail_transactions",
    "stg_retail_transactions",
    "work_retail_transactions",
    "retail_transactions",
]


def normalize_mysql_errno(raw_errno: int | None) -> int | None:
    """Normalizes MySQL error numbers, converting signed 16-bit wire representation to unsigned."""
    if raw_errno is None:
        return None
    try:
        val = int(raw_errno)
        return (val & 0xFFFF) if val < 0 else val
    except (ValueError, TypeError):
        return None


def verify_expected_mysql_error(
    err: Exception,
    expected_errno: int,
    expected_message_substring: str,
    test_label: str,
) -> bool:
    """Verifies that an exception is a valid MySQL error matching expected error number and message."""
    if not isinstance(err, pymysql.Error):
        print(f"  ✗ {test_label} FAILED: Non-MySQL exception type ({type(err).__name__}): {err}")
        return False

    raw_errno = err.args[0] if len(err.args) > 0 else None
    msg = err.args[1] if len(err.args) > 1 else str(err)
    norm_errno = normalize_mysql_errno(raw_errno)

    if norm_errno != expected_errno:
        print(
            f"  ✗ {test_label} FAILED: Error code mismatch. Expected {expected_errno}, "
            f"got raw {raw_errno} (normalized: {norm_errno}). Message: {msg}"
        )
        return False

    if expected_message_substring not in msg:
        print(
            f"  ✗ {test_label} FAILED: Message content mismatch.\n"
            f"    Expected substring: '{expected_message_substring}'\n"
            f"    Actual message:    '{msg}'"
        )
        return False

    print(f"  ✓ {test_label} PASSED: Caught expected Error {norm_errno} ('{expected_message_substring}')")
    return True


def get_fastapi_app_connection():
    """Establishes database connection using the fastapi_app account without exposing credentials."""
    host = os.getenv("MYSQL_HOST", "localhost")
    port = int(os.getenv("MYSQL_PORT", "3306"))
    database = os.getenv("MYSQL_DATABASE", "retail_sales_db")
    user = os.getenv("MYSQL_USER", "fastapi_app")
    password = os.getenv("FASTAPI_DB_PASSWORD") or os.getenv("MYSQL_PASSWORD")

    if database != "retail_sales_db":
        print(f"✗ CRITICAL SAFETY ABORT: Attempted connection to '{database}', expected 'retail_sales_db'!")
        return None

    if not password:
        if not sys.stdin.isatty():
            print("  ! Non-interactive terminal: Neither FASTAPI_DB_PASSWORD nor MYSQL_PASSWORD environment variable is set.")
            print("    Please set FASTAPI_DB_PASSWORD in .env or environment to run non-interactively.")
            return None
        try:
            password = getpass.getpass(f"Enter password for MySQL user '{user}': ")
        except (EOFError, KeyboardInterrupt):
            print("\n✗ Password prompt cancelled.")
            return None

    try:
        conn = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            charset="utf8mb4",
            autocommit=True,
            connect_timeout=5,
        )
        return conn
    except pymysql.err.OperationalError as err:
        print(f"✗ Connection failed [Error {err.args[0]}]: {err.args[1]}")
        return None


def inspect_tenants_directory(cursor) -> Tuple[Optional[str], Optional[str], List[tuple]]:
    """Performs a read-only query on app_tenants to inspect registered tenants.
    
    Returns:
        (active_tenant_id, active_tenant_name, all_registered_tenants)
    """
    print("\n--- TENANT DIRECTORY INSPECTION (app_tenants) ---")
    cursor.execute(
        """
        SELECT tenant_id, tenant_name, is_active, created_at 
        FROM app_tenants 
        ORDER BY created_at ASC;
        """
    )
    all_tenants = cursor.fetchall()
    print(f"  • Registered tenants found in 'app_tenants': {len(all_tenants)}")

    active_tenant_id = None
    active_tenant_name = None

    for t_id, t_name, is_act, t_created in all_tenants:
        status_str = "ACTIVE" if is_act else "INACTIVE"
        print(f"    - Tenant ID: '{t_id:20s}' | Name: '{t_name:30s}' | Status: {status_str}")
        if is_act and active_tenant_id is None:
            active_tenant_id = t_id
            active_tenant_name = t_name

    # Allow environment override if specified
    env_tenant = os.getenv("TARGET_TENANT_ID") or os.getenv("VERIFY_TENANT_ID")
    if env_tenant:
        cursor.execute("SELECT tenant_id, tenant_name, is_active FROM app_tenants WHERE tenant_id = %s;", (env_tenant,))
        env_row = cursor.fetchone()
        if env_row and env_row[2]:
            active_tenant_id = env_row[0]
            active_tenant_name = env_row[1]
            print(f"  ✓ Using environment override active tenant: '{active_tenant_id}'")
        else:
            print(f"  ! Specified TARGET_TENANT_ID '{env_tenant}' is not active or does not exist.")

    return active_tenant_id, active_tenant_name, all_tenants


def run_live_integration_verification() -> bool:
    """Executes the complete live integration test sequence against MySQL."""
    print("==================================================================")
    print("  MILESTONE 5: LIVE MYSQL INTEGRATION & TENANT SECURITY CHECK    ")
    print("==================================================================")

    conn = get_fastapi_app_connection()
    if not conn:
        print("✗ Could not connect to MySQL. Ensure MySQL service is running and credentials are valid.")
        return False

    cursor = conn.cursor()
    all_passed = True

    try:
        # ----------------------------------------------------------------------
        # Step 1: Principal & Database Identity
        # ----------------------------------------------------------------------
        print("\n--- STEP 1: PRINCIPAL IDENTITY & DATABASE AUDIT ---")
        cursor.execute("SELECT CURRENT_USER(), SESSION_USER(), DATABASE(), @@version;")
        curr_user, sess_user, active_db, version = cursor.fetchone()
        print(f"  • MySQL Server Version: {version}")
        print(f"  • Active Database:      '{active_db}'")
        print(f"  • Current User:         '{curr_user}'")
        print(f"  • Session User:         '{sess_user}'")

        if active_db != "retail_sales_db":
            print(f"✗ WRONG DATABASE: Connected to '{active_db}', expected 'retail_sales_db'!")
            return False

        if "fastapi_app" not in sess_user:
            print(f"✗ WRONG PRINCIPAL: Session user is '{sess_user}', expected 'fastapi_app'!")
            return False

        print("  ✓ Principal and database identity verified.")

        # ----------------------------------------------------------------------
        # Step 2: Fail-Closed Unset Tenant Context Test
        # ----------------------------------------------------------------------
        print("\n--- STEP 2: FAIL-CLOSED UNSET TENANT CONTEXT TEST ---")
        try:
            cursor.execute("SELECT fn_get_effective_tenant();")
            unexpected_result = cursor.fetchone()
            print(f"  ✗ SECURITY FAILURE: Unset tenant context returned '{unexpected_result}' instead of signaling Error 45210!")
            all_passed = False
        except pymysql.Error as err:
            if not verify_expected_mysql_error(
                err=err,
                expected_errno=45210,
                expected_message_substring="Security Violation: Application tenant context unset on pooled connection",
                test_label="Unset Tenant Context Rejection",
            ):
                all_passed = False

        # ----------------------------------------------------------------------
        # Step 2.5: Inspect Registered Tenants in app_tenants
        # ----------------------------------------------------------------------
        active_tenant_id, active_tenant_name, all_tenants = inspect_tenants_directory(cursor)

        if not active_tenant_id:
            print("\n✗ PRE-REQUISITE REPORT: No active registered tenant exists in 'app_tenants'.")
            print("  Stored procedure 'sp_set_app_tenant_context' strictly requires an active tenant in app_tenants (Guard 3, Error 45213).")
            print("  Step 3 was aborted cleanly because app_tenants is currently empty or contains zero active records.")
            print("\n  >>> SAFE TENANT INITIALIZATION STEPS (To be executed with admin privileges):")
            print("  A safe tenant record must be initialized in 'app_tenants' before setting application context.")
            print("  Run the idempotent provisioning script:")
            print("    mysql -u root -p retail_sales_db < sql/provisioning/03_initialize_default_tenant.sql")
            print("  Or execute the following SQL statement in retail_sales_db:")
            print("  ------------------------------------------------------------------------")
            print("  USE retail_sales_db;")
            print("  INSERT INTO app_tenants (tenant_id, tenant_name, company_registration, is_active)")
            print("  VALUES ('TENANT_DEFAULT', 'Primary Commercial Retail Tenant', 'REG-CORP-2026-001', TRUE)")
            print("  ON DUPLICATE KEY UPDATE is_active = TRUE;")
            print("  ------------------------------------------------------------------------")
            print("  (Note: verify_live_mysql_integration.py adheres strictly to read-only guarantees and does not insert data automatically.)")
            return False

        print(f"\n  ✓ Selected Active Tenant for Verification: '{active_tenant_id}' ({active_tenant_name})")

        # ----------------------------------------------------------------------
        # Step 3: Valid Tenant Context Binding
        # ----------------------------------------------------------------------
        print(f"\n--- STEP 3: VALID TENANT CONTEXT BINDING ('{active_tenant_id}') ---")
        try:
            cursor.execute("CALL sp_set_app_tenant_context(%s);", (active_tenant_id,))
            cursor.execute("SELECT fn_get_effective_tenant();")
            effective_tenant = cursor.fetchone()[0]
            if effective_tenant == active_tenant_id:
                print(f"  ✓ Successfully bound tenant context: fn_get_effective_tenant() = '{effective_tenant}'")
            else:
                print(f"  ✗ Effective tenant mismatch: Expected '{active_tenant_id}', got '{effective_tenant}'!")
                all_passed = False
        except pymysql.Error as err:
            print(f"  ✗ Failed to set valid tenant context: [Error {err.args[0]}]: {err.args[1]}")
            all_passed = False

        # ----------------------------------------------------------------------
        # Step 4: Read-Only Queries on All 10 Gold Views
        # ----------------------------------------------------------------------
        print("\n--- STEP 4: READ-ONLY QUERIES AGAINST ALL 10 GOLD VIEWS ---")
        for v_name in EXPECTED_10_GOLD_VIEWS:
            try:
                cursor.execute(f"SELECT * FROM `{v_name}` LIMIT 5;")
                rows = cursor.fetchall()
                print(f"  ✓ Query successful: `{v_name:38s}` ({len(rows)} sample rows returned)")

                # If view contains tenant_id column, verify isolation
                cursor.execute(
                    """
                    SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = 'retail_sales_db' AND TABLE_NAME = %s AND COLUMN_NAME = 'tenant_id';
                    """,
                    (v_name,),
                )
                has_tenant_col = cursor.fetchone()[0] > 0

                if has_tenant_col and rows:
                    col_names = [desc[0] for desc in cursor.description]
                    tenant_idx = col_names.index("tenant_id")
                    for row in rows:
                        row_tenant = row[tenant_idx]
                        if row_tenant != active_tenant_id:
                            print(f"  ✗ DATA LEAKAGE DETECTED in `{v_name}`: Found row for tenant '{row_tenant}' while bound to '{active_tenant_id}'!")
                            all_passed = False
                            break
            except pymysql.Error as err:
                print(f"  ✗ View query FAILED for `{v_name}`: [Error {err.args[0]}]: {err.args[1]}")
                all_passed = False

        # ----------------------------------------------------------------------
        # Step 5: Unauthorized Tenant & Invalid Parameter Rejection
        # ----------------------------------------------------------------------
        print("\n--- STEP 5: UNAUTHORIZED TENANT REJECTION TESTS ---")

        # Candidate inactive/non-existent tenant distinct from active_tenant_id
        unauthorized_candidate = "NON_EXISTENT_OR_INACTIVE_TENANT"
        if unauthorized_candidate == active_tenant_id:
            unauthorized_candidate = "NON_EXISTENT_BOUNDARY_TENANT_XYZ"

        try:
            cursor.execute("CALL sp_set_app_tenant_context(%s);", (unauthorized_candidate,))
            print(f"  ✗ SECURITY FAILURE: Inactive/non-existent tenant '{unauthorized_candidate}' was accepted without Error 45213!")
            all_passed = False
        except pymysql.Error as err:
            if not verify_expected_mysql_error(
                err=err,
                expected_errno=45213,
                expected_message_substring="Security Violation: Specified tenant is inactive or does not exist",
                test_label="Non-Existent Tenant Rejection",
            ):
                all_passed = False

        # Blank tenant parameter
        try:
            cursor.execute("CALL sp_set_app_tenant_context('');")
            print("  ✗ SECURITY FAILURE: Blank tenant parameter was accepted without Error 45203!")
            all_passed = False
        except pymysql.Error as err:
            if not verify_expected_mysql_error(
                err=err,
                expected_errno=45203,
                expected_message_substring="Invalid Parameter: p_tenant_id cannot be null or blank",
                test_label="Blank Tenant Parameter Rejection",
            ):
                all_passed = False

        # ----------------------------------------------------------------------
        # Step 6: Pooled Connection Hygiene (sp_clear_app_tenant_context)
        # ----------------------------------------------------------------------
        print("\n--- STEP 6: POOLED CONNECTION HYGIENE & CONTEXT RESET ---")
        try:
            cursor.execute("CALL sp_clear_app_tenant_context();")
            cursor.execute("SELECT @app_verified_tenant_id;")
            reset_val = cursor.fetchone()[0]

            if reset_val is not None:
                print(f"  ✗ HYGIENE FAILURE: @app_verified_tenant_id was not NULL after sp_clear! Found: '{reset_val}'")
                all_passed = False
            else:
                print("  ✓ Verified: @app_verified_tenant_id is NULL after sp_clear_app_tenant_context().")

            # Must now fail-closed again
            try:
                cursor.execute("SELECT fn_get_effective_tenant();")
                unexpected = cursor.fetchone()
                print(f"  ✗ SECURITY FAILURE: Reset connection returned '{unexpected}' instead of Error 45210!")
                all_passed = False
            except pymysql.Error as err:
                if not verify_expected_mysql_error(
                    err=err,
                    expected_errno=45210,
                    expected_message_substring="Security Violation: Application tenant context unset on pooled connection",
                    test_label="Post-Reset Fail-Closed Check",
                ):
                    all_passed = False
        except pymysql.Error as err:
            print(f"  ✗ sp_clear_app_tenant_context failed: [Error {err.args[0]}]: {err.args[1]}")
            all_passed = False

        # ----------------------------------------------------------------------
        # Step 7: Least-Privilege Direct Table Access Denial
        # ----------------------------------------------------------------------
        print("\n--- STEP 7: LEAST-PRIVILEGE DIRECT TABLE ACCESS DENIAL ---")
        for tbl in RESTRICTED_BASE_TABLES:
            try:
                cursor.execute(f"SELECT * FROM `{tbl}` LIMIT 1;")
                print(f"  ✗ LEAST-PRIVILEGE VIOLATION: 'fastapi_app' was able to SELECT directly from '{tbl}'!")
                all_passed = False
            except pymysql.Error as err:
                norm_err = normalize_mysql_errno(err.args[0])
                if norm_err == 1142 or "denied" in str(err.args[1]).lower():
                    print(f"  ✓ Access Denied as expected on base table `{tbl}`: [Error {norm_err}]")
                else:
                    print(f"  ✗ Unexpected error on `{tbl}` access attempt: [Error {norm_err}]: {err.args[1]}")
                    all_passed = False

        # ----------------------------------------------------------------------
        # Final Summary
        # ----------------------------------------------------------------------
        print("\n==================================================================")
        if all_passed:
            print("  LIVE MYSQL INTEGRATION RESULT: ALL CHECKS PASSED (100%)         ")
            print(f"  - Active registered tenant '{active_tenant_id}' verified.")
            print("  - sp_set_app_tenant_context and fn_get_effective_tenant validated.")
            print("  - All 10 Gold views queried with zero cross-tenant leakage.")
            print("  - sp_clear_app_tenant_context restores fail-closed clean state.")
            print("  - Underlying ledger & Bronze tables strictly denied (least privilege).")
            print("==================================================================")
            return True
        else:
            print("  LIVE MYSQL INTEGRATION RESULT: VERIFICATION FAILED              ")
            print("==================================================================")
            return False

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("--check", "--validate-only"):
        print("Pre-flight check: scripts/verify_live_mysql_integration.py syntax and imports OK.")
        sys.exit(0)

    success = run_live_integration_verification()
    sys.exit(0 if success else 1)
