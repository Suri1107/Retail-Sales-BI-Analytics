"""Controlled Database Migration Runner for Milestone 2: Schema Deployment.

Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §3.1 - §3.6
Migrations executed:
1. sql/migrations/001_create_tenants_and_users.sql
2. sql/migrations/002_create_concurrency_registries.sql
3. sql/migrations/003_create_pipeline_tables.sql

Strict Security & Safety Constraints:
- Connects using getpass.getpass() if MYSQL_PASSWORD environment variable is absent.
- Never prints, logs, saves, or exports passwords.
- Validates active database == 'retail_sales_db'.
- Confirms retail_transactions contains exactly 541,909 rows before and after.
- Confirms all 10 target tables contain zero records.
- Executes statements individually in sequence. Stops immediately on any failure.
- Never touches surajdb. Never alters retail_transactions.
"""

import getpass
import os
import re
import sys
from pathlib import Path
from dotenv import load_dotenv
import pymysql

# Load .env if present
load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent

MIGRATION_FILES = [
    PROJECT_ROOT / "sql" / "migrations" / "001_create_tenants_and_users.sql",
    PROJECT_ROOT / "sql" / "migrations" / "002_create_concurrency_registries.sql",
    PROJECT_ROOT / "sql" / "migrations" / "003_create_pipeline_tables.sql",
]

EXPECTED_TABLES_BY_MIGRATION = {
    "001_create_tenants_and_users.sql": [
        "app_tenants",
        "app_users",
        "tenant_user_mapping",
    ],
    "002_create_concurrency_registries.sql": [
        "tenant_dataset_upload_registry",
        "tenant_dataset_prepared_manifest",
        "tenant_dataset_active_version",
    ],
    "003_create_pipeline_tables.sql": [
        "raw_dataset_uploads",
        "stg_retail_transactions",
        "work_retail_transactions",
        "silver_retail_transactions",
    ],
}

ALL_10_NEW_TABLES = [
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


def split_sql_statements(sql_text: str) -> list[str]:
    """
    Splits SQL script into individual executable statements.
    Accurately ignores semicolons inside comments or quoted string literals.
    """
    statements = []
    current = []
    in_single_quote = False
    in_double_quote = False
    in_line_comment = False
    in_block_comment = False
    i = 0
    n = len(sql_text)

    while i < n:
        ch = sql_text[i]
        next_ch = sql_text[i + 1] if i + 1 < n else ""

        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
            i += 1
            continue

        if in_block_comment:
            if ch == "*" and next_ch == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue

        if not in_single_quote and not in_double_quote:
            if ch == "-" and next_ch == "-":
                in_line_comment = True
                i += 2
                continue
            if ch == "/" and next_ch == "*":
                in_block_comment = True
                i += 2
                continue

        if ch == "'" and not in_double_quote:
            # Handle escaped quotes
            if i > 0 and sql_text[i - 1] == "\\":
                pass
            else:
                in_single_quote = not in_single_quote
            current.append(ch)
            i += 1
            continue

        if ch == '"' and not in_single_quote:
            if i > 0 and sql_text[i - 1] == "\\":
                pass
            else:
                in_double_quote = not in_double_quote
            current.append(ch)
            i += 1
            continue

        if ch == ";" and not in_single_quote and not in_double_quote:
            stmt = "".join(current).strip()
            if stmt:
                statements.append(stmt)
            current = []
            i += 1
            continue

        current.append(ch)
        i += 1

    remaining = "".join(current).strip()
    if remaining:
        statements.append(remaining)

    return statements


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
    print("  RETAIL SALES BI ANALYTICS — MILESTONE 2 CONTROLLED DEPLOYMENT   ")
    print("==================================================================")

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
        initial_tables = set(row[0] for row in cursor.fetchall())

        if "retail_transactions" not in initial_tables:
            print("✗ CRITICAL SAFETY ABORT: Bronze table 'retail_transactions' not found!")
            return False

        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_count_before = cursor.fetchone()[0]
        print(f"✓ Bronze Table 'retail_transactions' Row Count Before: {bronze_count_before:,}")
        if bronze_count_before != 541909:
            print(f"✗ CRITICAL SAFETY ABORT: Expected 541,909 rows in Bronze table, found {bronze_count_before}!")
            return False

        # 4. Confirm None of the 10 Target Tables Already Exist
        print("\n--- Pre-Deployment Conflict Check ---")
        pre_existing = [t for t in ALL_10_NEW_TABLES if t in initial_tables]
        if pre_existing:
            print(f"✗ SAFETY ABORT: Target tables already exist in database: {pre_existing}")
            print("  Deployment stopped to avoid collision or overwriting.")
            return False
        print("✓ Confirmed: Zero target tables exist in database. Clean slate verified.")

        # 5. Execute Migrations 001, 002, 003 in Sequence
        created_tables = []
        for mig_path in MIGRATION_FILES:
            mig_name = mig_path.name
            expected_tables = EXPECTED_TABLES_BY_MIGRATION[mig_name]
            print(f"\n>>> Executing Migration: {mig_name} ...")

            if not mig_path.exists():
                print(f"✗ Migration file not found: {mig_path}")
                return False

            sql_content = mig_path.read_text(encoding="utf-8")
            statements = split_sql_statements(sql_content)
            print(f"    Found {len(statements)} individual statements to execute.")

            for idx, stmt in enumerate(statements, 1):
                clean_stmt = stmt.strip()
                if not clean_stmt:
                    continue

                # Safety check against accidental dangerous statements
                first_word = clean_stmt.split()[0].upper()
                if first_word in ("DROP", "ALTER", "TRUNCATE", "DELETE"):
                    print(f"✗ SAFETY INTERVENTION: Blocked forbidden statement '{first_word}' in {mig_name}!")
                    return False

                try:
                    cursor.execute(clean_stmt)
                    # Extract table name if CREATE TABLE
                    match = re.search(r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-zA-Z0-9_]+)", clean_stmt, re.I)
                    if match:
                        tbl = match.group(1)
                        print(f"    ✓ Executed [{idx}/{len(statements)}]: CREATE TABLE `{tbl}`")
                    else:
                        print(f"    ✓ Executed [{idx}/{len(statements)}]: {first_word} statement")
                except pymysql.Error as err:
                    print(f"\n✗ EXECUTION FAILURE on statement {idx} in {mig_name}:")
                    print(f"  Error [{err.args[0]}]: {err.args[1]}")
                    print("  STOPPED IMMEDIATELY. Zero automatic retries or rollbacks performed.")
                    return False

            # Verify tables for this migration exist
            cursor.execute("SHOW TABLES;")
            current_tables = set(row[0] for row in cursor.fetchall())
            for expected in expected_tables:
                if expected in current_tables:
                    print(f"    ✓ Verified created: `{expected}`")
                    created_tables.append(expected)
                else:
                    print(f"    ✗ Verification failed: `{expected}` was not created!")
                    return False

            print(f"✓ Migration {mig_name} completed successfully.")

        # 6. Post-Deployment Verification
        print("\n==================================================================")
        print("                  POST-DEPLOYMENT VERIFICATION                    ")
        print("==================================================================")

        cursor.execute("SHOW TABLES;")
        final_tables = set(row[0] for row in cursor.fetchall())

        # Verify all 10 tables exist
        missing_tables = [t for t in ALL_10_NEW_TABLES if t not in final_tables]
        if missing_tables:
            print(f"✗ Verification Failed: Missing tables: {missing_tables}")
            return False
        print(f"✓ All 10 new tables successfully verified in 'retail_sales_db'.")

        # Verify all 10 new tables contain exactly 0 rows
        print("\n--- Empty Table Invariant Verification ---")
        for tbl in ALL_10_NEW_TABLES:
            cursor.execute(f"SELECT COUNT(*) FROM `{tbl}`;")
            cnt = cursor.fetchone()[0]
            assert cnt == 0, f"Table {tbl} contains {cnt} rows, expected 0!"
            print(f"✓ `{tbl:35s}`: 0 rows")

        # Verify Bronze table row count is unchanged
        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_count_after = cursor.fetchone()[0]
        print(f"\n--- Bronze Table Invariance Verification ---")
        print(f"✓ Row Count Before Deployment : {bronze_count_before:,}")
        print(f"✓ Row Count After Deployment  : {bronze_count_after:,}")
        assert bronze_count_before == bronze_count_after == 541909, "Bronze table row count altered!"
        print("✓ Bronze Table Invariance: EXACT MATCH (541,909 records untouched).")

        # Verify Bronze table column count is unchanged
        cursor.execute("DESCRIBE retail_transactions;")
        bronze_cols = cursor.fetchall()
        assert len(bronze_cols) == 8, f"Bronze table column count changed to {len(bronze_cols)}!"
        print(f"✓ Bronze Table Schema Invariance: Exactly 8 original columns preserved.")

        # Verify Partitioning on silver_retail_transactions
        cursor.execute(
            """
            SELECT PARTITION_NAME, PARTITION_METHOD, PARTITION_EXPRESSION
            FROM information_schema.PARTITIONS
            WHERE TABLE_SCHEMA = 'retail_sales_db' AND TABLE_NAME = 'silver_retail_transactions';
            """
        )
        partitions = cursor.fetchall()
        print(f"\n--- Partitioning & Collation Verification ---")
        print(f"✓ `silver_retail_transactions` Partition Definition: Method={partitions[0][1]}, Expr={partitions[0][2]}")

        # Verify Collation on tenant_id
        cursor.execute(
            """
            SELECT TABLE_NAME, COLUMN_NAME, COLLATION_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = 'retail_sales_db' 
              AND COLUMN_NAME = 'tenant_id'
              AND TABLE_NAME IN ('app_tenants', 'stg_retail_transactions', 'silver_retail_transactions');
            """
        )
        for row in cursor.fetchall():
            print(f"✓ `{row[0]}`.`{row[1]}` Collation: {row[2]}")

        print("\n==================================================================")
        print("✓ MILESTONE 2 DATABASE SCHEMA DEPLOYMENT COMPLETED WITH 100% SUCCESS!")
        print("==================================================================")
        return True

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    success = run_deployment()
    sys.exit(0 if success else 1)

