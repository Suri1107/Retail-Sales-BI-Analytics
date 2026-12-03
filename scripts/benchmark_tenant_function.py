"""Benchmark query performance with and without fn_get_effective_tenant."""

import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pymysql
from backend.app.core.config import settings

conn = pymysql.connect(
    host=settings.MYSQL_HOST,
    port=settings.MYSQL_PORT,
    user=settings.MYSQL_USER,
    password=settings.MYSQL_PASSWORD,
    database=settings.MYSQL_DATABASE,
    read_timeout=300,
    connect_timeout=5,
)

try:
    with conn.cursor() as cur:
        cur.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")

        # Measure fn_get_effective_tenant() execution time alone for 1 call
        t0 = time.time()
        for _ in range(1000):
            cur.execute("SELECT fn_get_effective_tenant();")
        t_1000 = time.time() - t0
        print(f"1,000 calls to fn_get_effective_tenant(): {t_1000:.4f}s")
        print(f"Estimated overhead for 541,877 calls: {(t_1000 / 1000) * 541877:.2f} seconds!")

        # Measure v_gold_sales_overview execution time
        t0 = time.time()
        print("\nExecuting SELECT * FROM v_gold_sales_overview...")
        cur.execute("SELECT * FROM v_gold_sales_overview;")
        row = cur.fetchone()
        t_view = time.time() - t0
        print(f"[✓] v_gold_sales_overview elapsed: {t_view:.2f}s")

        cur.execute("CALL sp_clear_app_tenant_context();")

finally:
    conn.close()
