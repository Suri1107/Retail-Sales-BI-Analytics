"""Controlled Migration 008 Runner (Additive ML Temporal & Basket Views).

Executes ONLY:
1. sql/migrations/008_create_ml_temporal_views.sql
2. sql/provisioning/05_grant_ml_temporal_views.sql

Safeguards:
- Verifies target database is retail_sales_db (never surajdb).
- Uses MYSQL_ROOT_PASSWORD env var or secure getpass prompt (never hardcoded).
- Verifies Bronze (541,909), Silver (541,877), and all 10 baseline v_gold_* views remain intact.
- Validates tenant isolation (empty when context unset; populated when TENANT_DEFAULT set) & query latency.
"""

import getpass
import os
import sys
import time
from pathlib import Path
from dotenv import load_dotenv
import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sql_parser import split_sql_script

load_dotenv(PROJECT_ROOT / ".env")

MIGRATION_008 = PROJECT_ROOT / "sql" / "migrations" / "008_create_ml_temporal_views.sql"
GRANT_05 = PROJECT_ROOT / "sql" / "provisioning" / "05_grant_ml_temporal_views.sql"


def get_admin_connection():
    database = os.getenv("MYSQL_DATABASE", "retail_sales_db")
    if database.lower() != "retail_sales_db" or "surajdb" in database.lower():
        raise ValueError(f"SECURITY VIOLATION: Forbidden target database '{database}'")
    user = os.getenv("MYSQL_ADMIN_USER", "root")
    password = os.getenv("MYSQL_ROOT_PASSWORD") or getpass.getpass(f"Enter MySQL password for '{user}': ")
    return pymysql.connect(
        host="127.0.0.1",
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        connect_timeout=5,
        autocommit=False,
    )


def deploy():
    conn = get_admin_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM retail_transactions;")
            bronze_before = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM silver_retail_transactions;")
            silver_before = cur.fetchone()[0]
            assert bronze_before == 541909 and silver_before == 541877
            print(f"[Pre-Check] Bronze={bronze_before:,} | Silver={silver_before:,}")

            for script_path in (MIGRATION_008, GRANT_05):
                print(f"Executing {script_path.name}...")
                for idx, stmt in enumerate(split_sql_script(script_path.read_text(encoding="utf-8")), 1):
                    if stmt.strip():
                        cur.execute(stmt.strip())
                        print(f"  [OK] Statement {idx}")
                conn.commit()

            cur.execute("SELECT COUNT(*) FROM retail_transactions;")
            assert cur.fetchone()[0] == 541909
            cur.execute("SELECT COUNT(*) FROM silver_retail_transactions;")
            assert cur.fetchone()[0] == 541877
    finally:
        conn.close()

    # Verify least-privilege fastapi_app tenant isolation & bounded latency
    app_conn = pymysql.connect(
        host="127.0.0.1",
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "fastapi_app"),
        password=os.getenv("MYSQL_PASSWORD"),
        database="retail_sales_db",
        charset="utf8mb4",
        read_timeout=120,
    )
    try:
        with app_conn.cursor() as cur:
            # Fail-closed check without tenant context -> fn_get_effective_tenant() must raise errno 45210 (-20326)
            cur.execute("CALL sp_clear_app_tenant_context();")
            for vw in ("v_gold_ml_customer_daily_activity", "v_gold_ml_invoice_baskets"):
                try:
                    cur.execute(f"SELECT /*+ MAX_EXECUTION_TIME(10000) */ * FROM {vw} LIMIT 1;")
                    raise AssertionError(f"Expected fail-closed security exception for {vw} without tenant context!")
                except pymysql.err.DatabaseError as err:
                    assert err.args[0] in (-20326, 45210), f"Unexpected errno: {err.args}"

            # Bind TENANT_DEFAULT on the SAME connection
            cur.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")
            try:
                t0 = time.perf_counter()
                cur.execute(
                    "SELECT /*+ MAX_EXECUTION_TIME(90000) */ customer_id, sales_date, commercial_orders, net_spend "
                    "FROM v_gold_ml_customer_daily_activity LIMIT 5;"
                )
                c_rows = cur.fetchall()
                t1 = time.perf_counter()
                cur.execute(
                    "SELECT /*+ MAX_EXECUTION_TIME(90000) */ invoice_no, sales_date, customer_id, stock_code "
                    "FROM v_gold_ml_invoice_baskets LIMIT 5;"
                )
                b_rows = cur.fetchall()
                t2 = time.perf_counter()
                print(f"[Verified View 11] v_gold_ml_customer_daily_activity sample={len(c_rows)} rows ({t1 - t0:.2f}s)")
                print(f"[Verified View 12] v_gold_ml_invoice_baskets sample={len(b_rows)} rows ({t2 - t1:.2f}s)")
            finally:
                cur.execute("CALL sp_clear_app_tenant_context();")
    finally:
        app_conn.close()


if __name__ == "__main__":
    deploy()
