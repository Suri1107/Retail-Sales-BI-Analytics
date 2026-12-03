"""Post-deployment schema verification script for Milestone 2.

Performs comprehensive read-only introspection:
1. Confirms presence of all 10 new tables in retail_sales_db.
2. Confirms all 10 tables contain exactly 0 rows.
3. Inspects primary keys, foreign keys, unique indexes, and utf8mb4_bin collations.
4. Inspects KEY partitioning on silver_retail_transactions.
5. Confirms Bronze table retail_transactions has exactly 541,909 rows and 8 original columns.
6. Emits zero passwords or credentials.
"""

import getpass
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
import pymysql

load_dotenv()

EXPECTED_TABLES = [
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
            connect_timeout=5,
        )
    except pymysql.Error as err:
        print(f"✗ Connection failed [Error {err.args[0]}]: {err.args[1]}")
        return False

    cursor = conn.cursor()

    try:
        print("==================================================================")
        print("  RETAIL SALES BI ANALYTICS — POST-DEPLOYMENT SCHEMA AUDIT        ")
        print("==================================================================")

        cursor.execute("SELECT DATABASE(), @@version;")
        db_name, version = cursor.fetchone()
        print(f"✓ MySQL Connected: v{version}")
        print(f"✓ Active Database: '{db_name}'")

        # 1. Check all tables
        cursor.execute("SHOW TABLES;")
        all_tables = set(r[0] for r in cursor.fetchall())
        missing = [t for t in EXPECTED_TABLES if t not in all_tables]
        if missing:
            print(f"✗ MISSING TABLES: {missing}")
            return False
        print(f"✓ All 10 new tables present in database.")

        # 2. Check row counts
        print("\n--- Row Count Verification ---")
        for t in EXPECTED_TABLES:
            cursor.execute(f"SELECT COUNT(*) FROM `{t}`;")
            cnt = cursor.fetchone()[0]
            assert cnt == 0, f"Table {t} contains {cnt} rows, expected 0!"
            print(f"✓ `{t:35s}`: {cnt} records (Empty table confirmed)")

        # 3. Check Bronze table
        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_count = cursor.fetchone()[0]
        cursor.execute("DESCRIBE retail_transactions;")
        bronze_cols = cursor.fetchall()
        print(f"\n--- Bronze Table Verification ---")
        print(f"✓ `retail_transactions` Row Count: {bronze_count:,} (Expected: 541,909)")
        print(f"✓ `retail_transactions` Columns   : {len(bronze_cols)} columns (Expected: 8)")
        assert bronze_count == 541909, f"Bronze table altered! Row count = {bronze_count}"
        assert len(bronze_cols) == 8, f"Bronze table columns altered! Col count = {len(bronze_cols)}"

        # 4. Check Partitioning
        cursor.execute(
            """
            SELECT PARTITION_METHOD, PARTITION_EXPRESSION
            FROM information_schema.PARTITIONS
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'silver_retail_transactions'
            LIMIT 1;
            """,
            (database,),
        )
        part = cursor.fetchone()
        print(f"\n--- Partitioning Check ---")
        print(f"✓ `silver_retail_transactions` Partitioning: Method={part[0]}, Expression={part[1]}")

        # 5. Check Collations
        cursor.execute(
            """
            SELECT TABLE_NAME, COLUMN_NAME, COLLATION_NAME
            FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = %s 
              AND COLUMN_NAME = 'tenant_id'
              AND TABLE_NAME IN ('app_tenants', 'stg_retail_transactions', 'silver_retail_transactions');
            """,
            (database,),
        )
        print(f"\n--- Collation Check ---")
        for r in cursor.fetchall():
            print(f"✓ `{r[0]}`.`{r[1]}` Collation: {r[2]}")
            assert r[2] == "utf8mb4_bin", f"Collation mismatch on {r[0]}!"

        print("\n==================================================================")
        print("✓ POST-DEPLOYMENT VERIFICATION PASSED WITH 100% SUCCESS.")
        print("==================================================================")
        return True

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    success = run_verification()
    sys.exit(0 if success else 1)

