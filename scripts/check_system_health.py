"""Check MySQL connectivity and active dataset status."""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import pymysql
from backend.app.core.config import settings

print("=" * 80)
print("  CHECKING MYSQL AVAILABILITY & ACTIVE DATASET")
print("=" * 80)

if not settings.MYSQL_DATABASE or settings.MYSQL_DATABASE.lower() != "retail_sales_db":
    raise ValueError(f"Target database must strictly be 'retail_sales_db', got '{settings.MYSQL_DATABASE}'")
if "surajdb" in settings.MYSQL_DATABASE.lower():
    raise ValueError("CRITICAL SECURITY VIOLATION: Database 'surajdb' access is strictly forbidden.")

try:
    conn = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=settings.MYSQL_DATABASE,
        connect_timeout=3,
        read_timeout=10,
    )
    print(f"[✓] MySQL is RUNNING and accepting connections on {settings.MYSQL_HOST}:{settings.MYSQL_PORT}.")
except Exception as e:
    print(f"[✗] MySQL connection failed: {e}")
    sys.exit(1)

try:
    with conn.cursor() as cur:
        cur.execute("SELECT USER(), DATABASE();")
        u, db = cur.fetchone()
        print(f"[✓] Connected as '{u}' to database '{db}'.")

        cur.execute("""
            SELECT tenant_id, dataset_id, active_upload_id, active_fencing_token, activated_by_user, activated_at
            FROM tenant_dataset_active_version
            WHERE tenant_id = 'TENANT_DEFAULT';
        """)
        active = cur.fetchone()
        if active:
            print("\n[✓] ACTIVE DATASET POINTER:")
            print(f"    Tenant ID:      {active[0]}")
            print(f"    Dataset ID:     {active[1]}")
            print(f"    Upload ID:      {active[2]}")
            print(f"    Fencing Token:  {active[3]}")
            print(f"    Activated By:   {active[4]}")
            print(f"    Activated At:   {active[5]}")
        else:
            print("[!] No active dataset found in tenant_dataset_active_version!")

        cur.execute("""
            SELECT upload_id, fencing_token, status, staged_record_count, 
                   valid_work_record_count, commercial_sale_count, credit_note_count, activated_at
            FROM tenant_dataset_prepared_manifest
            WHERE tenant_id = 'TENANT_DEFAULT' AND upload_id = 'UPL_LEGACY_BRONZE_001';
        """)
        man = cur.fetchone()
        if man:
            print("\n[✓] AUDITED MANIFEST STATUS:")
            print(f"    Upload ID:         {man[0]}")
            print(f"    Fencing Token:     {man[1]}")
            print(f"    Status:            {man[2]}")
            print(f"    Staged Records:    {man[3]:,}")
            print(f"    Valid Records:     {man[4]:,}")
            print(f"    Commercial Sales:  {man[5]:,}")
            print(f"    Credit Notes:      {man[6]:,}")
            print(f"    Activated At:      {man[7]}")
        else:
            print("[!] Manifest UPL_LEGACY_BRONZE_001 not found!")
finally:
    conn.close()
