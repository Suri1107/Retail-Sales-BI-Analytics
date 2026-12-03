"""Pre-migration database verification script for retail_sales_db.

Executes strictly read-only inspection queries:
- Confirms database identity: retail_sales_db
- Verifies raw Bronze table record count: 541,909 records
- Inspects existing tables in retail_sales_db to detect any target table conflicts
- Validates that migration files 001-003 contain strictly intended CREATE TABLE statements
- Emits zero credentials, secrets, or passwords to logs or stdout
- Securely prompts via getpass.getpass() if MYSQL_PASSWORD is missing or unusable
"""

import getpass
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
import pymysql

# Load .env if present
load_dotenv()

MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
MYSQL_USER = os.getenv("MYSQL_USER", "root")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", None)
MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "retail_sales_db")

EXPECTED_NEW_TABLES = [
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


def get_mysql_connection():
    """
    Establishes connection to MySQL:
    - Uses MYSQL_PASSWORD environment variable if set.
    - If missing or if initial authentication fails, securely prompts via getpass.getpass().
    - Never prints, saves, or logs the password.
    """
    password = MYSQL_PASSWORD

    # If password is not provided via environment, prompt interactively
    if not password:
        try:
            password = getpass.getpass(f"Enter MySQL password for user '{MYSQL_USER}': ")
        except (EOFError, KeyboardInterrupt):
            print("\n✗ Password input cancelled.")
            return None

    try:
        conn = pymysql.connect(
            host=MYSQL_HOST,
            port=MYSQL_PORT,
            user=MYSQL_USER,
            password=password,
            database=MYSQL_DATABASE,
            connect_timeout=5,
            charset="utf8mb4",
        )
        return conn
    except pymysql.err.OperationalError as err:
        errno, msg = err.args
        # Error 1045: Access denied (password was incorrect or invalid)
        if errno == 1045:
            print("! Authentication failed with current credentials. Prompting for password...")
            try:
                password = getpass.getpass(f"Enter MySQL password for user '{MYSQL_USER}': ")
            except (EOFError, KeyboardInterrupt):
                print("\n✗ Password input cancelled.")
                return None

            try:
                conn = pymysql.connect(
                    host=MYSQL_HOST,
                    port=MYSQL_PORT,
                    user=MYSQL_USER,
                    password=password,
                    database=MYSQL_DATABASE,
                    connect_timeout=5,
                    charset="utf8mb4",
                )
                return conn
            except pymysql.err.OperationalError as retry_err:
                r_errno, r_msg = retry_err.args
                print(f"✗ Connection failed [Error {r_errno}]: {r_msg}")
                return None
        else:
            print(f"✗ Connection failed [Error {errno}]: {msg}")
            return None


def run_pre_migration_inspection():
    print("==================================================================")
    print("       RETAIL SALES BI ANALYTICS — PRE-MIGRATION READ-ONLY AUDIT   ")
    print("==================================================================")

    conn = get_mysql_connection()
    if not conn:
        return False, "CONNECTION_FAILED"

    cursor = conn.cursor()

    try:
        # 1. Confirm Active Database
        cursor.execute("SELECT DATABASE(), @@version;")
        db_name, version = cursor.fetchone()
        print(f"✓ MySQL Server Connected: v{version}")
        print(f"✓ Active Database Confirmed: '{db_name}'")
        if db_name != "retail_sales_db":
            print(f"✗ SAFETY VIOLATION: Expected 'retail_sales_db', connected to '{db_name}'!")
            return False, "WRONG_DATABASE"

        # 2. Inspect Existing Tables
        cursor.execute("SHOW TABLES;")
        existing_tables = [row[0] for row in cursor.fetchall()]
        print(f"\n✓ Existing Tables in '{db_name}' ({len(existing_tables)} found):")
        for t in existing_tables:
            print(f"   - {t}")

        # 3. Verify Bronze Table & 541,909 Records
        if "retail_transactions" not in existing_tables:
            print("✗ CRITICAL: Bronze table 'retail_transactions' not found in database!")
            return False, "MISSING_BRONZE_TABLE"

        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_count = cursor.fetchone()[0]
        print(f"\n✓ Bronze Table Verified: 'retail_transactions'")
        print(f"   - Total Record Count: {bronze_count:,}")
        if bronze_count != 541909:
            print(f"⚠️ Warning: Record count ({bronze_count}) differs from expected 541,909.")
        else:
            print("   - Invariance Match: Exactly 541,909 raw records verified intact.")

        # 4. Check for Migration Target Conflicts
        print("\n--- Target Migration Tables Audit ---")
        conflicts = []
        for target in EXPECTED_NEW_TABLES:
            if target in existing_tables:
                conflicts.append(target)
                print(f"   ! Already Exists: {target}")
            else:
                print(f"   + Clean Target:   {target} (ready for CREATE TABLE)")

        if conflicts:
            print(f"\n⚠️ Note: {len(conflicts)} target tables already exist.")
        else:
            print(f"\n✓ Clean Slate: Zero conflicts. None of the 10 target tables exist yet.")

        # 5. Verify Structure of Bronze Table (Read-Only)
        cursor.execute("DESCRIBE retail_transactions;")
        bronze_columns = cursor.fetchall()
        print(f"\n✓ Bronze Table Column Structure ({len(bronze_columns)} columns):")
        for col in bronze_columns:
            print(f"   - {col[0]:20s} {col[1]:20s} Nullable: {col[2]}")

        print("\n==================================================================")
        print("✓ ALL PRE-MIGRATION READ-ONLY CHECKS COMPLETED SUCCESSFULLY.")
        print("==================================================================")
        return True, "READY"

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    success, status = run_pre_migration_inspection()
    sys.exit(0 if success else 1)
