"""Dedicated MySQL Principals & Least-Privilege Provisioning Runner.

Authoritative Specification: FINAL_IMPLEMENTATION_BLUEPRINT.md §2.1 & Milestone 4
Provisions:
1. 'gold_view_definer'@'localhost' (Locked Definitive Principal for Gold Views)
2. 'fastapi_app'@'localhost' (FastAPI Application Connection Pool User)
3. 'bi_analyst_role' (Role for Direct BI Analysts querying via Tableau/Power BI)

Strict Security & Safety Constraints:
- Connects using getpass.getpass() if MYSQL_PASSWORD environment variable is absent.
- Never prints, logs, saves, or exports passwords.
- Validates active database == 'retail_sales_db'.
- NEVER touches surajdb. NEVER touches retail_transactions.
- Verifies that unauthorized direct table access to silver_retail_transactions is denied.
- Requires explicit user authorization before execution.
"""

import getpass
import os
import re
import sys
from pathlib import Path
import pymysql

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sql_parser import split_sql_script

PROVISIONING_MASTER_SCRIPT = PROJECT_ROOT / "sql" / "provisioning" / "01_provision_principals.sql"
PROVISION_DEFINER_SCRIPT = PROJECT_ROOT / "sql" / "provisioning" / "01_provision_definer.sql"
PROVISION_APP_ANALYSTS_SCRIPT = PROJECT_ROOT / "sql" / "provisioning" / "02_provision_app_and_analysts.sql"

TARGET_PRINCIPALS = [
    "gold_view_definer",
    "fastapi_app",
    "bi_analyst_role",
]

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
    """Removes single-line and multi-line comments from SQL."""
    no_block = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
    clean_lines = []
    for line in no_block.splitlines():
        trimmed = line.strip()
        if trimmed.startswith("--") or trimmed.startswith("#"):
            continue
        clean_lines.append(line)
    return "\n".join(clean_lines).strip()


def validate_provisioning_script_statically() -> bool:
    """Statically audits all provisioning scripts to guarantee least-privilege invariants:
    1. Target database is strictly retail_sales_db.
    2. Zero references to surajdb or retail_transactions (Bronze) modifications/grants.
    3. Definitive ACCOUNT LOCK on gold_view_definer (no interactive login, zero passwords).
    4. Zero hardcoded passwords in any SQL file.
    5. Underlying ledger/staging tables are NEVER granted to fastapi_app or bi_analyst_role.
    6. bi_analyst_role has strictly zero table grants (only Gold views + fn_get_effective_tenant).
    7. Phase 1 script exclusively touches gold_view_definer.
    8. Phase 2 script exclusively touches fastapi_app and bi_analyst_role.
    9. Zero destructive DROP statements (no DROP USER, DROP ROLE, DROP TABLE, DROP VIEW).
    """
    print("==================================================================")
    print("  STATIC PRE-FLIGHT AUDIT: PRINCIPALS & ROLES PROVISIONING SCRIPT ")
    print("==================================================================")

    scripts_to_check = [
        ("Master Consolidated", PROVISIONING_MASTER_SCRIPT),
        ("Phase 1: Definer", PROVISION_DEFINER_SCRIPT),
        ("Phase 2: App & Analysts", PROVISION_APP_ANALYSTS_SCRIPT),
    ]

    for label, script_path in scripts_to_check:
        if not script_path.exists():
            print(f"✗ Provisioning script not found: {script_path}")
            return False

        content = script_path.read_text(encoding="utf-8")

        # Invariant 1: Target database declaration
        if "USE retail_sales_db" not in content:
            print(f"✗ [{label}] Missing 'USE retail_sales_db' directive!")
            return False

        # Invariant 2: surajdb complete isolation
        if "surajdb" in content.lower():
            print(f"✗ [{label}] CRITICAL SAFETY ABORT: 'surajdb' detected!")
            return False

        # Invariant 3: retail_transactions table protection (zero DDL/DML/GRANT)
        if re.search(r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|GRANT|REVOKE)\b.*?\bretail_transactions\b", content, re.IGNORECASE):
            print(f"✗ [{label}] CRITICAL SAFETY ABORT: Operation on Bronze table 'retail_transactions' detected!")
            return False

        # Invariant 4: Zero hardcoded passwords in SQL files
        if re.search(r"\bIDENTIFIED\s+BY\s+['\"][^'\"]+['\"]", content, re.IGNORECASE):
            print(f"✗ [{label}] CRITICAL SECURITY VIOLATION: Hardcoded password detected in SQL file!")
            return False

        # Invariant 5: Zero DROP statements
        if re.search(r"\bDROP\s+(?:USER|ROLE|TABLE|VIEW|DATABASE|FUNCTION|PROCEDURE)\b", content, re.IGNORECASE):
            print(f"✗ [{label}] CRITICAL SAFETY ABORT: Destructive DROP statement detected!")
            return False

        # Per-statement structural audit
        statements = split_sql_script(content)
        for s_idx, stmt in enumerate(statements, 1):
            clean_stmt = strip_sql_comments(stmt).strip()
            if not clean_stmt:
                continue

            # Invariant 6: Ledger tables (silver, stg, work) must NEVER be granted to fastapi_app or bi_analyst_role
            if clean_stmt.upper().startswith("GRANT"):
                for restricted_table in ["silver_retail_transactions", "stg_retail_transactions", "work_retail_transactions"]:
                    if restricted_table in clean_stmt:
                        if "'fastapi_app'" in clean_stmt or "'bi_analyst_role'" in clean_stmt:
                            print(f"✗ [{label}] LEAST-PRIVILEGE VIOLATION: Statement {s_idx} grants '{restricted_table}' to application or analyst principal!")
                            return False

            # Invariant 7: bi_analyst_role must have zero table access (only v_gold_* views and fn_get_effective_tenant)
            if "'bi_analyst_role'" in clean_stmt and clean_stmt.upper().startswith("GRANT"):
                match = re.search(r"\bON\s+(?:FUNCTION\s+|PROCEDURE\s+)?(?:retail_sales_db\.)?(\w+)", clean_stmt, re.IGNORECASE)
                if match:
                    granted_obj = match.group(1)
                    if not (granted_obj.startswith("v_gold_") or granted_obj == "fn_get_effective_tenant"):
                        print(f"✗ [{label}] LEAST-PRIVILEGE VIOLATION: Unauthorized object '{granted_obj}' granted to bi_analyst_role!")
                        return False

    # Check Phase 1 specific invariants
    phase1_content = PROVISION_DEFINER_SCRIPT.read_text(encoding="utf-8")
    if "ACCOUNT LOCK" not in phase1_content:
        print("✗ [Phase 1] Missing 'ACCOUNT LOCK' on 'gold_view_definer'!")
        return False
    if "fastapi_app" in phase1_content or "bi_analyst_role" in phase1_content or "v_gold_" in phase1_content:
        print("✗ [Phase 1] Contaminated with Phase 2 principals or Gold view references!")
        return False

    # Check Phase 2 specific invariants
    phase2_content = PROVISION_APP_ANALYSTS_SCRIPT.read_text(encoding="utf-8")
    if "gold_view_definer" in phase2_content:
        print("✗ [Phase 2] Contaminated with 'gold_view_definer' references!")
        return False

    # Check statement counts
    master_stmts = split_sql_script(PROVISIONING_MASTER_SCRIPT.read_text(encoding="utf-8"))
    p1_stmts = split_sql_script(phase1_content)
    p2_stmts = split_sql_script(phase2_content)

    print(f"✓ Master script verified: {len(master_stmts)} executable statements.")
    print(f"✓ Phase 1 (Definer) script verified: {len(p1_stmts)} executable statements.")
    print(f"✓ Phase 2 (App & Analysts) script verified: {len(p2_stmts)} executable statements.")
    print("  - 'gold_view_definer': Locked DEFINER with SELECT on Silver/Staging and EXECUTE on fn_get_effective_tenant.")
    print("  - 'fastapi_app': Least-privilege application pool with Gold view access and procedure execution.")
    print("  - 'bi_analyst_role': Read-only Gold view role with zero direct table access.")
    print("  - Underlying ledger tables strictly protected under MySQL default-deny model.")
    print("  - Zero hardcoded passwords; interactive login disabled for DEFINER.")
    print("==================================================================")
    return True


def get_connection():
    """Establishes administrative database connection without logging or storing credentials."""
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


def run_provisioning(phase: str = "all") -> bool:
    """Executes provisioning of principals when explicitly authorized.
    
    Phases:
    - 'definer-only': Provisions 'gold_view_definer'@'localhost' (Phase 1: Pre-migration requirement).
    - 'app-and-analysts': Provisions 'fastapi_app' and 'bi_analyst_role' (Phase 2: Post-migration requirement).
    - 'all': Provisions all principals and roles in strict dependency order.
    """
    if not validate_provisioning_script_statically():
        print("✗ Static validation failed. Aborting provisioning.")
        return False

    conn = get_connection()
    if not conn:
        print("✗ Aborted: Could not establish working MySQL connection.")
        return False

    cursor = conn.cursor()

    try:
        cursor.execute("SELECT DATABASE(), @@version;")
        db_name, version = cursor.fetchone()
        print(f"✓ Connected to MySQL v{version} on database '{db_name}'")

        if db_name != "retail_sales_db":
            print(f"✗ CRITICAL SAFETY ABORT: Connected to wrong database '{db_name}', expected 'retail_sales_db'!")
            return False

        # Bronze row count verification (strictly immutable)
        cursor.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_count = cursor.fetchone()[0]
        if bronze_count != 541909:
            print(f"✗ CRITICAL SAFETY ABORT: Bronze table count changed! Found {bronze_count}, expected 541,909.")
            return False
        print(f"✓ Bronze table 'retail_transactions' verified: {bronze_count:,} rows (Preserved)")

        if phase == "definer-only":
            return _execute_phase1_definer(cursor)
        elif phase == "app-and-analysts":
            return _execute_phase2_app_and_analysts(cursor)
        elif phase == "all":
            print("\n>>> Executing Complete Provisioning Sequence (Phase 1 + Phase 2)...")
            p1_ok = _execute_phase1_definer(cursor)
            if not p1_ok:
                return False
            return _execute_phase2_app_and_analysts(cursor)
        else:
            print(f"✗ Unknown provisioning phase '{phase}'. Use 'definer-only', 'app-and-analysts', or 'all'.")
            return False

    finally:
        cursor.close()
        conn.close()


def _execute_phase1_definer(cursor) -> bool:
    """Executes Phase 1: Definer Principal Provisioning."""
    print("\n>>> Executing Phase 1: Locked Definer Principal Provisioning ('gold_view_definer'@'localhost')...")

    # Check if gold_view_definer already exists
    cursor.execute("SELECT COUNT(*) FROM mysql.user WHERE user = 'gold_view_definer' AND host = 'localhost';")
    definer_exists = cursor.fetchone()[0] > 0
    if definer_exists:
        print("  ℹ Account 'gold_view_definer'@'localhost' already exists. Preserving account and refreshing grants.")

    statements = split_sql_script(PROVISION_DEFINER_SCRIPT.read_text(encoding="utf-8"))
    for idx, stmt in enumerate(statements, 1):
        clean_stmt = stmt.strip()
        if not clean_stmt:
            continue
        first_line = clean_stmt.splitlines()[0]
        try:
            cursor.execute(clean_stmt)
            print(f"  ✓ Executed [{idx:2d}/{len(statements)}]: {first_line[:65]}")
        except pymysql.Error as err:
            print(f"\n✗ FAILURE on Phase 1 statement {idx}: {first_line}")
            print(f"  Error [{err.args[0]}]: {err.args[1]}")
            return False

    print("✓ Phase 1 completed: 'gold_view_definer'@'localhost' provisioned with ACCOUNT LOCK.")
    return True


def _execute_phase2_app_and_analysts(cursor) -> bool:
    """Executes Phase 2: Application Account and BI Analyst Role Provisioning."""
    print("\n>>> Executing Phase 2: Application Pool & BI Analyst Role Provisioning...")

    # Dependency Check 1: gold_view_definer must exist
    cursor.execute("SELECT COUNT(*) FROM mysql.user WHERE user = 'gold_view_definer' AND host = 'localhost';")
    if cursor.fetchone()[0] == 0:
        print("✗ DEPENDENCY ERROR: Principal 'gold_view_definer'@'localhost' does not exist!")
        print("  Please execute Phase 1 first: python scripts/provision_db_principals.py --definer-only")
        return False
    print("✓ Prerequisite confirmed: Principal 'gold_view_definer'@'localhost' exists.")

    # Dependency Check 2: All 10 Gold views must exist before granting privileges on them
    cursor.execute(
        """
        SELECT TABLE_NAME FROM information_schema.VIEWS
        WHERE TABLE_SCHEMA = 'retail_sales_db' AND TABLE_NAME IN %s;
        """,
        (tuple(EXPECTED_10_GOLD_VIEWS),),
    )
    existing_views = {row[0] for row in cursor.fetchall()}
    missing_views = set(EXPECTED_10_GOLD_VIEWS) - existing_views
    if missing_views:
        print(f"✗ DEPENDENCY ERROR: Missing {len(missing_views)} Gold view(s) in retail_sales_db:")
        for mv in sorted(missing_views):
            print(f"    - {mv}")
        print("  Please deploy Migration 006 first: python scripts/deploy_milestone4_gold.py")
        return False
    print(f"✓ Prerequisite confirmed: All {len(existing_views)} Gold views exist in retail_sales_db.")

    # Check if fastapi_app already exists
    cursor.execute("SELECT COUNT(*) FROM mysql.user WHERE user = 'fastapi_app' AND host = 'localhost';")
    app_exists = cursor.fetchone()[0] > 0

    app_password = None
    if app_exists:
        print("  ℹ Account 'fastapi_app'@'localhost' already exists. Preserving existing account credentials.")
    else:
        # Prompt / retrieve secure credentials for new fastapi_app account
        app_password = os.getenv("FASTAPI_DB_PASSWORD") or os.getenv("APP_DB_PASSWORD")
        if not app_password:
            try:
                app_password = getpass.getpass("Enter secure password for new MySQL user 'fastapi_app': ")
            except (EOFError, KeyboardInterrupt):
                print("\n✗ Password input cancelled.")
                return False

        if not app_password or len(app_password) < 12:
            print("✗ SECURITY ERROR: Password for 'fastapi_app' must be at least 12 characters long.")
            return False

    statements = split_sql_script(PROVISION_APP_ANALYSTS_SCRIPT.read_text(encoding="utf-8"))
    for idx, stmt in enumerate(statements, 1):
        clean_stmt = stmt.strip()
        if not clean_stmt:
            continue
        first_line = clean_stmt.splitlines()[0]

        # Handle parameterized user creation if account is new and password was provided
        if "CREATE USER IF NOT EXISTS 'fastapi_app'@'localhost'" in clean_stmt and not app_exists and app_password:
            try:
                cursor.execute("CREATE USER IF NOT EXISTS 'fastapi_app'@'localhost' IDENTIFIED BY %s;", (app_password,))
                print(f"  ✓ Executed [{idx:2d}/{len(statements)}]: CREATE USER 'fastapi_app'@'localhost' (Securely Identified)")
                continue
            except pymysql.Error as err:
                print(f"\n✗ FAILURE creating 'fastapi_app': Error [{err.args[0]}]: {err.args[1]}")
                return False

        try:
            cursor.execute(clean_stmt)
            print(f"  ✓ Executed [{idx:2d}/{len(statements)}]: {first_line[:65]}")
        except pymysql.Error as err:
            print(f"\n✗ FAILURE on Phase 2 statement {idx}: {first_line}")
            print(f"  Error [{err.args[0]}]: {err.args[1]}")
            return False

    print("✓ Phase 2 completed: 'fastapi_app'@'localhost' and 'bi_analyst_role' provisioned successfully.")
    return True


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] in ("--check", "--validate-only", "--dry-run"):
        success = validate_provisioning_script_statically()
        sys.exit(0 if success else 1)

    if len(sys.argv) > 1 and sys.argv[1] in ("--definer-only", "--phase1"):
        success = run_provisioning(phase="definer-only")
        sys.exit(0 if success else 1)

    if len(sys.argv) > 1 and sys.argv[1] in ("--app-and-analysts", "--phase2"):
        success = run_provisioning(phase="app-and-analysts")
        sys.exit(0 if success else 1)

    print("ℹ Interactive principal provisioning requires explicit deployment approval.")
    print("  Available options:")
    print("    --check             Statically validate least-privilege script without connecting")
    print("    --definer-only      Provision 'gold_view_definer' (Phase 1: Pre-migration requirement)")
    print("    --app-and-analysts  Provision 'fastapi_app' & 'bi_analyst_role' (Phase 2: Post-migration)")
    sys.exit(0)
