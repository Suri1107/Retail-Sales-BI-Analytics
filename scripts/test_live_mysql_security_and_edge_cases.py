"""Actual Live MySQL Integration Tests for Security, Isolation, and Pool Lifecycle.

Distinguishes live database integration tests from static mock tests.
Executes against retail_sales_db as fastapi_app@localhost.
"""

import sys
import time
from pathlib import Path
import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import settings

def run_live_tests():
    print("=" * 80)
    print("  ACTUAL LIVE MYSQL INTEGRATION TESTS (retail_sales_db)")
    print("=" * 80)

    results = {}

    # --------------------------------------------------------------------------
    # TEST 1: Missing Session Context Fail-Closed Test
    # --------------------------------------------------------------------------
    print("\n--- Test 1: Missing Session Context Fail-Closed Enforcement ---")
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
            cur.execute("SET @app_verified_tenant_id = NULL;")
            try:
                cur.execute("SELECT * FROM v_gold_sales_overview;")
                results["test_1_missing_context"] = "FAIL: Expected exception but query succeeded!"
                print("  [✗] FAIL: Query succeeded without tenant context!")
            except pymysql.MySQLError as err:
                msg = str(err)
                if "Application tenant context unset" in msg:
                    results["test_1_missing_context"] = f"PASS: Blocked with fail-closed error ({msg.split(',')[1].strip()})"
                    print(f"  [✓] PASS: Correctly blocked by MySQL engine: {msg}")
                else:
                    results["test_1_missing_context"] = f"FAIL: Unexpected error: {msg}"
                    print(f"  [✗] FAIL: Unexpected error: {msg}")
    finally:
        conn.close()

    # --------------------------------------------------------------------------
    # TEST 2: Inactive / Unregistered Tenant Fail-Closed Test
    # --------------------------------------------------------------------------
    print("\n--- Test 2: Inactive / Unregistered Tenant Fail-Closed Enforcement ---")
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
            cur.execute("SET @app_verified_tenant_id = 'NON_EXISTENT_OR_INACTIVE_TENANT';")
            try:
                cur.execute("SELECT * FROM v_gold_sales_overview;")
                results["test_2_inactive_tenant"] = "FAIL: Expected exception but query succeeded!"
                print("  [✗] FAIL: Query succeeded for non-existent tenant!")
            except pymysql.MySQLError as err:
                msg = str(err)
                if "Specified tenant is inactive or does not exist" in msg:
                    results["test_2_inactive_tenant"] = f"PASS: Blocked with fail-closed error ({msg.split(',')[1].strip()})"
                    print(f"  [✓] PASS: Correctly blocked by MySQL engine: {msg}")
                else:
                    results["test_2_inactive_tenant"] = f"FAIL: Unexpected error: {msg}"
                    print(f"  [✗] FAIL: Unexpected error: {msg}")
    finally:
        conn.close()

    # --------------------------------------------------------------------------
    # TEST 3: Pooled Connection Context Clearing & Reuse Test
    # --------------------------------------------------------------------------
    print("\n--- Test 3: Connection Pool Context Reset Lifecycle ---")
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
            # 1. Bind tenant
            cur.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")
            cur.execute("SELECT @app_verified_tenant_id;")
            val1 = cur.fetchone()[0]
            assert val1 == "TENANT_DEFAULT", "Context binding failed!"
            print(f"  [✓] Context bound: @app_verified_tenant_id = '{val1}'")

            # 2. Release back to pool
            cur.execute("CALL sp_clear_app_tenant_context();")
            cur.execute("SELECT @app_verified_tenant_id;")
            val2 = cur.fetchone()[0]
            assert val2 is None, "Context clear failed!"
            print(f"  [✓] Context cleared on pool release: @app_verified_tenant_id = {val2}")

            # 3. Subsequent query on reused connection must fail closed
            try:
                cur.execute("SELECT * FROM v_gold_sales_overview;")
                results["test_3_pool_reuse"] = "FAIL: Reused connection permitted query after clear!"
                print("  [✗] FAIL: Reused connection executed query without rebinding!")
            except pymysql.MySQLError as err:
                msg = str(err)
                assert "Application tenant context unset" in msg
                results["test_3_pool_reuse"] = "PASS: Reused connection strictly blocked until next sp_set call"
                print(f"  [✓] PASS: Reused connection strictly blocked: {msg}")
    finally:
        conn.close()

    # --------------------------------------------------------------------------
    # TEST 4: Active Dataset Version Scoping Test
    # --------------------------------------------------------------------------
    print("\n--- Test 4: Active Dataset Version Pointer Scoping ---")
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
            cur.execute("""
                SELECT tenant_id, dataset_id, active_upload_id, active_fencing_token
                FROM tenant_dataset_active_version
                WHERE tenant_id = 'TENANT_DEFAULT';
            """)
            av = cur.fetchone()
            print(f"  [✓] Active Version: tenant={av[0]}, dataset={av[1]}, upload_id={av[2]}, fencing_token={av[3]}")
            assert av[0] == "TENANT_DEFAULT"
            assert av[1] == "ONLINE_RETAIL"
            assert av[2] == "UPL_LEGACY_BRONZE_001"
            assert av[3] == 1
            results["test_4_active_version"] = f"PASS: Bound to upload {av[2]} token {av[3]}"
    finally:
        conn.close()

    # --------------------------------------------------------------------------
    # TEST 5: Direct Table Access Least-Privilege Guard
    # --------------------------------------------------------------------------
    print("\n--- Test 5: Least-Privilege Direct Table Access Prevention ---")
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
            for tbl in ["retail_transactions", "silver_retail_transactions", "work_retail_transactions"]:
                try:
                    cur.execute(f"SELECT COUNT(*) FROM `{tbl}`;")
                    results[f"test_5_{tbl}"] = f"FAIL: fastapi_app permitted to query {tbl} directly!"
                    print(f"  [✗] FAIL: Permitted to query {tbl}!")
                except pymysql.MySQLError as err:
                    if err.args[0] == 1142:
                        results[f"test_5_{tbl}"] = f"PASS: Direct SELECT denied (Error 1142)"
                        print(f"  [✓] PASS: Direct SELECT on `{tbl}` denied by MySQL (Error 1142)")
                    else:
                        results[f"test_5_{tbl}"] = f"FAIL: Unexpected error {err}"
    finally:
        conn.close()

    print("\n" + "=" * 80)
    print("  ALL LIVE MYSQL INTEGRATION TESTS COMPLETED")
    print("=" * 80)
    for k, v in results.items():
        print(f"  {k:30s}: {v}")

if __name__ == "__main__":
    run_live_tests()
