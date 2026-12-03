"""Verify Gold views and executive sales overview metrics."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pymysql
from backend.app.core.config import settings

EXPECTED_10_GOLD_VIEWS = [
    "v_gold_sales_overview",
    "v_gold_executive_daily_sales",
    "v_gold_monthly_sales_trends",
    "v_gold_product_performance",
    "v_gold_customer_rfm_segmentation",
    "v_gold_country_performance",
    "v_gold_cancellation_and_churn_analysis",
    "v_gold_product_affinity",
    "v_gold_data_quality_metrics",
    "v_gold_data_quality_exceptions",
]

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
        cur.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")
        print("GOLD VIEWS LIVE RECORD COUNTS (TENANT_DEFAULT):")
        for v in EXPECTED_10_GOLD_VIEWS:
            cur.execute(f"SELECT COUNT(*) FROM `{v}`;")
            cnt = cur.fetchone()[0]
            print(f"  {v:40s}: {cnt:>8,} rows")

        print("\nEXECUTIVE SALES OVERVIEW (Top-line KPIs):")
        cur.execute("SELECT * FROM v_gold_sales_overview;")
        desc = [d[0] for d in cur.description]
        row = cur.fetchone()
        for col, val in zip(desc, row):
            print(f"  {col:25s}: {val}")

        cur.execute("CALL sp_clear_app_tenant_context();")
finally:
    conn.close()
