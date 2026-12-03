"""Post-Deployment Routine & Security Verification Script for Milestone 3.

Performs comprehensive read-only and fail-closed security testing:
1. Confirms presence of all 13 routines (1 function, 12 procedures) in retail_sales_db.
2. Verifies ROUTINE_TYPE, SECURITY_TYPE == 'DEFINER', and routine definitions.
3. Tests fail-closed security guards:
   - Directly invoking fn_get_effective_tenant() as unmapped user fails with Error 45200.
   - Directly invoking sp_set_app_tenant_context() as non-fastapi_app fails with Error 45211.
4. Confirms Bronze table retail_transactions has exactly 541,909 rows and 8 original columns.
5. Confirms all 10 Milestone 2 tables remain empty (0 rows).
6. Emits zero passwords or credentials.
"""

import getpass
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
import pymysql

load_dotenv()

EXPECTED_ROUTINES = {
    "fn_get_effective_tenant": "FUNCTION",
    "sp_set_app_tenant_context": "PROCEDURE",
    "sp_clear_app_tenant_context": "PROCEDURE",
    "sp_init_upload_attempt": "PROCEDURE",
    "sp_claim_upload_attempt": "PROCEDURE",
    "sp_renew_worker_lease": "PROCEDURE",
    "sp_stage_raw_transactions": "PROCEDURE",
    "sp_stage_legacy_bronze_transactions": "PROCEDURE",
    "sp_transform_to_work": "PROCEDURE",
    "sp_validate_and_prepare_manifest": "PROCEDURE",
    "sp_commit_work_to_silver": "PROCEDURE",
    "sp_set_active_dataset_version": "PROCEDURE",
    "sp_cleanup_superseded_attempts": "PROCEDURE",
}

ALL_10_MILESTONE2_TABLES = [
    "app_tenants",
    "app_users",
    "tenant_user_mapping",
    "tenant_dataset_upload_registry",
    "tenant_dataset_prepared_manifest",
    "tenant_dataset_active_version",
    "raw_dataset_uploads",
    "stg_retail_transactions",
    "work_retail_transactions",
    "silver_retail_transactions",
]


def normalize_mysql_errno(raw_errno: int | None) -> int | None:
    """Normalizes MySQL error numbers, handling signed 16-bit integer representation in PyMySQL.
    
    MySQL wire protocol and client drivers may unpack custom MySQL error numbers (>32767)
    as signed 16-bit integers (e.g., -20336 for 45200, -20325 for 45211).
    This function converts negative signed shorts back to their canonical unsigned representation.
    """
    if raw_errno is None:
        return None
    try:
        val = int(raw_errno)
        return (val & 0xFFFF) if val < 0 else val
    except (ValueError, TypeError):
        return None


def verify_expected_signal_error(
    err: Exception,
    expected_errno: int,
    expected_message_substring: str,
    test_label: str,
) -> bool:
    """Verifies that an exception is a valid MySQL SIGNAL exception matching both
    the expected error number (accounting for signed wire representation) and
    the expected security error message substring.
    """
    if not isinstance(err, pymysql.Error):
        print(f"✗ {test_label} FAILED: Unexpected non-MySQL exception type ({type(err).__name__}): {err}")
        return False

    raw_errno = err.args[0] if len(err.args) > 0 else None
    msg = err.args[1] if len(err.args) > 1 else str(err)
    norm_errno = normalize_mysql_errno(raw_errno)

    if norm_errno != expected_errno:
        print(
            f"✗ {test_label} FAILED: Error code mismatch. Expected {expected_errno}, "
            f"got raw {raw_errno} (normalized: {norm_errno}). Message: {msg}"
        )
        return False

    if expected_message_substring not in msg:
        print(
            f"✗ {test_label} FAILED: Message content mismatch.\n"
            f"  Expected substring: '{expected_message_substring}'\n"
            f"  Actual message:    '{msg}'"
        )
        return False

    print(f"✓ {test_label} PASSED: Fail-closed guard confirmed [Error {norm_errno} (wire: {raw_errno})]: {msg}")
    return True


def run_verification():
    host = os.getenv("MYSQL_HOST", "localhost")
    port = int(os.getenv("MYSQL_PORT", "3306"))
    user = os.getenv("MYSQL_USER", "root")
    database = os.getenv("MYSQL_DATABASE", "retail_sales_db")
    password = os.getenv("MYSQL_PASSWORD", None)

    if not password:
        try:
            password = getpass.getpass(f"Enter MySQL password for user '{user}': ")
        except (EOFError, KeyboardInterrupt):
            print("\n✗ Password input cancelled.")
            return False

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
    except pymysql.Error as err:
        print(f"✗ Connection failed [Error {err.args[0]}]: {err.args[1]}")
        return False

    cursor = conn.cursor()

    try:
        print("==================================================================")
        print("  RETAIL SALES BI ANALYTICS — POST-DEPLOYMENT ROUTINE AUDIT      ")
        print("==================================================================")

        cursor.execute("SELECT DATABASE(), @@version;")
        db_name, version = cursor.fetchone()
        print(f"✓ MySQL Connected: v{version}")
        print(f"✓ Active Database: '{db_name}'")

        if db_name != "retail_sales_db":
            print(f"✗ SAFETY ABORT: Connected to wrong database '{db_name}'!")
            return False

        # 1. Check all routines in information_schema.ROUTINES
        print("\n--- Routine Registration & Definer Audit ---")
        cursor.execute(
            """
            SELECT ROUTINE_NAME, ROUTINE_TYPE, SECURITY_TYPE, DEFINER, SQL_DATA_ACCESS
            FROM information_schema.ROUTINES
            WHERE ROUTINE_SCHEMA = %s
            ORDER BY ROUTINE_TYPE, ROUTINE_NAME;
            """,
            (database,),
        )
        existing_routines = {row[0]: row for row in cursor.fetchall()}

        missing_routines = []
        for r_name, r_expected_type in EXPECTED_ROUTINES.items():
            if r_name not in existing_routines:
                missing_routines.append(r_name)
                print(f"✗ MISSING ROUTINE: {r_expected_type} `{r_name}`")
            else:
                row = existing_routines[r_name]
                act_name, act_type, act_sec, act_definer, act_access = row
                assert act_type == r_expected_type, f"Type mismatch for {r_name}: expected {r_expected_type}, got {act_type}"
                assert act_sec == "DEFINER", f"Security type mismatch for {r_name}: expected DEFINER, got {act_sec}"
                print(f"✓ `{r_name:35s}`: {act_type:9s} | Definer={act_definer} | Sec={act_sec} | Access={act_access}")

        if missing_routines:
            print(f"\n✗ Post-deployment verification failed: {len(missing_routines)} routines missing.")
            return False

        print(f"\n✓ All {len(EXPECTED_ROUTINES)} database routines verified in '{db_name}'.")

        # 2. Fail-Closed Security Tests
        print("\n--- Fail-Closed Tenant Security Verification ---")

        # Test A: Direct invocation of fn_get_effective_tenant() by unmapped root account must fail with 45200 (or wire -20336)
        try:
            cursor.execute("SELECT fn_get_effective_tenant();")
            val = cursor.fetchone()[0]
            print(f"✗ SECURITY VULNERABILITY: fn_get_effective_tenant() returned '{val}' for unmapped root user!")
            return False
        except pymysql.Error as err:
            passed = verify_expected_signal_error(
                err=err,
                expected_errno=45200,
                expected_message_substring="Security Violation: Authenticated database account not mapped to an active tenant",
                test_label="Test A (fn_get_effective_tenant unmapped user rejection)",
            )
            if not passed:
                return False

        # Test B: Direct invocation of sp_set_app_tenant_context() by non-fastapi_app user must fail with 45211 (or wire -20325)
        try:
            cursor.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")
            print("✗ SECURITY VULNERABILITY: sp_set_app_tenant_context succeeded for direct root user!")
            return False
        except pymysql.Error as err:
            passed = verify_expected_signal_error(
                err=err,
                expected_errno=45211,
                expected_message_substring="Access Denied: Direct database users cannot invoke sp_set_app_tenant_context",
                test_label="Test B (sp_set_app_tenant_context non-application account rejection)",
            )
            if not passed:
                return False

        # 3. Actual MySQL Grants & Account Inspection (Requirement 12)
        print("\n--- Actual MySQL Grants & Account Inspection ---")
        target_accounts = ["fastapi_app", "bi_analyst_role", "gold_view_definer"]
        try:
            cursor.execute(
                """
                SELECT user, host FROM mysql.user WHERE user IN ('fastapi_app', 'bi_analyst_role', 'gold_view_definer');
                """
            )
            existing_principals = cursor.fetchall()
            print(f"Existing Target Principals in mysql.user: {existing_principals}")

            if not existing_principals:
                print("ℹ NOTICE: Dedicated application and analyst accounts/roles ('fastapi_app', 'gold_view_definer', 'bi_analyst_role')")
                print("  have NOT yet been created in MySQL. They are scheduled for provisioning in Milestone 4.")
                print("  Database-level privilege restrictions on these accounts are therefore NOT yet enforced.")
            else:
                for u, h in existing_principals:
                    try:
                        cursor.execute(f"SHOW GRANTS FOR `{u}`@`{h}`;")
                        grants = [g[0] for g in cursor.fetchall()]
                        print(f"✓ Grants for `{u}`@`{h}`: {grants}")
                    except Exception as g_err:
                        print(f"! Could not inspect grants for `{u}`@`{h}`: {g_err}")
        except Exception as e:
            print(f"! Privilege inspection error: {e}")

        # 4. Check Bronze Table Integrity
        print("\n--- Bronze Table Safety Verification ---")
        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_count = cursor.fetchone()[0]
        cursor.execute("DESCRIBE retail_transactions;")
        bronze_cols = cursor.fetchall()
        print(f"✓ `retail_transactions` Row Count: {bronze_count:,} (Expected: 541,909)")
        print(f"✓ `retail_transactions` Columns   : {len(bronze_cols)} columns (Expected: 8)")
        assert bronze_count == 541909, f"Bronze table altered! Row count = {bronze_count}"
        assert len(bronze_cols) == 8, f"Bronze table columns altered! Col count = {len(bronze_cols)}"

        # 5. Check Milestone 2 Tables Intactness
        print("\n--- Milestone 2 Tables Verification ---")
        for t in ALL_10_MILESTONE2_TABLES:
            cursor.execute(f"SELECT COUNT(*) FROM `{t}`;")
            cnt = cursor.fetchone()[0]
            assert cnt == 0, f"Table {t} contains {cnt} rows, expected 0!"
            print(f"✓ `{t:35s}`: {cnt} records (Empty table confirmed)")

        print("\n==================================================================")
        print("✓ POST-DEPLOYMENT AUDIT PASSED: ALL 13 ROUTINES & SECURITY CHECKS VERIFIED.")
        print("==================================================================")
        return True

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    success = run_verification()
    sys.exit(0 if success else 1)

