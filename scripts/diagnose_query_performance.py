"""Detailed Performance Diagnostics for Gold Analytical Views."""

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

TAB_QUERIES = [
    ("Executive Overview", "SELECT * FROM v_gold_sales_overview LIMIT 1;"),
    ("Daily Sales (Trends Tab)", "SELECT * FROM v_gold_executive_daily_sales ORDER BY sale_date DESC LIMIT 45;"),
    ("Monthly Trends Tab", "SELECT * FROM v_gold_monthly_sales_trends ORDER BY sales_year DESC, sales_month DESC LIMIT 36;"),
    ("Product Performance Tab", "SELECT * FROM v_gold_product_performance ORDER BY net_revenue DESC LIMIT 50;"),
    ("Customer RFM Tab", "SELECT * FROM v_gold_customer_rfm_segmentation ORDER BY monetary_value DESC LIMIT 50;"),
    ("Country Performance Tab", "SELECT * FROM v_gold_country_performance ORDER BY net_sales DESC LIMIT 10;"),
    ("Cancellation & Churn Tab", "SELECT * FROM v_gold_cancellation_and_churn_analysis LIMIT 50;"),
    ("Data Quality Metrics Tab", "SELECT * FROM v_gold_data_quality_metrics;"),
]

try:
    with conn.cursor() as cur:
        cur.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")

        print("=" * 80)
        print("  1. EXPLAIN SELECT * FROM v_gold_sales_overview")
        print("=" * 80)
        cur.execute("EXPLAIN SELECT * FROM v_gold_sales_overview;")
        desc = [d[0] for d in cur.description]
        print(f"{'id':3s} | {'select_type':15s} | {'table':28s} | {'type':8s} | {'possible_keys':30s} | {'key':25s} | {'rows':10s} | {'Extra'}")
        print("-" * 140)
        for row in cur.fetchall():
            print(f"{row[0]!s:3s} | {row[1]!s:15s} | {row[2]!s:28s} | {row[3]!s:8s} | {row[4]!s:30s} | {row[5]!s:25s} | {row[8]!s:10s} | {row[11]!s}")

        print("\n" + "=" * 80)
        print("  2. EXPLAIN ANALYZE SELECT * FROM v_gold_sales_overview")
        print("=" * 80)
        try:
            cur.execute("EXPLAIN ANALYZE SELECT * FROM v_gold_sales_overview;")
            for row in cur.fetchall():
                print(row[0])
        except Exception as e:
            print(f"EXPLAIN ANALYZE error: {e}")

        print("\n" + "=" * 80)
        print("  3. EXECUTION TIME OF ALL 7 DASHBOARD TAB QUERIES")
        print("=" * 80)
        for label, q in TAB_QUERIES:
            t0 = time.time()
            try:
                cur.execute(q)
                rows = cur.fetchall()
                elapsed = time.time() - t0
                status = "✓ OK" if elapsed < 15.0 else "✗ TIMEOUT RISK (>15s)"
                print(f"  {label:28s}: {elapsed:>6.2f}s ({len(rows):>4} rows) [{status}]")
            except Exception as e:
                elapsed = time.time() - t0
                print(f"  {label:28s}: {elapsed:>6.2f}s [ERROR: {e}]")

        print("\n" + "=" * 80)
        print("  4. INDEXES ON silver_retail_transactions")
        print("=" * 80)
        try:
            cur.execute("SHOW INDEX FROM silver_retail_transactions;")
            for row in cur.fetchall():
                print(f"  Table: {row[0]}, Non_unique: {row[1]}, Key_name: {row[2]}, Seq: {row[3]}, Column: {row[4]}")
        except Exception as e:
            print(f"  Cannot inspect indexes directly as fastapi_app: {e}")

        cur.execute("CALL sp_clear_app_tenant_context();")

finally:
    conn.close()
