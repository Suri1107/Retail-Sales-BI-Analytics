"""Benchmark all 7 dashboard tab analytics endpoints through FastAPI."""

import os
import sys
import time
from pathlib import Path
import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.security import create_access_token

token = create_access_token(
    subject=os.getenv("ADMIN_USER_ID", "usr_test_admin"),
    tenant_id="TENANT_DEFAULT",
    role="ADMIN",
    email=os.getenv("ADMIN_EMAIL", "admin@retailbi.internal"),
)
headers = {"Authorization": f"Bearer {token}"}

ENDPOINTS = [
    ("Tab 1: Overview", "http://127.0.0.1:8000/api/v1/analytics/overview"),
    ("Tab 2: Trends (Daily)", "http://127.0.0.1:8000/api/v1/analytics/daily?limit=45"),
    ("Tab 2: Trends (Monthly)", "http://127.0.0.1:8000/api/v1/analytics/monthly?limit=36"),
    ("Tab 3: Products", "http://127.0.0.1:8000/api/v1/analytics/products?limit=50&sort_by=net_revenue"),
    ("Tab 4: Customers", "http://127.0.0.1:8000/api/v1/analytics/customers?limit=50&repeat_only=false"),
    ("Tab 5: Geography", "http://127.0.0.1:8000/api/v1/analytics/countries?limit=10"),
    ("Tab 6: Cancellations", "http://127.0.0.1:8000/api/v1/analytics/cancellations?limit=50"),
    ("Tab 7: Data Quality", "http://127.0.0.1:8000/api/v1/analytics/data-quality"),
]

print("=" * 80)
print("  BENCHMARKING ALL 7 DASHBOARD TAB ENDPOINTS")
print("=" * 80)

with httpx.Client(timeout=180.0) as client:
    for label, url in ENDPOINTS:
        t0 = time.time()
        try:
            r = client.get(url, headers=headers)
            elapsed = time.time() - t0
            status_flag = "✓ PASS (<15s)" if elapsed < 15.0 else f"✗ SLOW ({elapsed:.1f}s > 15s timeout)"
            print(f"  {label:24s}: HTTP {r.status_code} | {elapsed:6.2f}s | {status_flag}")
        except Exception as e:
            elapsed = time.time() - t0
            print(f"  {label:24s}: FAILED ({elapsed:6.2f}s) | Error: {e}")
