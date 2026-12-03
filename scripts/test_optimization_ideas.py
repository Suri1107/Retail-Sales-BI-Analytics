"""Test performance difference with optimized tenant binding."""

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

        # Approach 1: Filter on av.tenant_id = fn_get_effective_tenant()
        q_opt1 = """
        SELECT
            sr.tenant_id,
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) AS total_orders,
            COUNT(DISTINCT sr.customer_id) AS total_customers,
            COUNT(DISTINCT CASE WHEN sr.is_guest_checkout = TRUE THEN sr.invoice_no END) AS guest_orders,
            SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) AS total_units_sold,
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00) AS gross_sales,
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00) AS credit_note_refunds,
            COALESCE(SUM(CASE 
                WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount 
                WHEN sr.transaction_type = 'CREDIT_NOTE' THEN sr.total_amount 
                ELSE 0.00 
            END), 0.00) AS net_sales
        FROM tenant_dataset_active_version av
        JOIN silver_retail_transactions sr
          ON av.tenant_id = sr.tenant_id
         AND av.dataset_id = sr.dataset_id
         AND av.active_upload_id = sr.upload_id
         AND av.active_fencing_token = sr.fencing_token
        WHERE av.tenant_id = fn_get_effective_tenant()
        GROUP BY sr.tenant_id;
        """

        print("Testing Approach 1: av.tenant_id = fn_get_effective_tenant()...")
        t0 = time.time()
        cur.execute(q_opt1)
        row = cur.fetchone()
        t1 = time.time() - t0
        print(f"[✓] Approach 1 elapsed: {t1:.2f}s (Result: {row[:5]})")

        # Approach 2: What if we evaluate WHERE av.tenant_id = @app_verified_tenant_id or evaluate constant?
        q_opt2 = """
        SELECT
            sr.tenant_id,
            COUNT(DISTINCT CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.invoice_no END) AS total_orders,
            COUNT(DISTINCT sr.customer_id) AS total_customers,
            COUNT(DISTINCT CASE WHEN sr.is_guest_checkout = TRUE THEN sr.invoice_no END) AS guest_orders,
            SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.quantity ELSE 0 END) AS total_units_sold,
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount ELSE 0.00 END), 0.00) AS gross_sales,
            COALESCE(SUM(CASE WHEN sr.transaction_type = 'CREDIT_NOTE' THEN ABS(sr.total_amount) ELSE 0.00 END), 0.00) AS credit_note_refunds,
            COALESCE(SUM(CASE 
                WHEN sr.transaction_type = 'COMMERCIAL_SALE' THEN sr.total_amount 
                WHEN sr.transaction_type = 'CREDIT_NOTE' THEN sr.total_amount 
                ELSE 0.00 
            END), 0.00) AS net_sales
        FROM tenant_dataset_active_version av
        JOIN silver_retail_transactions sr
          ON av.tenant_id = sr.tenant_id
         AND av.dataset_id = sr.dataset_id
         AND av.active_upload_id = sr.upload_id
         AND av.active_fencing_token = sr.fencing_token
        WHERE av.tenant_id = 'TENANT_DEFAULT'
        GROUP BY sr.tenant_id;
        """
        print("\nTesting Approach 2: Constant tenant 'TENANT_DEFAULT'...")
        t0 = time.time()
        cur.execute(q_opt2)
        row = cur.fetchone()
        t2 = time.time() - t0
        print(f"[✓] Approach 2 elapsed: {t2:.2f}s (Result: {row[:5]})")

        cur.execute("CALL sp_clear_app_tenant_context();")

finally:
    conn.close()
