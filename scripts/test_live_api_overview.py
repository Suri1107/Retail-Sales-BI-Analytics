"""Test authenticated analytics API response."""

import os
import sys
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

with httpx.Client(timeout=120.0) as client:
    r = client.get("http://127.0.0.1:8000/api/v1/analytics/overview", headers=headers)
    print(f"Status Code: {r.status_code}")
    print("Response JSON:")
    print(r.json())
