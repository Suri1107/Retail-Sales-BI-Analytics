"""Fetch executive sales overview and time it."""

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
    read_timeout=180,
    connect_timeout=5,
)

try:
    with conn.cursor() as cur:
        cur.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")
        t0 = time.time()
        print("Executing SELECT * FROM v_gold_sales_overview...")
        cur.execute("SELECT * FROM v_gold_sales_overview;")
        row = cur.fetchone()
        desc = [d[0] for d in cur.description]
        elapsed = time.time() - t0
        print(f"\n[✓] Fetched v_gold_sales_overview in {elapsed:.2f} seconds:")
        for k, v in zip(desc, row):
            print(f"  {k:25s}: {v}")
        cur.execute("CALL sp_clear_app_tenant_context();")
finally:
    conn.close()
