"""Interactive setup script for Root Admin (surajkrishnagowda1107@gmail.com).

Prompts for MySQL admin/root credentials and the Root Admin password at runtime
(never hardcodes or prints passwords, and never modifies .env).
"""

from __future__ import annotations

import getpass
from pathlib import Path
import sys
import uuid

import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.extend([str(PROJECT_ROOT), str(PROJECT_ROOT / "backend")])

from app.core.security import hash_password, validate_password_strength  # noqa: E402

ROOT_ADMIN_EMAIL = "surajkrishnagowda1107@gmail.com"
DEMOTE_EMAIL = "surajkrishnagowda2007@gmail.com"


def main() -> int:
    print("=== Retail Sales BI — Root Admin Password & Role Setup ===")
    mysql_host = input("MySQL host [localhost]: ").strip() or "localhost"
    mysql_port = int(input("MySQL port [3306]: ").strip() or "3306")
    mysql_user = input("MySQL admin user [root]: ").strip() or "root"
    mysql_pass = getpass.getpass(f"MySQL password for {mysql_user}: ")

    pw1 = getpass.getpass(f"New password for {ROOT_ADMIN_EMAIL} (min 12 chars, upper/lower/digit/symbol): ")
    pw2 = getpass.getpass("Confirm password: ")
    if pw1 != pw2:
        print("ERROR: Passwords do not match.")
        return 1

    valid, msg = validate_password_strength(pw1)
    if not valid:
        print(f"ERROR: {msg}")
        return 1

    pw_hash = hash_password(pw1)

    conn = pymysql.connect(
        host=mysql_host,
        port=mysql_port,
        user=mysql_user,
        password=mysql_pass,
        database="retail_sales_db",
        autocommit=False,
    )
    try:
        with conn.cursor() as cur:
            # 1. Demote surajkrishnagowda2007@gmail.com
            cur.execute(
                "UPDATE app_users SET user_role = 'ANALYST' WHERE LOWER(email) = LOWER(%s);",
                (DEMOTE_EMAIL,),
            )
            try:
                cur.execute(
                    """
                    UPDATE admin_access_grants
                    SET status = 'REVOKED',
                        revoked_at = NOW(),
                        revoked_by_email = %s
                    WHERE LOWER(email) = LOWER(%s) AND status = 'ACTIVE';
                    """,
                    (ROOT_ADMIN_EMAIL, DEMOTE_EMAIL),
                )
            except pymysql.err.ProgrammingError:
                # admin_access_grants may not be migrated yet
                pass

            # 2. Upsert Root Admin in app_users
            cur.execute(
                "SELECT user_id FROM app_users WHERE LOWER(email) = LOWER(%s) LIMIT 1;",
                (ROOT_ADMIN_EMAIL,),
            )
            row = cur.fetchone()
            if row:
                cur.execute(
                    """
                    UPDATE app_users
                    SET password_hash = %s,
                        user_role = 'ADMIN',
                        tenant_id = 'TENANT_DEFAULT',
                        is_active = TRUE
                    WHERE user_id = %s;
                    """,
                    (pw_hash, row[0]),
                )
                print(f"Updated existing Root Admin user ({ROOT_ADMIN_EMAIL}) with role ADMIN.")
            else:
                new_uid = f"USR_ROOT_{uuid.uuid4().hex[:12].upper()}"
                cur.execute(
                    """
                    INSERT INTO app_users (
                        user_id, tenant_id, email, password_hash, full_name, user_role, is_active
                    ) VALUES (
                        %s, 'TENANT_DEFAULT', %s, %s, 'Suraj Krishna Gowda', 'ADMIN', TRUE
                    );
                    """,
                    (new_uid, ROOT_ADMIN_EMAIL, pw_hash),
                )
                print(f"Created Root Admin user ({ROOT_ADMIN_EMAIL}) with role ADMIN.")

        conn.commit()
        print(f"Demoted {DEMOTE_EMAIL} to ANALYST and synchronized Root Admin access successfully.")
        return 0
    except Exception as exc:
        conn.rollback()
        print(f"ERROR: {exc}")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
