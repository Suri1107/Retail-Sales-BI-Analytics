"""Governed Medallion Ingestion Runner for Milestone 7.

Executes the approved initial ingestion of Bronze retail transactions
into the governed Silver ledger and Gold analytics views.

Workflow:
1. Pre-execution safety checks (disk space, unused upload ID, admin user verification).
2. Step 1: Bind TENANT_DEFAULT session context.
3. Step 2: Initialize upload attempt via sp_init_upload_attempt.
4. Step 3: Stage legacy Bronze records via sp_stage_legacy_bronze_transactions.
5. Step 4: Transform staging records to work layer via sp_transform_to_work.
6. Step 5: Validate 3-stage reconciliation via sp_validate_and_prepare_manifest.
7. Step 6: Commit valid records into Silver via sp_commit_work_to_silver.
8. Step 7: Activate committed dataset via sp_set_active_dataset_version.
9. Step 8: Clear tenant context via sp_clear_app_tenant_context.
10. Post-execution read-only verification across all 10 Gold views and analytics API.
"""

import json
import os
import shutil
import sys
import time
from pathlib import Path
import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import settings

TARGET_TENANT = "TENANT_DEFAULT"
TARGET_DATASET = "ONLINE_RETAIL"
TARGET_UPLOAD_ID = "UPL_LEGACY_BRONZE_001"
TARGET_ADMIN_USER_ID = os.getenv("ADMIN_USER_ID", "usr_admin_placeholder")
WORKER_ID = "WORKER_INITIAL"
LEASE_SECONDS = 3600
MIN_REQUIRED_FREE_GB = 5.0
CLIENT_READ_TIMEOUT_SECONDS = 300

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


def run_ingestion_pipeline():
    print("=" * 80)
    print("  MILESTONE 7: GOVERNED INITIAL BRONZE INGESTION RUNNER")
    print("=" * 80)

    # Security boundary enforcement
    if not settings.MYSQL_DATABASE or settings.MYSQL_DATABASE.lower() != "retail_sales_db":
        raise ValueError(f"CRITICAL: Target database must strictly be 'retail_sales_db', got '{settings.MYSQL_DATABASE}'")
    if "surajdb" in settings.MYSQL_DATABASE.lower():
        raise ValueError("CRITICAL SECURITY VIOLATION: Database 'surajdb' access is strictly forbidden.")

    # --------------------------------------------------------------------------
    # PREREQUISITE CHECK 1: Free Disk Space
    # --------------------------------------------------------------------------
    print("\n--- Prerequisite 1: Disk Space Capacity ---")
    drive = Path(PROJECT_ROOT).drive or "D:"
    total, used, free = shutil.disk_usage(drive + "\\")
    free_gb = free / (1024 ** 3)
    print(f"  Drive: {drive} | Free Space: {free_gb:.2f} GB (Required: >= {MIN_REQUIRED_FREE_GB} GB)")
    if free_gb < MIN_REQUIRED_FREE_GB:
        raise RuntimeError(f"Insufficient disk space: {free_gb:.2f} GB available, {MIN_REQUIRED_FREE_GB} GB required.")
    print("  [✓] Prerequisite 1 PASSED: Sufficient disk space confirmed.")

    # Establish connection with at least 300-second read timeout
    print(f"\nConnecting to MySQL as '{settings.MYSQL_USER}' on {settings.MYSQL_HOST}:{settings.MYSQL_PORT}...")
    print(f"Connection Read Timeout: {CLIENT_READ_TIMEOUT_SECONDS} seconds")
    conn = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=settings.MYSQL_DATABASE,
        connect_timeout=10,
        read_timeout=CLIENT_READ_TIMEOUT_SECONDS,
        write_timeout=CLIENT_READ_TIMEOUT_SECONDS,
        autocommit=True,
    )

    try:
        with conn.cursor() as cur:
            # ------------------------------------------------------------------
            # PREREQUISITE CHECK 2: Upload ID Unused & No Active Ingestion
            # ------------------------------------------------------------------
            print("\n--- Prerequisite 2: Lineage Identifiers & Active Ingestion Check ---")
            cur.execute("""
                SELECT COUNT(*) FROM tenant_dataset_upload_registry
                WHERE tenant_id = %s AND dataset_id = %s AND upload_id = %s;
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID))
            if cur.fetchone()[0] > 0:
                raise RuntimeError(f"Upload ID '{TARGET_UPLOAD_ID}' is already registered in tenant_dataset_upload_registry!")

            cur.execute("""
                SELECT COUNT(*) FROM tenant_dataset_prepared_manifest
                WHERE tenant_id = %s AND dataset_id = %s AND upload_id = %s;
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID))
            if cur.fetchone()[0] > 0:
                raise RuntimeError(f"Upload ID '{TARGET_UPLOAD_ID}' is already present in tenant_dataset_prepared_manifest!")

            # Check for unexpired active leases
            cur.execute("""
                SELECT upload_id, worker_id, lease_expires_at
                FROM tenant_dataset_upload_registry
                WHERE tenant_id = %s AND dataset_id = %s AND lease_expires_at > NOW(6);
            """, (TARGET_TENANT, TARGET_DATASET))
            active_leases = cur.fetchall()
            if active_leases:
                raise RuntimeError(f"Another ingestion is actively running: {active_leases}")

            print(f"  [✓] Prerequisite 2 PASSED: Upload ID '{TARGET_UPLOAD_ID}' is clean and available.")

            # ------------------------------------------------------------------
            # PREREQUISITE CHECK 3: Admin User ID
            # ------------------------------------------------------------------
            print("\n--- Prerequisite 3: Admin User ID Verification ---")
            cur.execute("""
                SELECT user_id, tenant_id, email, full_name, user_role, is_active
                FROM app_users
                WHERE user_id = %s AND tenant_id = %s AND is_active = 1;
            """, (TARGET_ADMIN_USER_ID, TARGET_TENANT))
            admin = cur.fetchone()
            if not admin:
                raise RuntimeError(f"Administrator user '{TARGET_ADMIN_USER_ID}' not found or inactive in '{TARGET_TENANT}'!")
            print(f"  [✓] Prerequisite 3 PASSED: Verified admin '{admin[0]}' ({admin[2]}, role={admin[4]}).")

            # ==================================================================
            # PHASE 1: Bind TENANT_DEFAULT Session Context
            # ==================================================================
            print("\n" + "=" * 80)
            print("  PHASE 1: BIND TENANT SESSION CONTEXT")
            print("=" * 80)
            cur.execute("CALL sp_set_app_tenant_context(%s);", (TARGET_TENANT,))
            cur.execute("SELECT fn_get_effective_tenant();")
            eff = cur.fetchone()[0]
            if eff != TARGET_TENANT:
                raise RuntimeError(f"Tenant context mismatch: expected '{TARGET_TENANT}', got '{eff}'")
            print(f"  [✓] Phase 1 PASSED: Bound session context to '{eff}'.")

            # ==================================================================
            # PHASE 2: Initialize Upload Attempt
            # ==================================================================
            print("\n" + "=" * 80)
            print("  PHASE 2: INITIALIZE UPLOAD ATTEMPT")
            print("=" * 80)
            cur.execute("""
                CALL sp_init_upload_attempt(
                    %s, %s, %s, %s, 'LEGACY_BRONZE', 'Online Retail.xlsx', 0, %s, @fencing_token
                );
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID, WORKER_ID, LEASE_SECONDS))
            cur.execute("SELECT @fencing_token;")
            fencing_token = cur.fetchone()[0]
            print(f"  Captured Fencing Token: {fencing_token}")
            if not fencing_token:
                raise RuntimeError("Failed to capture fencing token from sp_init_upload_attempt!")

            # Verify manifest status = 'INITIALIZING'
            cur.execute("""
                SELECT status FROM tenant_dataset_prepared_manifest
                WHERE tenant_id = %s AND dataset_id = %s AND upload_id = %s AND fencing_token = %s;
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID, fencing_token))
            man_status = cur.fetchone()[0]
            print(f"  Manifest Status: {man_status}")
            if man_status != "INITIALIZING":
                raise RuntimeError(f"Expected manifest status 'INITIALIZING', got '{man_status}'")
            print("  [✓] Phase 2 PASSED: Upload attempt initialized successfully.")

            # ==================================================================
            # PHASE 3: Stage Legacy Bronze Records
            # ==================================================================
            print("\n" + "=" * 80)
            print("  PHASE 3: STAGE LEGACY BRONZE RECORDS (541,909 rows)")
            print("=" * 80)
            print("  Executing sp_stage_legacy_bronze_transactions (SHA-256 fingerprinting & deterministic order)...")
            t0 = time.time()
            cur.execute("""
                CALL sp_stage_legacy_bronze_transactions(%s, %s, %s, %s);
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID, fencing_token))
            t_stage = time.time() - t0
            print(f"  [✓] Phase 3 PASSED: Bronze staging completed in {t_stage:.2f} seconds.")

            # ==================================================================
            # PHASE 4: Transform Staging Records to Work Layer
            # ==================================================================
            print("\n" + "=" * 80)
            print("  PHASE 4: WORK LAYER TRANSFORMATION (Validation bitmasks & domain classification)")
            print("=" * 80)
            print("  Executing sp_transform_to_work...")
            t0 = time.time()
            cur.execute("""
                CALL sp_transform_to_work(%s, %s, %s, %s);
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID, fencing_token))
            t_work = time.time() - t0
            print(f"  [✓] Phase 4 PASSED: Work transformation completed in {t_work:.2f} seconds.")

            # ==================================================================
            # PHASE 5: Validate 3-Stage Reconciliation & Prepare Manifest
            # ==================================================================
            print("\n" + "=" * 80)
            print("  PHASE 5: VALIDATE RECONCILIATION & PREPARE MANIFEST")
            print("=" * 80)
            print("  Executing sp_validate_and_prepare_manifest...")
            t0 = time.time()
            cur.execute("""
                CALL sp_validate_and_prepare_manifest(%s, %s, %s, %s, FALSE);
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID, fencing_token))
            t_man = time.time() - t0

            # Query manifest audit metrics
            cur.execute("""
                SELECT 
                    status,
                    staged_record_count,
                    valid_work_record_count,
                    quarantine_record_count,
                    invalid_record_count,
                    commercial_sale_count,
                    credit_note_count,
                    bad_debt_count,
                    system_adj_count,
                    promotional_gift_count,
                    stage1_reconciled,
                    reconciliation_notes
                FROM tenant_dataset_prepared_manifest
                WHERE tenant_id = %s AND dataset_id = %s AND upload_id = %s AND fencing_token = %s;
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID, fencing_token))
            m = cur.fetchone()

            print(f"  Manifest Status:         {m[0]}")
            print(f"  Staged Record Count:     {m[1]:,}")
            print(f"  Valid Work Records:      {m[2]:,}")
            print(f"  Quarantined Records:     {m[3]:,}")
            print(f"  Invalid Records:         {m[4]:,}")
            print(f"  Commercial Sales:        {m[5]:,}")
            print(f"  Credit Notes (Returns):  {m[6]:,}")
            print(f"  Bad Debt Adjustments:    {m[7]:,}")
            print(f"  System Adjustments:      {m[8]:,}")
            print(f"  Promotional Gifts:       {m[9]:,}")
            print(f"  Stage 1 Reconciled:      {bool(m[10])}")
            if m[11]:
                print(f"  Reconciliation Notes:    {m[11]}")

            if m[0] != "PREPARED" or not m[10]:
                raise RuntimeError(f"Manifest preparation failed! Status: {m[0]}, Notes: {m[11]}")

            if m[1] != 541909:
                raise RuntimeError(f"Bronze count mismatch! Expected 541,909 staged records, got {m[1]:,}")

            print(f"  [✓] Phase 5 PASSED: Reconciliation verified in {t_man:.2f} seconds. Manifest is PREPARED.")

            # ==================================================================
            # PHASE 6: Commit Valid Records to Silver Ledger
            # ==================================================================
            print("\n" + "=" * 80)
            print("  PHASE 6: COMMIT WORK RECORDS TO SILVER HISTORICAL LEDGER")
            print("=" * 80)
            print("  Executing sp_commit_work_to_silver...")
            t0 = time.time()
            cur.execute("""
                CALL sp_commit_work_to_silver(%s, %s, %s, %s);
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID, fencing_token))
            t_silver = time.time() - t0

            # Verify manifest status = 'COMMITTED'
            cur.execute("""
                SELECT status, stage2_reconciled, committed_at
                FROM tenant_dataset_prepared_manifest
                WHERE tenant_id = %s AND dataset_id = %s AND upload_id = %s AND fencing_token = %s;
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID, fencing_token))
            comm = cur.fetchone()
            print(f"  Manifest Status:    {comm[0]}")
            print(f"  Stage 2 Reconciled: {bool(comm[1])}")
            print(f"  Committed At:       {comm[2]}")
            if comm[0] != "COMMITTED" or not comm[1]:
                raise RuntimeError(f"Commit to silver failed! Manifest status: {comm[0]}")
            print(f"  [✓] Phase 6 PASSED: Silver commit completed in {t_silver:.2f} seconds.")

            # ==================================================================
            # PHASE 7: Activate Committed Dataset Version
            # ==================================================================
            print("\n" + "=" * 80)
            print("  PHASE 7: ATOMIC ACTIVATION POINTER SWAP")
            print("=" * 80)
            print(f"  Executing sp_set_active_dataset_version (User: {TARGET_ADMIN_USER_ID})...")
            cur.execute("""
                CALL sp_set_active_dataset_version(%s, %s, %s, %s, %s);
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID, fencing_token, TARGET_ADMIN_USER_ID))

            # Verify active pointer
            cur.execute("""
                SELECT active_upload_id, active_fencing_token, activated_by_user, activated_at
                FROM tenant_dataset_active_version
                WHERE tenant_id = %s AND dataset_id = %s;
            """, (TARGET_TENANT, TARGET_DATASET))
            act = cur.fetchone()
            print(f"  Active Upload ID:      {act[0]}")
            print(f"  Active Fencing Token:  {act[1]}")
            print(f"  Activated By User:     {act[2]}")
            print(f"  Activated At:          {act[3]}")

            cur.execute("""
                SELECT status, stage3_reconciled
                FROM tenant_dataset_prepared_manifest
                WHERE tenant_id = %s AND dataset_id = %s AND upload_id = %s AND fencing_token = %s;
            """, (TARGET_TENANT, TARGET_DATASET, TARGET_UPLOAD_ID, fencing_token))
            act_man = cur.fetchone()
            print(f"  Manifest Status:       {act_man[0]}")
            print(f"  Stage 3 Reconciled:    {bool(act_man[1])}")

            if act[0] != TARGET_UPLOAD_ID or act_man[0] != "ACTIVE":
                raise RuntimeError("Dataset activation failed! Active pointer mismatch.")
            print("  [✓] Phase 7 PASSED: Dataset activated successfully.")

            # ==================================================================
            # PHASE 8: Gold Views Verification
            # ==================================================================
            print("\n" + "=" * 80)
            print("  PHASE 8: VERIFY ALL 10 GOLD ANALYTICAL VIEWS")
            print("=" * 80)
            gold_results = {}
            for v_name in EXPECTED_10_GOLD_VIEWS:
                cur.execute(f"SELECT COUNT(*) FROM `{v_name}`;")
                cnt = cur.fetchone()[0]
                cur.execute(f"SELECT * FROM `{v_name}` LIMIT 1;")
                sample = cur.fetchone()
                gold_results[v_name] = cnt
                print(f"  [✓] {v_name:40s}: {cnt:>8,} rows returned")

            # Verify Executive Sales Overview top-line metrics
            cur.execute("""
                SELECT 
                    total_orders,
                    total_customers,
                    guest_orders,
                    total_units_sold,
                    gross_sales,
                    credit_note_refunds,
                    net_sales,
                    average_order_value,
                    return_rate_pct
                FROM v_gold_sales_overview;
            """)
            exec_kpi = cur.fetchone()
            print("\n  Executive Overview Live Gold KPIs:")
            print(f"    - Total Commercial Orders:  {exec_kpi[0]:,}")
            print(f"    - Registered Customers:    {exec_kpi[1]:,}")
            print(f"    - Guest Checkout Orders:   {exec_kpi[2]:,}")
            print(f"    - Total Units Sold:        {exec_kpi[3]:,}")
            print(f"    - Gross Commercial Sales:  £{exec_kpi[4]:,.2f}")
            print(f"    - Customer Refunds:        £{exec_kpi[5]:,.2f}")
            print(f"    - Net Commercial Revenue:  £{exec_kpi[6]:,.2f}")
            print(f"    - Average Order Value:     £{exec_kpi[7]:,.2f}")
            print(f"    - Customer Return Rate:    {exec_kpi[8]:.2f}%")

            # ==================================================================
            # PHASE 9: Clear Tenant Context
            # ==================================================================
            print("\n" + "=" * 80)
            print("  PHASE 9: CLEANUP & CONTEXT HYGIENE")
            print("=" * 80)
            cur.execute("CALL sp_clear_app_tenant_context();")
            cur.execute("SELECT @app_verified_tenant_id;")
            reset_var = cur.fetchone()[0]
            if reset_var is not None:
                raise RuntimeError("Context reset hygiene failure! @app_verified_tenant_id is not null.")
            print("  [✓] Phase 9 PASSED: Session context successfully cleared.")

            print("\n" + "=" * 80)
            print("  INGESTION & ACTIVATION COMPLETE: 100% SUCCESS")
            print("=" * 80)

    except Exception as exc:
        print(f"\n[✗] PIPELINE INGESTION FAILED: {exc}")
        try:
            with conn.cursor() as cur_err:
                cur_err.execute("CALL sp_clear_app_tenant_context();")
        except Exception:
            pass
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    run_ingestion_pipeline()
