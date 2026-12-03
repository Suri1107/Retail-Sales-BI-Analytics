"""Test both servers and fetch authenticated executive overview."""

import os
import sys
from pathlib import Path
import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.security import create_access_token

print("=" * 80)
print("  VERIFYING APPLICATION SERVERS & ANALYTICS API")
print("=" * 80)

with httpx.Client(timeout=120.0) as client:
    # 1. Test Vite Frontend
    try:
        r_vite = client.get("http://localhost:5173/")
        print(f"[✓] Vite Frontend: HTTP {r_vite.status_code} (Running on http://localhost:5173/)")
    except Exception as e:
        print(f"[✗] Vite Frontend failed: {e}")

    # 2. Test FastAPI Backend Root & Health
    try:
        r_api = client.get("http://127.0.0.1:8000/")
        print(f"[✓] FastAPI Backend: HTTP {r_api.status_code} (Running on http://127.0.0.1:8000/)")
    except Exception as e:
        print(f"[✗] FastAPI Backend failed: {e}")

    # 3. Test Authenticated Analytics Overview Endpoint
    try:
        token = create_access_token(
            subject=os.getenv("ADMIN_USER_ID", "usr_test_admin"),
            tenant_id="TENANT_DEFAULT",
            role="ADMIN",
            email=os.getenv("ADMIN_EMAIL", "admin@retailbi.internal"),
        )
        headers = {"Authorization": f"Bearer {token}"}
        print("\nRequesting GET /api/v1/analytics/overview with Admin Bearer token...")
        r_overview = client.get("http://127.0.0.1:8000/api/v1/analytics/overview", headers=headers)
        print(f"[✓] Analytics Overview Status: HTTP {r_overview.status_code}")
        data = r_overview.json()
        print("\n--- LIVE EXECUTIVE SALES OVERVIEW METRICS ---")
        for k, v in data.items():
            if isinstance(v, float) and "sales" in k or "refunds" in k or "value" in k:
                print(f"  {k:25s}: £{v:,.2f}")
            elif isinstance(v, (int, float)) and "orders" in k or "customers" in k or "units" in k:
                print(f"  {k:25s}: {v:,}")
            elif "pct" in k:
                print(f"  {k:25s}: {v:.2f}%")
            else:
                print(f"  {k:25s}: {v}")
    except Exception as e:
        print(f"[✗] Analytics Overview request failed: {e}")
