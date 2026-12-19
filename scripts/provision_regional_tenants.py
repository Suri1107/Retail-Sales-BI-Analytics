"""Idempotently provision the 5 active regional tenants in retail_sales_db.app_tenants.

Preserves TENANT_DEFAULT, all existing app_users accounts, and Bronze/Silver/Gold data.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pymysql

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.core.config import settings

REGIONAL_TENANTS = [
    ("TENANT_APAC", "Asia-Pacific Retail Division", "REG-APAC-2026-001", "INR", "Asia/Kolkata", "Asia-Pacific"),
    ("TENANT_EUR", "European Retail Division", "REG-EUR-2026-001", "EUR", "Europe/London", "Europe"),
    ("TENANT_US", "North American Operations", "REG-US-2026-001", "USD", "America/New_York", "North America"),
    ("TENANT_SA", "South American Operations", "REG-SA-2026-001", "BRL", "America/Sao_Paulo", "South America"),
    ("TENANT_MEA", "Middle East & Africa Division", "REG-MEA-2026-001", "AED", "Asia/Dubai", "Middle East & Africa"),
]


def main() -> None:
    conn = pymysql.connect(
        host=settings.MYSQL_HOST,
        port=settings.MYSQL_PORT,
        user=settings.MYSQL_USER,
        password=settings.MYSQL_PASSWORD,
        database=settings.MYSQL_DATABASE,
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS cnt FROM app_users;")
            pre_users = cur.fetchone()["cnt"]

            for tenant_id, tenant_name, reg_code, currency, tz, region in REGIONAL_TENANTS:
                cur.execute(
                    """
                    INSERT INTO app_tenants (tenant_id, tenant_name, company_registration, is_active)
                    VALUES (%s, %s, %s, TRUE)
                    ON DUPLICATE KEY UPDATE
                        tenant_name = VALUES(tenant_name),
                        company_registration = VALUES(company_registration),
                        is_active = TRUE;
                    """,
                    (tenant_id, tenant_name, reg_code),
                )
                cur.execute(
                    """
                    INSERT IGNORE INTO app_tenant_settings
                        (tenant_id, default_currency, timezone, retention_days, max_upload_mb, settings_json)
                    VALUES (%s, %s, %s, 365, 100, %s);
                    """,
                    (tenant_id, currency, tz, json.dumps({"region": region})),
                )

        conn.commit()

        with conn.cursor() as cur:
            cur.execute(
                "SELECT tenant_id, tenant_name, company_registration, is_active FROM app_tenants ORDER BY tenant_id;"
            )
            tenants = cur.fetchall()
            cur.execute("SELECT COUNT(*) AS cnt FROM app_users;")
            post_users = cur.fetchone()["cnt"]

        print(f"Preserved existing users: pre={pre_users}, post={post_users}")
        print(f"Total tenants in app_tenants: {len(tenants)}")
        for t in tenants:
            print(f"  - {t['tenant_id']:16s} | active={t['is_active']} | {t['tenant_name']}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
