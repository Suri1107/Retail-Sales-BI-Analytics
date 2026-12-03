"""Controlled Database Procedure & Function Runner for Milestone 3.

Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §2.2, §7.1 - §7.10
Migrations to execute:
1. sql/migrations/004_create_functions_and_security_procedures.sql
2. sql/migrations/005_create_medallion_stored_procedures.sql

Strict Security & Safety Constraints:
- Connects using getpass.getpass() if MYSQL_PASSWORD environment variable is absent.
- Never prints, logs, saves, or exports passwords.
- Validates active database == 'retail_sales_db'.
- Confirms retail_transactions contains exactly 541,909 rows before and after.
- Confirms all 10 target tables from Milestone 2 exist and are intact.
- Executes statements individually in sequence. Stops immediately on any failure.
- Never touches surajdb. Never alters retail_transactions.
- Does NOT execute migration 006 (Gold views).
"""

import getpass
import os
import re
import sys
from pathlib import Path
from dotenv import load_dotenv
import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Add scripts directory to path to import sql_parser
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sql_parser import split_sql_script

load_dotenv()

MIGRATION_FILES = [
    PROJECT_ROOT / "sql" / "migrations" / "004_create_functions_and_security_procedures.sql",
    PROJECT_ROOT / "sql" / "migrations" / "005_create_medallion_stored_procedures.sql",
]

EXPECTED_ROUTINES_004 = [
    ("fn_get_effective_tenant", "FUNCTION"),
    ("sp_set_app_tenant_context", "PROCEDURE"),
    ("sp_clear_app_tenant_context", "PROCEDURE"),
]

EXPECTED_ROUTINES_005 = [
    ("sp_init_upload_attempt", "PROCEDURE"),
    ("sp_claim_upload_attempt", "PROCEDURE"),
    ("sp_renew_worker_lease", "PROCEDURE"),
    ("sp_stage_raw_transactions", "PROCEDURE"),
    ("sp_stage_legacy_bronze_transactions", "PROCEDURE"),
    ("sp_transform_to_work", "PROCEDURE"),
    ("sp_validate_and_prepare_manifest", "PROCEDURE"),
    ("sp_commit_work_to_silver", "PROCEDURE"),
    ("sp_set_active_dataset_version", "PROCEDURE"),
    ("sp_cleanup_superseded_attempts", "PROCEDURE"),
]

EXPECTED_ROUTINES_BY_MIGRATION = {
    "004_create_functions_and_security_procedures.sql": EXPECTED_ROUTINES_004,
    "005_create_medallion_stored_procedures.sql": EXPECTED_ROUTINES_005,
}

ALL_13_TARGET_ROUTINES = [
    "fn_get_effective_tenant",
    "sp_set_app_tenant_context",
    "sp_clear_app_tenant_context",
    "sp_init_upload_attempt",
    "sp_claim_upload_attempt",
    "sp_renew_worker_lease",
    "sp_stage_raw_transactions",
    "sp_stage_legacy_bronze_transactions",
    "sp_transform_to_work",
    "sp_validate_and_prepare_manifest",
    "sp_commit_work_to_silver",
    "sp_set_active_dataset_version",
    "sp_cleanup_superseded_attempts",
]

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


def strip_sql_comments(sql: str) -> str:
    """Removes single-line (-- and #) and block (/* ... */) comments from SQL."""
    # Strip block comments
    no_block = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
    # Strip single line comments
    clean_lines = []
    for line in no_block.splitlines():
        trimmed = line.strip()
        if trimmed.startswith("--") or trimmed.startswith("#"):
            continue
        clean_lines.append(line)
    return "\n".join(clean_lines).strip()


def validate_statement(stmt: str, allowed_routines: list[tuple[str, str]]) -> tuple[bool, str]:
    """Validates an individual SQL statement against first-time deployment rules:
    - Strictly rejects ANY DROP statement (DROP FUNCTION, DROP PROCEDURE, DROP TABLE, etc.).
    - Strictly rejects destructive DDL / DML (ALTER, TRUNCATE, DELETE, INSERT, UPDATE, RENAME).
    - Allows ONLY approved 'USE retail_sales_db' and 'CREATE FUNCTION' / 'CREATE PROCEDURE'.
    - Confirms the routine name and type are in the approved routine list for this migration.
    """
    clean_body = strip_sql_comments(stmt).strip()
    if not clean_body:
        return True, "Empty/Comment statement"

    # Strict Safety Rule 1: Reject ANY DROP statement
    if re.search(r"^\s*DROP\b", clean_body, re.IGNORECASE):
        m_drop = re.search(r"^\s*DROP\s+([A-Za-z]+(?:\s+IF\s+EXISTS)?(?:\s+[a-zA-Z0-9_`]+)?)", clean_body, re.IGNORECASE)
        drop_desc = m_drop.group(0).strip() if m_drop else clean_body[:50]
        return False, f"CRITICAL SAFETY INTERVENTION: Blocked forbidden DROP statement in first-time deployment: '{drop_desc}'"

    first_word = clean_body.split()[0].upper()

    # Strict Safety Rule 2: Reject destructive DDL / DML
    if first_word in ("ALTER", "TRUNCATE", "DELETE", "INSERT", "UPDATE", "RENAME"):
        return False, f"CRITICAL SAFETY INTERVENTION: Blocked forbidden '{first_word}' statement in first-time deployment!"

    # Strict Safety Rule 3: Allow ONLY 'USE retail_sales_db'
    if first_word == "USE":
        if not re.match(r"^USE\s+`?retail_sales_db`?;?$", clean_body.strip(), re.IGNORECASE):
            return False, f"CRITICAL SAFETY INTERVENTION: Blocked unapproved USE statement: '{clean_body[:50]}'"
        return True, "USE retail_sales_db"

    # Strict Safety Rule 4: Allow ONLY 'CREATE FUNCTION' / 'CREATE PROCEDURE'
    if first_word == "CREATE":
        m_create = re.match(
            r"^CREATE\s+(?:DEFINER\s*=\s*\S+\s+)?(FUNCTION|PROCEDURE)\s+`?([a-zA-Z0-9_]+)`?",
            clean_body,
            re.IGNORECASE,
        )
        if not m_create:
            return False, f"CRITICAL SAFETY INTERVENTION: Blocked unapproved CREATE statement: '{clean_body[:50]}'"

        routine_type = m_create.group(1).upper()
        routine_name = m_create.group(2)

        approved_names = {name: exp_type for name, exp_type in allowed_routines}
        if routine_name not in approved_names:
            return False, f"CRITICAL SAFETY INTERVENTION: Unapproved routine `{routine_name}` in CREATE statement!"

        expected_type = approved_names[routine_name]
        if routine_type != expected_type:
            return False, f"CRITICAL SAFETY INTERVENTION: Routine type mismatch for `{routine_name}`: expected {expected_type}, found {routine_type}!"

        return True, f"CREATE {routine_type} `{routine_name}`"

    return False, f"CRITICAL SAFETY INTERVENTION: Blocked unapproved statement type '{first_word}': '{clean_body[:50]}'"


def validate_migration_files_statically() -> bool:
    """Statically verifies that migrations 004 and 005 adhere 100% to first-time deployment rules:
    - Zero DROP FUNCTION or DROP PROCEDURE statements.
    - Zero DROP statements of any kind.
    - Zero destructive DDL / DML statements.
    - Only approved USE retail_sales_db and CREATE FUNCTION/PROCEDURE statements.
    - All 13 target routines are accounted for and no unauthorized routines exist.
    """
    print("==================================================================")
    print("  STATIC PRE-FLIGHT AUDIT: FIRST-TIME DEPLOYMENT VALIDATION        ")
    print("==================================================================")
    all_found_routines = []

    for mig_path in MIGRATION_FILES:
        mig_name = mig_path.name
        if not mig_path.exists():
            print(f"✗ Migration file not found: {mig_path}")
            return False

        expected_routines = EXPECTED_ROUTINES_BY_MIGRATION[mig_name]
        sql_content = mig_path.read_text(encoding="utf-8")
        statements = split_sql_script(sql_content)

        print(f"\nChecking migration '{mig_name}' ({len(statements)} statements):")

        for idx, stmt in enumerate(statements, 1):
            is_valid, msg = validate_statement(stmt, expected_routines)
            if not is_valid:
                print(f"  ✗ Statement {idx} REJECTED: {msg}")
                return False
            if msg.startswith("CREATE "):
                r_name = msg.split("`")[1]
                all_found_routines.append(r_name)
            print(f"  ✓ Statement [{idx:2d}/{len(statements)}]: {msg}")

    # Verify inventory matches exact 13 target routines
    if sorted(all_found_routines) != sorted(ALL_13_TARGET_ROUTINES):
        missing = set(ALL_13_TARGET_ROUTINES) - set(all_found_routines)
        extra = set(all_found_routines) - set(ALL_13_TARGET_ROUTINES)
        print(f"\n✗ Routine inventory mismatch! Missing: {missing}, Extra: {extra}")
        return False

    print("\n✓ Static validation PASSED:")
    print("  - Zero DROP statements found.")
    print("  - Zero destructive DDL / DML statements found.")
    print("  - All 13 target routines accounted for (1 Function + 12 Procedures).")
    print("  - Migrations 004 and 005 are safe for first-time deployment.")
    print("==================================================================")
    return True


def get_connection():
    """Establishes database connection without logging or storing credentials."""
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
        errno, msg = err.args
        if errno == 1045:
            print("! Initial authentication failed. Please re-enter password:")
            try:
                password = getpass.getpass(f"Enter MySQL password for user '{user}': ")
            except (EOFError, KeyboardInterrupt):
                print("\n✗ Password input cancelled.")
                return None
            try:
                return pymysql.connect(
                    host=host,
                    port=port,
                    user=user,
                    password=password,
                    database=database,
                    charset="utf8mb4",
                    autocommit=True,
                    connect_timeout=5,
                )
            except pymysql.err.OperationalError as retry_err:
                print(f"✗ Connection failed [Error {retry_err.args[0]}]: {retry_err.args[1]}")
                return None
        else:
            print(f"✗ Connection failed [Error {errno}]: {msg}")
            return None


def run_deployment():
    print("==================================================================")
    print("  RETAIL SALES BI ANALYTICS — MILESTONE 3 CONTROLLED DEPLOYMENT   ")
    print("==================================================================")

    # 0. Static Pre-Flight Validation of Migration Files
    if not validate_migration_files_statically():
        print("✗ Aborted: Static migration file safety validation failed.")
        return False

    # 1. Connect
    conn = get_connection()
    if not conn:
        print("✗ Aborted: Could not establish working MySQL connection.")
        return False

    cursor = conn.cursor()

    try:
        # 2. Confirm Active Database
        cursor.execute("SELECT DATABASE(), @@version;")
        db_name, version = cursor.fetchone()
        print(f"✓ MySQL Connected: v{version}")
        print(f"✓ Active Database: '{db_name}'")
        if db_name != "retail_sales_db":
            print(f"✗ CRITICAL SAFETY ABORT: Active database is '{db_name}', expected 'retail_sales_db'!")
            return False

        # 3. Confirm Bronze Table Exists & Has Exactly 541,909 Rows
        cursor.execute("SHOW TABLES;")
        existing_tables = set(row[0] for row in cursor.fetchall())

        if "retail_transactions" not in existing_tables:
            print("✗ CRITICAL SAFETY ABORT: Bronze table 'retail_transactions' not found!")
            return False

        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_count_before = cursor.fetchone()[0]
        print(f"✓ Bronze Table 'retail_transactions' Row Count Before: {bronze_count_before:,}")
        if bronze_count_before != 541909:
            print(f"✗ CRITICAL SAFETY ABORT: Expected 541,909 rows in Bronze table, found {bronze_count_before}!")
            return False

        # 4. Confirm All 10 Milestone 2 Tables Exist and are Empty
        missing_tables = [t for t in ALL_10_MILESTONE2_TABLES if t not in existing_tables]
        if missing_tables:
            print(f"✗ CRITICAL SAFETY ABORT: Missing Milestone 2 tables: {missing_tables}")
            return False
        for t in ALL_10_MILESTONE2_TABLES:
            cursor.execute(f"SELECT COUNT(*) FROM `{t}`;")
            cnt = cursor.fetchone()[0]
            if cnt != 0:
                print(f"✗ CRITICAL SAFETY ABORT: Milestone 2 table `{t}` is not empty (contains {cnt} rows)!")
                return False
        print("✓ Confirmed: All 10 Milestone 2 tables exist and are verified empty (0 rows).")

        # 5. First-Time Deployment Check: Confirm None of the 13 Target Routines Exist
        print("\n--- First-Time Deployment Pre-Check: Checking Routine Conflicts ---")
        cursor.execute(
            """
            SELECT ROUTINE_NAME, ROUTINE_TYPE
            FROM information_schema.ROUTINES
            WHERE ROUTINE_SCHEMA = %s AND ROUTINE_NAME IN %s;
            """,
            (db_name, tuple(ALL_13_TARGET_ROUTINES)),
        )
        conflicts = cursor.fetchall()
        if conflicts:
            print("✗ CRITICAL SAFETY ABORT: Target routines already exist in database:")
            for r_name, r_type in conflicts:
                print(f"  - Existing {r_type}: `{r_name}`")
            print("  This is a first-time deployment. Target routines must not already exist.")
            print("  Deployment aborted without modifying any routines.")
            return False
        print("✓ Confirmed: Zero target routines exist in database. Clean slate verified.")

        # 6. Execute Migrations 004 and 005 in Sequence
        for mig_path in MIGRATION_FILES:
            mig_name = mig_path.name
            expected_routines = EXPECTED_ROUTINES_BY_MIGRATION[mig_name]
            print(f"\n>>> Executing Migration: {mig_name} ...")

            if not mig_path.exists():
                print(f"✗ Migration file not found: {mig_path}")
                return False

            sql_content = mig_path.read_text(encoding="utf-8")
            statements = split_sql_script(sql_content)
            print(f"    Found {len(statements)} executable statements.")

            for idx, stmt in enumerate(statements, 1):
                clean_stmt = stmt.strip()
                if not clean_stmt:
                    continue

                # Runtime per-statement safety validation
                is_valid, msg = validate_statement(clean_stmt, expected_routines)
                if not is_valid:
                    print(f"✗ Statement {idx} in {mig_name} REJECTED: {msg}")
                    print("  Deployment aborted immediately.")
                    return False

                try:
                    cursor.execute(clean_stmt)
                    print(f"    ✓ Executed [{idx:2d}/{len(statements)}]: {msg}")
                except pymysql.Error as err:
                    print(f"\n✗ EXECUTION FAILURE on statement {idx} in {mig_name}:")
                    print(f"  Statement: {msg}")
                    print(f"  Error [{err.args[0]}]: {err.args[1]}")
                    print("  STOPPED IMMEDIATELY. Zero automatic changes or rollbacks performed.")
                    return False

            # Verify routines for this migration
            cursor.execute(
                """
                SELECT ROUTINE_NAME, ROUTINE_TYPE, SECURITY_TYPE
                FROM information_schema.ROUTINES
                WHERE ROUTINE_SCHEMA = %s;
                """,
                (db_name,),
            )
            deployed_routines = {row[0]: (row[1], row[2]) for row in cursor.fetchall()}

            for r_name, r_type in expected_routines:
                if r_name in deployed_routines:
                    actual_type, actual_sec = deployed_routines[r_name]
                    if actual_type == r_type and actual_sec == "DEFINER":
                        print(f"    ✓ Verified created: {r_type} `{r_name}` (DEFINER)")
                    else:
                        print(f"    ✗ MISMATCH on `{r_name}`: type={actual_type}, sec={actual_sec}")
                        return False
                else:
                    print(f"    ✗ Routine `{r_name}` was NOT found in information_schema.ROUTINES!")
                    return False

        # 7. Post-Deployment Verification: Bronze Table Integrity
        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_count_after = cursor.fetchone()[0]
        print(f"\n--- Post-Deployment Bronze Safety Verification ---")
        print(f"✓ Bronze Table Row Count After: {bronze_count_after:,}")
        if bronze_count_after != 541909:
            print(f"✗ CRITICAL SAFETY FAILURE: Bronze row count changed! Found {bronze_count_after}")
            return False

        # 8. Post-Deployment Verification: Milestone 2 Table Intactness
        print("\n--- Milestone 2 Tables Intactness Verification ---")
        for tbl in ALL_10_MILESTONE2_TABLES:
            cursor.execute(f"SELECT COUNT(*) FROM `{tbl}`;")
            cnt = cursor.fetchone()[0]
            print(f"✓ Table `{tbl:35s}`: {cnt} records (Intact & empty)")
            if cnt != 0:
                print(f"✗ Warning: Table `{tbl}` has {cnt} rows, expected 0.")

        print("\n==================================================================")
        print("✓ MILESTONE 3 DEPLOYMENT COMPLETED SUCCESSFULLY.")
        print(f"  1 Function + 12 Procedures verified in '{db_name}'.")
        print(f"  Bronze table retail_transactions remains 100% intact (541,909 rows).")
        print("==================================================================")
        return True

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("--check", "--validate-only", "--dry-run"):
        success = validate_migration_files_statically()
        sys.exit(0 if success else 1)

    success = run_deployment()
    sys.exit(0 if success else 1)

