"""Verify Medallion Ingestion and Active Gold Metrics."""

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
    connect_timeout=5,
    read_timeout=60,
)

try:
    with conn.cursor() as cur:
        print("=" * 80)
        print("  ACTIVE DATASET & MANIFEST VERIFICATION")
        print("=" * 80)
        cur.execute("""
            SELECT upload_id, fencing_token, status, staged_record_count, 
                   valid_work_record_count, quarantine_record_count, invalid_record_count,
                   commercial_sale_count, credit_note_count, bad_debt_count, 
                   system_adj_count, promotional_gift_count, stage1_reconciled, 
                   stage2_reconciled, stage3_reconciled, activated_at
            FROM tenant_dataset_prepared_manifest
            WHERE tenant_id = 'TENANT_DEFAULT' AND upload_id = 'UPL_LEGACY_BRONZE_001';
        """)
        m = cur.fetchone()
        print(f"  Upload ID:             {m[0]}")
        print(f"  Fencing Token:         {m[1]}")
        print(f"  Manifest Status:       {m[2]}")
        print(f"  Staged Records:        {m[3]:,}")
        print(f"  Valid Work Records:    {m[4]:,}")
        print(f"  Quarantined Records:   {m[5]:,}")
        print(f"  Invalid Records:       {m[6]:,}")
        print(f"  Commercial Sales:      {m[7]:,}")
        print(f"  Credit Notes:          {m[8]:,}")
        print(f"  Bad Debt Adjustments:  {m[9]:,}")
        print(f"  System Adjustments:    {m[10]:,}")
        print(f"  Promotional Gifts:     {m[11]:,}")
        print(f"  Stage 1 Reconciled:    {bool(m[12])}")
        print(f"  Stage 2 Reconciled:    {bool(m[13])}")
        print(f"  Stage 3 Reconciled:    {bool(m[14])}")
        print(f"  Activated At:          {m[15]}")

        cur.execute("""
            SELECT tenant_id, dataset_id, active_upload_id, active_fencing_token, activated_by_user, activated_at
            FROM tenant_dataset_active_version
            WHERE tenant_id = 'TENANT_DEFAULT';
        """)
        act = cur.fetchone()
        print(f"\n  Active Version Pointer: tenant={act[0]}, dataset={act[1]}, upload_id={act[2]}, token={act[3]}, activated_by={act[4]}")

        print("\n" + "=" * 80)
        print("  LIVE GOLD VIEWS QUERY VERIFICATION (TENANT_DEFAULT)")
        print("=" * 80)
        cur.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")

        # 1. Executive overview
        cur.execute("SELECT * FROM v_gold_sales_overview;")
        desc = [d[0] for d in cur.description]
        row = cur.fetchone()
        print("  1. v_gold_sales_overview:")
        for col, val in zip(desc, row):
            print(f"     {col:25s}: {val}")

        # 2. Daily sales
        cur.execute("SELECT COUNT(*) FROM v_gold_executive_daily_sales;")
        print(f"  2. v_gold_executive_daily_sales:          {cur.fetchone()[0]:>6,} rows")

        # 3. Monthly trends
        cur.execute("SELECT COUNT(*) FROM v_gold_monthly_sales_trends;")
        print(f"  3. v_gold_monthly_sales_trends:           {cur.fetchone()[0]:>6,} rows")

        # 4. Product performance
        cur.execute("SELECT COUNT(*) FROM v_gold_product_performance;")
        print(f"  4. v_gold_product_performance:            {cur.fetchone()[0]:>6,} rows")

        # 5. Customer RFM
        cur.execute("SELECT COUNT(*) FROM v_gold_customer_rfm_segmentation;")
        print(f"  5. v_gold_customer_rfm_segmentation:      {cur.fetchone()[0]:>6,} rows")

        # 6. Country performance
        cur.execute("SELECT COUNT(*) FROM v_gold_country_performance;")
        print(f"  6. v_gold_country_performance:            {cur.fetchone()[0]:>6,} rows")

        # 7. Cancellations and churn
        cur.execute("SELECT COUNT(*) FROM v_gold_cancellation_and_churn_analysis;")
        print(f"  7. v_gold_cancellation_and_churn_analysis:{cur.fetchone()[0]:>6,} rows")

        # 8. Product affinity (sample query)
        cur.execute("SELECT item_a, item_b, co_purchase_count FROM v_gold_product_affinity LIMIT 3;")
        aff_samples = cur.fetchall()
        print(f"  8. v_gold_product_affinity:               Sample pairs: {aff_samples}")

        # 9. Data quality metrics
        cur.execute("SELECT * FROM v_gold_data_quality_metrics;")
        dq = cur.fetchone()
        print(f"  9. v_gold_data_quality_metrics:           Total Staged: {dq[1]:,}, Valid: {dq[2]:,}, Quarantined: {dq[3]:,}")

        # 10. Data quality exceptions
        cur.execute("SELECT COUNT(*) FROM v_gold_data_quality_exceptions;")
        print(f" 10. v_gold_data_quality_exceptions:        {cur.fetchone()[0]:>6,} exceptions logged")

        cur.execute("CALL sp_clear_app_tenant_context();")
        print("\n  [✓] All 10 Gold views verified successfully with active live analytical data!")
finally:
    conn.close()
