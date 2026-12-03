"""Post-Optimization Verification & Invariant Audit Script for Milestone 8."""

import sys
import time
from pathlib import Path
import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import settings

BASELINE_METRICS = {
    "gross_sales": 10576680.02,
    "net_sales": 9679867.53,
    "credit_note_refunds": 896812.49,
    "total_orders": 19865,
    "total_customers": 4372,
    "average_order_value": 487.28,
    "return_rate_pct": 8.48,
}

EXPECTED_10_VIEWS = [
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


def verify_gold_views():
    print("=" * 80)
    print("  MILESTONE 8: GOLD LAYER VIEWS VERIFICATION")
    print("=" * 80)

    conn = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=settings.MYSQL_DATABASE,
        read_timeout=60,
        connect_timeout=5,
    )

    try:
        with conn.cursor() as cur:
            cur.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")

            # 1. Executive Sales Overview Invariant Check
            print("\n1. Testing v_gold_sales_overview...")
            t0 = time.time()
            cur.execute("SELECT * FROM v_gold_sales_overview;")
            row = cur.fetchone()
            elapsed = time.time() - t0
            desc = [d[0] for d in cur.description]
            actual = dict(zip(desc, row))

            print(f"   Elapsed: {elapsed:.3f}s (Target: < 1.5s)")
            print("\n   --- METRIC INVARIANT RECONCILIATION ---")
            all_match = True
            for k, expected_v in BASELINE_METRICS.items():
                act_v = float(actual[k])
                diff = abs(act_v - expected_v)
                status = "PASS" if diff < 0.01 else f"FAIL (diff: {diff})"
                if diff >= 0.01:
                    all_match = False
                print(f"   {k:25s} | Expected: {expected_v:>12,.2f} | Actual: {act_v:>12,.2f} | {status}")

            if not all_match:
                raise ValueError("Metric invariant failure: Baseline metrics do not match actual output!")
            print("\n   [✓] All baseline business metrics MATCH 100%!")

            # 2. Timing check on remaining views
            print("\n2. Testing remaining Gold Views response times...")
            for v_name in EXPECTED_10_VIEWS[1:]:
                t0 = time.time()
                cur.execute(f"SELECT COUNT(*) FROM `{v_name}`;")
                cnt = cur.fetchone()[0]
                elapsed = time.time() - t0
                status = "PASS (<1.5s)" if elapsed < 1.5 else f"SLOW ({elapsed:.2f}s)"
                print(f"   {v_name:38s}: {cnt:>6,} rows | {elapsed:>6.3f}s | {status}")

            cur.execute("CALL sp_clear_app_tenant_context();")

    finally:
        conn.close()


if __name__ == "__main__":
    verify_gold_views()
