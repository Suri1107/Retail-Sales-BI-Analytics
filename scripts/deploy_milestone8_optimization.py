"""Controlled Gold Layer Query Optimization Deployment Runner for Milestone 8.

Authoritative Specification: Milestone 8 Phase 2 Pre-Deployment Validation
Target: Replace slow un-indexed views with optimizer-friendly active version driven views.
Safety & Atomicity Protections:
- Automated Compensation Rollback: If any view DDL fails, previously replaced views
  are automatically reverted to their exact baseline definitions.
- Non-destructive: Zero DROP, zero ALTER TABLE, zero TRUNCATE.
- Definitive security: Enforces DEFINER = 'gold_view_definer'@'localhost' & SQL SECURITY DEFINER.
- Bronze immutability: Verifies retail_transactions row count (541,909) before and after.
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

OPTIMIZED_SQL = PROJECT_ROOT / "sql" / "candidate" / "006_optimized_gold_views.sql"
ROLLBACK_SQL = PROJECT_ROOT / "sql" / "candidate" / "006_rollback_gold_views.sql"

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
    no_block = re.sub(r"/\*.*?\*/", "", sql, flags=re.DOTALL)
    clean_lines = []
    for line in no_block.splitlines():
        trimmed = line.strip()
        if trimmed.startswith("--") or trimmed.startswith("#"):
            continue
        clean_lines.append(line)
    return "\n".join(clean_lines).strip()


def extract_view_name(stmt: str) -> str | None:
    clean = strip_sql_comments(stmt).strip()
    m = re.search(r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:DEFINER\s*=\s*'[^']+'@'[^']+'\s+)?(?:SQL\s+SECURITY\s+(?:DEFINER|INVOKER)\s+)?VIEW\s+`?([a-zA-Z0-9_]+)`?", clean, re.I)
    return m.group(1) if m else None


def load_baseline_rollback_map() -> dict[str, str]:
    """Loads baseline CREATE VIEW statements indexed by view name for automated compensation."""
    if not ROLLBACK_SQL.exists():
        raise FileNotFoundError(f"Rollback SQL file missing at: {ROLLBACK_SQL}")
    content = ROLLBACK_SQL.read_text(encoding="utf-8")
    statements = split_sql_script(content)
    rollback_map = {}
    for stmt in statements:
        v_name = extract_view_name(stmt)
        if v_name:
            rollback_map[v_name] = strip_sql_comments(stmt).strip()
    return rollback_map


def validate_view_statement(stmt: str) -> tuple[bool, str]:
    clean_body = strip_sql_comments(stmt).strip()
    if not clean_body:
        return True, "Empty/Comment statement"

    if re.search(r"^\s*DROP\b", clean_body, re.IGNORECASE):
        return False, f"CRITICAL: Blocked forbidden DROP: '{clean_body[:50]}'"

    first_word = clean_body.split()[0].upper()
    if first_word in ("ALTER", "TRUNCATE", "DELETE", "INSERT", "UPDATE", "RENAME"):
        return False, f"CRITICAL: Blocked forbidden '{first_word}' statement!"

    if first_word == "USE":
        if not re.match(r"^USE\s+`?retail_sales_db`?;?$", clean_body.strip(), re.IGNORECASE):
            return False, f"CRITICAL: Blocked unapproved USE: '{clean_body[:50]}'"
        return True, "USE retail_sales_db"

    if first_word == "CREATE":
        m_view = re.match(
            r"^CREATE\s+(?:OR\s+REPLACE\s+)?(?:DEFINER\s*=\s*'([^']+)'@'([^']+)'\s+)?(?:SQL\s+SECURITY\s+(DEFINER|INVOKER)\s+)?VIEW\s+`?([a-zA-Z0-9_]+)`?",
            clean_body,
            re.IGNORECASE,
        )
        if not m_view:
            return False, f"CRITICAL: Blocked unapproved CREATE statement: '{clean_body[:50]}'"

        definer_user = m_view.group(1)
        definer_host = m_view.group(2)
        sec_type = (m_view.group(3) or "DEFINER").upper()
        view_name = m_view.group(4)

        if view_name not in EXPECTED_10_GOLD_VIEWS:
            return False, f"CRITICAL: Unapproved view `{view_name}`!"
        if definer_user != "gold_view_definer" or definer_host != "localhost":
            return False, f"CRITICAL: View `{view_name}` must have DEFINER 'gold_view_definer'@'localhost'!"
        if sec_type != "DEFINER":
            return False, f"CRITICAL: View `{view_name}` must specify SQL SECURITY DEFINER!"

        return True, f"CREATE VIEW `{view_name}` (DEFINER='gold_view_definer'@'localhost')"

    return False, f"CRITICAL: Blocked statement '{first_word}'"


def validate_statically() -> bool:
    print("=" * 80)
    print("  STATIC PRE-FLIGHT AUDIT: CANDIDATE OPTIMIZED GOLD VIEWS")
    print("=" * 80)

    if not OPTIMIZED_SQL.exists():
        print(f"✗ File not found: {OPTIMIZED_SQL}")
        return False

    content = OPTIMIZED_SQL.read_text(encoding="utf-8")
    statements = split_sql_script(content)
    found_views = []

    for idx, stmt in enumerate(statements, 1):
        is_valid, msg = validate_view_statement(stmt)
        if not is_valid:
            print(f"  ✗ Statement {idx} REJECTED: {msg}")
            return False
        if msg.startswith("CREATE VIEW "):
            found_views.append(msg.split("`")[1])
        print(f"  ✓ Statement [{idx:2d}/{len(statements)}]: {msg}")

    if sorted(found_views) != sorted(EXPECTED_10_GOLD_VIEWS):
        print(f"✗ View mismatch! Found: {found_views}")
        return False

    # Also validate rollback map integrity
    rb_map = load_baseline_rollback_map()
    if sorted(rb_map.keys()) != sorted(EXPECTED_10_GOLD_VIEWS):
        print(f"✗ Rollback map mismatch! Missing views: {set(EXPECTED_10_GOLD_VIEWS) - set(rb_map.keys())}")
        return False

    print("\n✓ Static pre-flight PASSED:")
    print("  - All 10 views verified with gold_view_definer security.")
    print("  - Rollback compensation map verified for all 10 views.")
    return True


def get_admin_connection():
    host = os.getenv("MYSQL_HOST", "localhost")
    port = int(os.getenv("MYSQL_PORT", "3306"))
    user = os.getenv("MYSQL_ADMIN_USER", "root")
    database = os.getenv("MYSQL_DATABASE", "retail_sales_db")
    password = os.getenv("MYSQL_ROOT_PASSWORD", None)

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
        print(f"✗ Admin connection failed [Error {err.args[0]}]: {err.args[1]}")
        return None


def run_deployment():
    if not validate_statically():
        return False

    rollback_map = load_baseline_rollback_map()
    conn = get_admin_connection()
    if not conn:
        print("✗ Deployment aborted: No admin connection.")
        return False

    with conn.cursor() as cur:
        # Enforce 10-second DDL metadata lock wait timeout to prevent hanging
        cur.execute("SET SESSION lock_wait_timeout = 10;")
        print("  ✓ Enforced session lock_wait_timeout = 10 seconds.")

        # Pre-check: Verify Bronze row count
        cur.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_before = cur.fetchone()[0]
        if bronze_before != 541909:
            print(f"✗ ABORT: Bronze record count changed! Found {bronze_before}")
            return False

        content = OPTIMIZED_SQL.read_text(encoding="utf-8")
        statements = split_sql_script(content)
        applied_views = []

        print(f"\nApplying {len(statements)} view statements with automated compensation rollback...")
        try:
            for idx, stmt in enumerate(statements, 1):
                clean = strip_sql_comments(stmt).strip()
                if not clean:
                    continue
                v_name = extract_view_name(clean)
                cur.execute(clean)
                if v_name:
                    applied_views.append(v_name)
                    print(f"  ✓ [{idx:2d}/{len(statements)}] Successfully applied: `{v_name}`")
                else:
                    print(f"  ✓ [{idx:2d}/{len(statements)}] Executed: {clean[:40]}")

        except (Exception, KeyboardInterrupt) as exc:
            print("\n" + "!" * 80)
            if isinstance(exc, KeyboardInterrupt):
                print("! EXECUTION INTERRUPTED BY USER (Ctrl+C) DURING VIEW DEPLOYMENT")
            else:
                print(f"✗ EXECUTION FAILURE DURING VIEW DEPLOYMENT: {exc}")
                if "Lock wait timeout exceeded" in str(exc):
                    print("  -> Root Cause: Table Metadata Lock (MDL) held by an active or pooled database session.")
                    print("  -> Remediate: Restart the application connection pool or terminate the holding session before retrying.")
            print(f"  Triggering automated compensation rollback for {len(applied_views)} applied views...")
            print("!" * 80)

            # Automated Compensation Rollback
            rollback_success = True
            for v_revert in reversed(applied_views):
                try:
                    revert_stmt = rollback_map.get(v_revert)
                    if revert_stmt:
                        cur.execute(revert_stmt)
                        print(f"  ↺ [COMPENSATED] Reverted `{v_revert}` to original baseline definition.")
                    else:
                        print(f"  ✗ [ERROR] Missing rollback definition for `{v_revert}`!")
                        rollback_success = False
                except Exception as rb_exc:
                    print(f"  ✗ [FATAL] Failed to revert `{v_revert}`: {rb_exc}")
                    rollback_success = False

            if rollback_success:
                print("\n[✓] Safe Rollback Complete: Database successfully restored to 100% baseline state.")
            else:
                print("\n[!] WARNING: Partial compensation encountered errors. Immediate manual review required.")
            return False

        # Post-check: Verify Bronze row count
        cur.execute("SELECT COUNT(*) FROM retail_transactions;")
        bronze_after = cur.fetchone()[0]
        if bronze_after != 541909:
            print(f"✗ CRITICAL VIOLATION: Bronze record count changed! Found {bronze_after}")
            return False

        print("\n[✓] All 10 optimized Gold views successfully deployed!")
        print(f"[✓] Bronze table integrity confirmed: exactly {bronze_after:,} rows.")
    conn.close()
    return True


if __name__ == "__main__":
    if "--check" in sys.argv:
        success = validate_statically()
        sys.exit(0 if success else 1)
    elif "--deploy" in sys.argv:
        success = run_deployment()
        sys.exit(0 if success else 1)
    else:
        print("Usage: python scripts/deploy_milestone8_optimization.py [--check | --deploy]")
        print("Pass --deploy to execute live view deployment with automated compensation rollback.")
        sys.exit(1)
