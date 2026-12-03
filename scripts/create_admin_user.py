"""Initial Administrator Account Provisioning Script.

Authoritative Specification & Task Requirements:
- Target database: retail_sales_db (strictly verified)
- Security: NEVER touches surajdb. NEVER touches retail_transactions (Bronze) or Gold views.
- Password input: Secure, hidden terminal input via getpass.getpass()
- Hashing: Production Argon2id implementation (backend.app.core.security.hash_password)
- Password validation: backend.app.core.security.validate_password_strength
- Query execution: Strictly parameterized queries
- Verification: Read-only SELECT validation post-creation
- Zero credential leakage: Plaintext passwords and hashes are never printed or logged.
"""

import getpass
import os
import sys
import uuid
from pathlib import Path
import pymysql

# Add project root to sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from backend.app.core.config import settings
from backend.app.core.security import hash_password, validate_password_strength

TARGET_EMAIL = os.getenv("ADMIN_EMAIL", "admin@retailbi.internal")
TARGET_TENANT = os.getenv("ADMIN_TENANT", "TENANT_DEFAULT")
TARGET_ROLE = "ADMIN"
TARGET_FULL_NAME = os.getenv("ADMIN_FULL_NAME", "Platform Administrator")


def verify_database_boundaries(database_name: str) -> None:
    """Enforces strict database boundary protection."""
    if not database_name or database_name.lower() != "retail_sales_db":
        raise ValueError(f"CRITICAL: Target database must strictly be 'retail_sales_db', got '{database_name}'")
    if "surajdb" in database_name.lower():
        raise ValueError("CRITICAL SECURITY VIOLATION: Database 'surajdb' access is strictly forbidden.")


def create_initial_admin():
    print("=" * 70)
    print("  INITIAL ADMINISTRATOR PROVISIONING: retail_sales_db")
    print("=" * 70)

    # 1. Enforce strict database boundary checks
    verify_database_boundaries(settings.MYSQL_DATABASE)
    print(f"[✓] Target database verified: {settings.MYSQL_DATABASE}")

    # 2. Connect to retail_sales_db using existing fastapi_app credentials
    try:
        conn = pymysql.connect(
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            user=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            database=settings.MYSQL_DATABASE,
            connect_timeout=3,
            autocommit=False,
        )
    except Exception as exc:
        print(f"[✗] Failed to connect to MySQL database '{settings.MYSQL_DATABASE}': {exc}")
        sys.exit(1)

    try:
        with conn.cursor() as cur:
            # 3. Schema Pre-check
            print("\n--- Step 1: Pre-flight Schema Inspection ---")
            cur.execute("DESCRIBE app_users;")
            columns = [col[0] for col in cur.fetchall()]
            required_cols = {"user_id", "tenant_id", "email", "password_hash", "full_name", "user_role", "is_active"}
            missing = required_cols - set(columns)
            if missing:
                raise RuntimeError(f"Missing required columns in app_users: {missing}")
            print(f"[✓] app_users schema verified. Columns: {', '.join(columns)}")

            # 4. Verify Tenant Boundary
            print("\n--- Step 2: Tenant Existence & Status Check ---")
            cur.execute(
                "SELECT tenant_id, tenant_name, is_active FROM app_tenants WHERE tenant_id = %s;",
                (TARGET_TENANT,)
            )
            tenant = cur.fetchone()
            if not tenant:
                raise RuntimeError(f"Tenant '{TARGET_TENANT}' does not exist in app_tenants.")
            if not tenant[2]:
                raise RuntimeError(f"Tenant '{TARGET_TENANT}' is deactivated.")
            print(f"[✓] Tenant '{tenant[0]}' ('{tenant[1]}') verified active (is_active={tenant[2]}).")

            # 5. Check for duplicate email
            print("\n--- Step 3: Duplicate Email Check ---")
            cur.execute(
                "SELECT user_id, tenant_id, email, user_role FROM app_users WHERE email = %s;",
                (TARGET_EMAIL,)
            )
            existing_user = cur.fetchone()
            if existing_user:
                print(f"[!] User with email '{TARGET_EMAIL}' already exists:")
                print(f"    user_id: {existing_user[0]}")
                print(f"    tenant_id: {existing_user[1]}")
                print(f"    role: {existing_user[3]}")
                print("[!] Account creation aborted: User already present.")
                return

            print(f"[✓] No existing user found with email '{TARGET_EMAIL}'.")

            # 6. Secure Password Prompt via getpass
            print("\n--- Step 4: Secure Hidden Password Input (getpass) ---")
            print("Password Policy Requirements:")
            print("  - Minimum 12 characters in length")
            print("  - At least 1 uppercase letter (A-Z)")
            print("  - At least 1 lowercase letter (a-z)")
            print("  - At least 1 digit (0-9)")
            print("  - At least 1 special symbol (!@#$%^&*()_+-=[]{}|;:,.<>?)")

            while True:
                password = getpass.getpass(f"Enter password for administrator '{TARGET_EMAIL}': ")
                if not password:
                    print("[✗] Password cannot be empty. Please try again.\n")
                    continue

                is_valid, err_msg = validate_password_strength(password)
                if not is_valid:
                    print(f"[✗] Password does not meet security requirements: {err_msg}\n")
                    continue

                password_confirm = getpass.getpass("Confirm password: ")
                if password != password_confirm:
                    print("[✗] Passwords do not match. Please try again.\n")
                    continue

                break

            print("[✓] Password verified against security policy.")

            # 7. Argon2id Hash Generation
            print("\n--- Step 5: Argon2id Hash Computation ---")
            pw_hash = hash_password(password)

            # Scrub plaintext memory
            del password
            del password_confirm

            print("[✓] Password successfully hashed using RFC 9106 Argon2id.")

            # 8. Parameterized INSERT
            print("\n--- Step 6: Parameterized Insertion into app_users ---")
            user_id = f"usr_admin_{uuid.uuid4().hex[:12]}"
            insert_query = """
                INSERT INTO app_users (
                    user_id,
                    tenant_id,
                    email,
                    password_hash,
                    full_name,
                    user_role,
                    is_active,
                    created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, 1, UTC_TIMESTAMP(6));
            """
            cur.execute(
                insert_query,
                (user_id, TARGET_TENANT, TARGET_EMAIL, pw_hash, TARGET_FULL_NAME, TARGET_ROLE)
            )
            conn.commit()
            print(f"[✓] Administrator account inserted successfully (user_id: {user_id}).")

            # Scrub hash from local memory
            del pw_hash

            # 9. Read-only Verification Query
            print("\n--- Step 7: Post-Creation Verification (SELECT) ---")
            verify_query = """
                SELECT user_id, tenant_id, email, full_name, user_role, is_active, created_at
                FROM app_users
                WHERE email = %s;
            """
            cur.execute(verify_query, (TARGET_EMAIL,))
            verified_record = cur.fetchone()

            if not verified_record:
                raise RuntimeError("Verification failed: User record not found after commit.")

            print("=" * 70)
            print("  ADMINISTRATOR ACCOUNT VERIFICATION SUCCESSFUL")
            print("=" * 70)
            print(f"  User ID:      {verified_record[0]}")
            print(f"  Tenant ID:    {verified_record[1]}")
            print(f"  Email:        {verified_record[2]}")
            print(f"  Full Name:    {verified_record[3]}")
            print(f"  Role:         {verified_record[4]}")
            print(f"  Is Active:    {bool(verified_record[5])}")
            print(f"  Created At:   {verified_record[6]}")
            print("=" * 70)
            print("Status: PASS")

    except Exception as exc:
        conn.rollback()
        print(f"[✗] Error during initial admin creation: {exc}")
        sys.exit(1)
    finally:
        conn.close()


if __name__ == "__main__":
    create_initial_admin()
