"""Targeted, Non-Destructive Data Pipeline Diagnostics for Milestone 7.

Executes strictly read-only diagnostics across Bronze, Silver, Registries, and Gold layers.
Adheres to strict safety rules:
- Zero mutations (no INSERT, UPDATE, DELETE, DROP, ALTER, TRUNCATE)
- Never accesses surajdb
- Connects using settings.MYSQL_USER and settings.MYSQL_PASSWORD
"""

import os
import sys
from pathlib import Path
import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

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


def run_pipeline_audit():
    print("=" * 80)
    print("  MILESTONE 7: RETAIL DATA PIPELINE READ-ONLY AUDIT")
    print("=" * 80)

    # Security boundary check
    if not settings.MYSQL_DATABASE or settings.MYSQL_DATABASE.lower() != "retail_sales_db":
        raise ValueError(f"Target database must strictly be 'retail_sales_db', got '{settings.MYSQL_DATABASE}'")
    if "surajdb" in settings.MYSQL_DATABASE.lower():
        raise ValueError("CRITICAL SECURITY VIOLATION: Database 'surajdb' access is strictly forbidden.")

    print(f"Connecting to MySQL '{settings.MYSQL_DATABASE}' on {settings.MYSQL_HOST}:{settings.MYSQL_PORT}...")
    try:
        conn = pymysql.connect(
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            user=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            database=settings.MYSQL_DATABASE,
            connect_timeout=3,
            autocommit=True,
        )
    except Exception as exc:
        print(f"[✗] Connection failed: {exc}")
        sys.exit(1)

    try:
        with conn.cursor() as cur:
            # Identity and Grants
            cur.execute("SELECT USER(), CURRENT_USER(), DATABASE();")
            user_info = cur.fetchone()
            print(f"[✓] Connected as USER: {user_info[0]} | CURRENT_USER: {user_info[1]} | DB: {user_info[2]}")

            print("\n" + "=" * 80)
            print("  TABLE INVENTORY & APPROXIMATE ROWS (information_schema)")
            print("=" * 80)
            cur.execute("""
                SELECT TABLE_NAME, TABLE_TYPE, TABLE_ROWS, DATA_LENGTH, CREATE_TIME
                FROM information_schema.TABLES
                WHERE TABLE_SCHEMA = 'retail_sales_db'
                ORDER BY TABLE_TYPE, TABLE_NAME;
            """)
            tables_info = cur.fetchall()
            for t in tables_info:
                print(f"  {t[1]:12s} | {t[0]:36s} | Rows: {t[2] or 0:>10} | Size: {t[3] or 0:>10} bytes")

            # ------------------------------------------------------------------
            # STEP 1: BRONZE LAYER (retail_transactions)
            # ------------------------------------------------------------------
            print("\n" + "=" * 80)
            print("  STEP 1: BRONZE LAYER (retail_transactions)")
            print("=" * 80)
            try:
                cur.execute("SELECT COUNT(*) FROM retail_transactions;")
                bronze_count = cur.fetchone()[0]
                print(f"  [✓] retail_transactions exact row count: {bronze_count:,}")
                cur.execute("DESCRIBE retail_transactions;")
                print("  Columns:")
                for col in cur.fetchall():
                    print(f"    - {col[0]}: {col[1]} (Nullable: {col[2]})")
                cur.execute("""
                    SELECT 
                        MIN(invoice_date) AS min_date,
                        MAX(invoice_date) AS max_date,
                        COUNT(DISTINCT invoice_no) AS distinct_invoices,
                        COUNT(DISTINCT stock_code) AS distinct_products,
                        COUNT(DISTINCT customer_id) AS distinct_customers,
                        COUNT(DISTINCT country) AS distinct_countries
                    FROM retail_transactions;
                """)
                dist = cur.fetchone()
                print("  Distribution:")
                print(f"    - Date Range:         {dist[0]} to {dist[1]}")
                print(f"    - Distinct Invoices:  {dist[2]:,}")
                print(f"    - Distinct Products:  {dist[3]:,}")
                print(f"    - Distinct Customers: {dist[4]:,}")
                print(f"    - Distinct Countries: {dist[5]:,}")
            except pymysql.Error as err:
                print(f"  [!] Direct query on retail_transactions: [Error {err.args[0]}]: {err.args[1]}")
                print("      (Checking if least-privilege blocks direct select by fastapi_app)")

            # ------------------------------------------------------------------
            # STEP 2: SILVER & PIPELINE INTERMEDIATE LAYERS
            # ------------------------------------------------------------------
            print("\n" + "=" * 80)
            print("  STEP 2: SILVER & INTERMEDIATE PIPELINE TABLES")
            print("=" * 80)
            for tbl in ["stg_retail_transactions", "work_retail_transactions", "silver_retail_transactions", "raw_dataset_uploads"]:
                try:
                    cur.execute(f"SELECT COUNT(*) FROM `{tbl}`;")
                    cnt = cur.fetchone()[0]
                    print(f"  [✓] {tbl:30s}: {cnt:,} records")
                except pymysql.Error as err:
                    print(f"  [!] {tbl:30s}: [Error {err.args[0]}]: {err.args[1]}")

            # ------------------------------------------------------------------
            # STEP 3: ACTIVE DATASET & REGISTRATION TABLES
            # ------------------------------------------------------------------
            print("\n" + "=" * 80)
            print("  STEP 3: ACTIVE DATASET & REGISTRY TABLES")
            print("=" * 80)
            print("  --- app_tenants ---")
            cur.execute("SELECT tenant_id, tenant_name, is_active, created_at FROM app_tenants;")
            tenants = cur.fetchall()
            for t in tenants:
                print(f"    tenant_id={t[0]}, name='{t[1]}', is_active={t[2]}, created_at={t[3]}")

            print("\n  --- tenant_dataset_upload_registry ---")
            cur.execute("SELECT tenant_id, dataset_id, upload_id, worker_id, current_fencing_token, upload_source_type, created_at FROM tenant_dataset_upload_registry;")
            regs = cur.fetchall()
            if not regs:
                print("    (0 records found)")
            for r in regs:
                print(f"    tenant={r[0]}, dataset={r[1]}, upload_id={r[2]}, fencing={r[4]}, type={r[5]}, created={r[6]}")

            print("\n  --- tenant_dataset_prepared_manifest ---")
            cur.execute("SELECT tenant_id, dataset_id, upload_id, fencing_token, status, total_raw_record_count, staged_record_count, valid_work_record_count, prepared_at, committed_at, activated_at FROM tenant_dataset_prepared_manifest;")
            manifests = cur.fetchall()
            if not manifests:
                print("    (0 records found)")
            for m in manifests:
                print(f"    tenant={m[0]}, dataset={m[1]}, upload_id={m[2]}, token={m[3]}, status={m[4]}, raw={m[5]}, staged={m[6]}, valid={m[7]}, prepared={m[8]}, committed={m[9]}, activated={m[10]}")

            print("\n  --- tenant_dataset_active_version ---")
            cur.execute("SELECT tenant_id, dataset_id, active_upload_id, active_fencing_token, activated_by_user, activated_at FROM tenant_dataset_active_version;")
            active_versions = cur.fetchall()
            if not active_versions:
                print("    (0 records found - NO ACTIVE DATASET VERSION REGISTERED FOR ANY TENANT)")
            for a in active_versions:
                print(f"    tenant={a[0]}, dataset={a[1]}, active_upload_id={a[2]}, active_fencing_token={a[3]}, activated_by={a[4]}, activated_at={a[5]}")

            # ------------------------------------------------------------------
            # STEP 4: GOLD LAYER (10 Analytical Views under TENANT_DEFAULT context)
            # ------------------------------------------------------------------
            print("\n" + "=" * 80)
            print("  STEP 4: GOLD LAYER (10 Analytical Views under TENANT_DEFAULT)")
            print("=" * 80)
            try:
                cur.execute("CALL sp_set_app_tenant_context('TENANT_DEFAULT');")
                cur.execute("SELECT fn_get_effective_tenant();")
                eff_tenant = cur.fetchone()[0]
                print(f"  [✓] Set tenant context successfully: fn_get_effective_tenant() = '{eff_tenant}'")

                for v_name in EXPECTED_10_GOLD_VIEWS:
                    try:
                        cur.execute(f"SELECT COUNT(*) FROM `{v_name}`;")
                        row_cnt = cur.fetchone()[0]
                        print(f"  [✓] {v_name:40s}: {row_cnt:>8} rows")
                    except pymysql.Error as v_err:
                        print(f"  [✗] {v_name:40s}: [Error {v_err.args[0]}]: {v_err.args[1]}")

                cur.execute("CALL sp_clear_app_tenant_context();")
                print("  [✓] Connection context cleared (sp_clear_app_tenant_context).")
            except pymysql.Error as err:
                print(f"  [✗] Failed to set tenant context or query Gold views: {err}")

            # ------------------------------------------------------------------
            # Stored Procedures Inventory
            # ------------------------------------------------------------------
            print("\n" + "=" * 80)
            print("  STORED PROCEDURES & ROUTINES INVENTORY")
            print("=" * 80)
            cur.execute("""
                SELECT ROUTINE_TYPE, ROUTINE_NAME, DEFINER, SECURITY_TYPE
                FROM information_schema.ROUTINES
                WHERE ROUTINE_SCHEMA = 'retail_sales_db'
                ORDER BY ROUTINE_TYPE, ROUTINE_NAME;
            """)
            routines = cur.fetchall()
            for r in routines:
                print(f"  {r[0]:10s} | {r[1]:38s} | Definer: {r[2]:30s} | Sec: {r[3]}")

    finally:
        conn.close()
    print("\n" + "=" * 80)
    print("  AUDIT EXECUTION FINISHED (Read-Only)")
    print("=" * 80)


if __name__ == "__main__":
    run_pipeline_audit()
