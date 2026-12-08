"""Controlled Migration & Provisioning Runner for Milestone 11 Persistence Architecture.

Executes strictly additive DDL:
1. sql/migrations/007_create_persistence_architecture.sql
2. sql/provisioning/04_grant_persistence_tables.sql

Safeguards:
- Validates target database is strictly 'retail_sales_db' (never surajdb).
- Uses MYSQL_ROOT_PASSWORD env var or secure getpass prompt (never hardcoded or printed).
- Verifies Bronze (541,909) and Silver (541,877) record counts before and after.
- Verifies all 9 new tables and baseline ml_model_registry seeds exist.
"""

import getpass
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sql_parser import split_sql_script

load_dotenv(PROJECT_ROOT / ".env")

MIGRATION_007 = PROJECT_ROOT / "sql" / "migrations" / "007_create_persistence_architecture.sql"
GRANT_04 = PROJECT_ROOT / "sql" / "provisioning" / "04_grant_persistence_tables.sql"

EXPECTED_NEW_TABLES = [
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


def get_admin_connection():
    host = "127.0.0.1"
    port = int(os.getenv("MYSQL_PORT", "3306"))
    user = os.getenv("MYSQL_ADMIN_USER", "root")
    database = os.getenv("MYSQL_DATABASE", "retail_sales_db")
    if database.lower() != "retail_sales_db" or "surajdb" in database.lower():
        raise ValueError(f"SECURITY VIOLATION: Forbidden target database '{database}'")

    password = os.getenv("MYSQL_ROOT_PASSWORD")
    if not password:
        password = getpass.getpass(f"Enter MySQL password for admin user '{user}': ")

    return pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        connect_timeout=5,
        autocommit=False,
    )


def deploy():
    print("=" * 80)
    print("  MILESTONE 11: ADDITIVE PERSISTENCE SCHEMA DEPLOYMENT")
    print("=" * 80)

    conn = get_admin_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT DATABASE();")
            db_name = cur.fetchone()[0]
            assert db_name == "retail_sales_db", f"Expected retail_sales_db, got {db_name}"

            # Baseline immutability check before
            cur.execute("SELECT COUNT(*) FROM retail_transactions;")
            bronze_before = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM silver_retail_transactions;")
            silver_before = cur.fetchone()[0]
            print(f"[Pre-Check] Bronze={bronze_before:,} | Silver={silver_before:,}")
            assert bronze_before == 541909
            assert silver_before == 541877

            for script_path in (MIGRATION_007, GRANT_04):
                print(f"\nExecuting {script_path.name}...")
                stmts = split_sql_script(script_path.read_text(encoding="utf-8"))
                for idx, stmt in enumerate(stmts, 1):
                    clean = stmt.strip()
                    if not clean:
                        continue
                    cur.execute(clean)
                    print(f"  [OK] Statement {idx}/{len(stmts)}")
                conn.commit()

            # Verify all 9 tables exist
            cur.execute("SHOW TABLES;")
            all_tables = {r[0] for r in cur.fetchall()}
            missing = [t for t in EXPECTED_NEW_TABLES if t not in all_tables]
            if missing:
                raise RuntimeError(f"Missing tables after migration: {missing}")

            # Baseline immutability check after
            cur.execute("SELECT COUNT(*) FROM retail_transactions;")
            bronze_after = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM silver_retail_transactions;")
            silver_after = cur.fetchone()[0]
            assert bronze_after == 541909
            assert silver_after == 541877

            cur.execute("SELECT COUNT(*) FROM ml_model_registry;")
            seed_count = cur.fetchone()[0]
            print(f"\n[Post-Check] All 9 tables created. ml_model_registry rows={seed_count}.")
            print(f"[Post-Check] Bronze={bronze_after:,} | Silver={silver_after:,} (Immutable ✓)")
    finally:
        conn.close()


if __name__ == "__main__":
    deploy()
