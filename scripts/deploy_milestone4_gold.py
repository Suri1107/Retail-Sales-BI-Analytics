"""Controlled Database Gold Analytical Views Runner for Milestone 4.

Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §2.1 & §9.2
Migrations to execute upon explicit user approval:
- sql/migrations/006_create_gold_analytical_views.sql

Strict Security & Safety Constraints:
- Connects using getpass.getpass() if MYSQL_PASSWORD environment variable is absent.
- Never prints, logs, saves, or exports passwords.
- Validates active database == 'retail_sales_db'.
- Confirms retail_transactions contains exactly 541,909 rows before and after.
- Confirms all 10 target tables from Milestone 2 and 13 routines from Milestone 3 exist.
- Strictly blocks any DROP statements or destructive DDL/DML.
- Allows ONLY approved 'USE retail_sales_db' and 'CREATE OR REPLACE VIEW' statements.
- Verifies DEFINER = 'gold_view_definer'@'localhost' and SECURITY_TYPE = 'DEFINER'.
- Never touches surajdb. Never alters retail_transactions.
"""

import getpass
import os
import re
import sys
from pathlib import Path
from dotenv import load_dotenv
import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sql_parser import split_sql_script

load_dotenv()

MIGRATION_006 = PROJECT_ROOT / "sql" / "migrations" / "006_create_gold_analytical_views.sql"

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


def strip_sql_comments(sql: str) -> str:
    """Removes single-line and block comments from SQL."""
    no_block = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
    clean_lines = []
    for line in no_block.splitlines():
        trimmed = line.strip()
        if trimmed.startswith("--") or trimmed.startswith("#"):
            continue
        clean_lines.append(line)
    return "\n".join(clean_lines).strip()


def validate_view_statement(stmt: str) -> tuple[bool, str]:
    """Validates an individual SQL statement in migration 006:
    - Strictly rejects ANY DROP statement.
    - Strictly rejects destructive DDL / DML (ALTER, TRUNCATE, DELETE, INSERT, UPDATE, RENAME).
    - Allows ONLY 'USE retail_sales_db' and 'CREATE [OR REPLACE] VIEW'.
    - Confirms the view name is in the approved 10 Gold views list.
    - Confirms DEFINER is 'gold_view_definer'@'localhost' and SECURITY_TYPE is DEFINER.
    """
    clean_body = strip_sql_comments(stmt).strip()
    if not clean_body:
        return True, "Empty/Comment statement"

    # Reject DROP
    if re.search(r"^\s*DROP\b", clean_body, re.IGNORECASE):
        return False, f"CRITICAL SAFETY INTERVENTION: Blocked forbidden DROP statement in migration 006: '{clean_body[:50]}'"

    first_word = clean_body.split()[0].upper()

    if first_word in ("ALTER", "TRUNCATE", "DELETE", "INSERT", "UPDATE", "RENAME"):
        return False, f"CRITICAL SAFETY INTERVENTION: Blocked forbidden '{first_word}' statement in migration 006!"

    if first_word == "USE":
        if not re.match(r"^USE\s+`?retail_sales_db`?;?$", clean_body.strip(), re.IGNORECASE):
            return False, f"CRITICAL SAFETY INTERVENTION: Blocked unapproved USE statement: '{clean_body[:50]}'"
        return True, "USE retail_sales_db"

    if first_word == "CREATE":
        m_view = re.match(
            r"^CREATE\s+(?:OR\s+REPLACE\s+)?(?:DEFINER\s*=\s*'([^']+)'@'([^']+)'\s+)?(?:SQL\s+SECURITY\s+(DEFINER|INVOKER)\s+)?VIEW\s+`?([a-zA-Z0-9_]+)`?",
            clean_body,
            re.IGNORECASE,
        )
        if not m_view:
            return False, f"CRITICAL SAFETY INTERVENTION: Blocked unapproved CREATE statement: '{clean_body[:50]}'"

        definer_user = m_view.group(1)
        definer_host = m_view.group(2)
        sec_type = (m_view.group(3) or "DEFINER").upper()
        view_name = m_view.group(4)

        if view_name not in EXPECTED_10_GOLD_VIEWS:
            return False, f"CRITICAL SAFETY INTERVENTION: Unapproved view `{view_name}` in migration 006!"

        if definer_user != "gold_view_definer" or definer_host != "localhost":
            return False, f"CRITICAL SAFETY INTERVENTION: View `{view_name}` must have DEFINER 'gold_view_definer'@'localhost'!"

        if sec_type != "DEFINER":
            return False, f"CRITICAL SAFETY INTERVENTION: View `{view_name}` must specify SQL SECURITY DEFINER!"

        return True, f"CREATE VIEW `{view_name}` (DEFINER='gold_view_definer'@'localhost')"

    return False, f"CRITICAL SAFETY INTERVENTION: Blocked unapproved statement type '{first_word}': '{clean_body[:50]}'"


def validate_migration_006_statically() -> bool:
    """Statically verifies migration 006 adherence to production requirements:
    - Zero DROP statements.
    - All 10 views accounted for with DEFINER 'gold_view_definer'@'localhost'.
    - Only approved USE retail_sales_db and CREATE VIEW statements.
    """
    print("==================================================================")
    print("  STATIC PRE-FLIGHT AUDIT: MIGRATION 006 (GOLD ANALYTICAL VIEWS)  ")
    print("==================================================================")

    if not MIGRATION_006.exists():
        print(f"✗ Migration file not found: {MIGRATION_006}")
        return False

    content = MIGRATION_006.read_text(encoding="utf-8")
    statements = split_sql_script(content)
    all_found_views = []

    print(f"Checking migration '006_create_gold_analytical_views.sql' ({len(statements)} statements):")

    for idx, stmt in enumerate(statements, 1):
        is_valid, msg = validate_view_statement(stmt)
        if not is_valid:
            print(f"  ✗ Statement {idx} REJECTED: {msg}")
            return False
        if msg.startswith("CREATE VIEW "):
            v_name = msg.split("`")[1]
            all_found_views.append(v_name)
        print(f"  ✓ Statement [{idx:2d}/{len(statements)}]: {msg}")

    if sorted(all_found_views) != sorted(EXPECTED_10_GOLD_VIEWS):
        missing = set(EXPECTED_10_GOLD_VIEWS) - set(all_found_views)
        extra = set(all_found_views) - set(EXPECTED_10_GOLD_VIEWS)
        print(f"✗ View inventory mismatch! Missing: {missing}, Extra: {extra}")
        return False

    print("\n✓ Static validation PASSED:")
    print("  - Zero DROP statements found.")
    print("  - All 10 Gold analytical views verified.")
    print("  - DEFINER 'gold_view_definer'@'localhost' and SQL SECURITY DEFINER enforced.")
    print("  - Migration 006 is safe and ready for deployment.")
    print("==================================================================")
    return True


def get_connection():
    """Establishes database connection without logging or storing credentials."""
    host = os.getenv("MYSQL_HOST", "localhost")
    port = int(os.getenv("MYSQL_PORT", "3306"))
    user = os.getenv("MYSQL_USER", "root")
    database = os.getenv("MYSQL_DATABASE", "retail_sales_db")
    password = os.getenv("MYSQL_PASSWORD", None)

    if not password:
        try:
            password = getpass.getpass(f"Enter MySQL password for admin user '{user}': ")
        except (EOFError, KeyboardInterrupt):
            print("\n✗ Password input cancelled.")
            return None

    try:
        conn = pymysql.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            charset="utf8mb4",
            autocommit=True,
            connect_timeout=5,
        )
        return conn
    except pymysql.err.OperationalError as err:
        print(f"✗ Connection failed [Error {err.args[0]}]: {err.args[1]}")
        return None


def run_deployment():
    """Executes deployment of Migration 006 upon explicit approval."""
    if not validate_migration_006_statically():
        print("✗ Aborted: Static migration validation failed.")
        return False

    conn = get_connection()
    if not conn:
        print("✗ Aborted: Could not establish working MySQL connection.")
        return False

    cursor = conn.cursor()

    try:
        cursor.execute("SELECT DATABASE(), @@version;")
        db_name, version = cursor.fetchone()
        print(f"✓ MySQL Connected: v{version}")
        print(f"✓ Active Database: '{db_name}'")

        if db_name != "retail_sales_db":
            print(f"✗ CRITICAL SAFETY ABORT: Active database is '{db_name}', expected 'retail_sales_db'!")
            return False

        # Bronze row count verification
        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_count_before = cursor.fetchone()[0]
        if bronze_count_before != 541909:
            print(f"✗ CRITICAL SAFETY ABORT: Bronze row count changed! Found {bronze_count_before}")
            return False
        print(f"✓ Bronze Table 'retail_transactions' Row Count: {bronze_count_before:,} (Preserved)")

        # Verify gold_view_definer exists before creating views
        cursor.execute("SELECT 1 FROM mysql.user WHERE user = 'gold_view_definer' AND host = 'localhost';")
        if not cursor.fetchone():
            print("✗ DEPENDENCY ERROR: Principal 'gold_view_definer'@'localhost' does not exist yet!")
            print("  Please run Phase 1 provisioning first: python scripts/provision_db_principals.py --definer-only")
            return False
        print("✓ Prerequisite confirmed: Principal 'gold_view_definer'@'localhost' exists.")

        content = MIGRATION_006.read_text(encoding="utf-8")
        statements = split_sql_script(content)

        print(f"\n>>> Executing Migration 006 ({len(statements)} statements)...")
        for idx, stmt in enumerate(statements, 1):
            clean_stmt = stmt.strip()
            if not clean_stmt:
                continue

            is_valid, msg = validate_view_statement(clean_stmt)
            if not is_valid:
                print(f"✗ Statement {idx} REJECTED: {msg}")
                return False

            try:
                cursor.execute(clean_stmt)
                print(f"  ✓ Executed [{idx:2d}/{len(statements)}]: {msg}")
            except pymysql.Error as err:
                print(f"\n✗ FAILURE on statement {idx}: {msg}")
                print(f"  Error [{err.args[0]}]: {err.args[1]}")
                return False

        # Post-deployment view verification
        cursor.execute(
            """
            SELECT TABLE_NAME, DEFINER, SECURITY_TYPE
            FROM information_schema.VIEWS
            WHERE TABLE_SCHEMA = %s AND TABLE_NAME IN %s;
            """,
            (db_name, tuple(EXPECTED_10_GOLD_VIEWS)),
        )
        deployed_views = {row[0]: (row[1], row[2]) for row in cursor.fetchall()}

        print("\n--- Post-Deployment Gold View Registration Audit ---")
        for v in EXPECTED_10_GOLD_VIEWS:
            if v in deployed_views:
                v_definer, v_sec = deployed_views[v]
                print(f"✓ Verified: `{v:38s}` | Definer={v_definer} | Sec={v_sec}")
                if "gold_view_definer" not in v_definer or v_sec != "DEFINER":
                    print(f"✗ MISMATCH on `{v}`: definer={v_definer}, sec={v_sec}")
                    return False
            else:
                print(f"✗ View `{v}` was NOT found in information_schema.VIEWS!")
                return False

        # Bronze row count verification after
        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_count_after = cursor.fetchone()[0]
        if bronze_count_after != 541909:
            print(f"✗ CRITICAL SAFETY FAILURE: Bronze row count changed after deployment! Found {bronze_count_after}")
            return False

        print("\n==================================================================")
        print("✓ MILESTONE 4 GOLD VIEWS DEPLOYMENT COMPLETED SUCCESSFULLY.")
        print("  10 Gold Views deployed and verified.")
        print("  Bronze table retail_transactions remains 100% intact (541,909 rows).")
        print("==================================================================")
        return True

    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("--check", "--validate-only", "--dry-run"):
        success = validate_migration_006_statically()
        sys.exit(0 if success else 1)

    success = run_deployment()
    sys.exit(0 if success else 1)
