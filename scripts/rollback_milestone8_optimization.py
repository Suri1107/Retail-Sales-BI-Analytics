"""Rollback Runner for Milestone 8: Restores Original Baseline Gold Views."""

import getpass
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from sql_parser import split_sql_script
from deploy_milestone8_optimization import strip_sql_comments

load_dotenv()

ROLLBACK_SQL = PROJECT_ROOT / "sql" / "candidate" / "006_rollback_gold_views.sql"


def run_rollback():
    if not ROLLBACK_SQL.exists():
        print(f"✗ Rollback SQL file not found: {ROLLBACK_SQL}")
        return False

    host = os.getenv("MYSQL_HOST", "localhost")
    port = int(os.getenv("MYSQL_PORT", "3306"))
    user = os.getenv("MYSQL_ADMIN_USER", "root")
    database = os.getenv("MYSQL_DATABASE", "retail_sales_db")
    password = os.getenv("MYSQL_ROOT_PASSWORD", None)

    if not password:
        password = getpass.getpass(f"Enter MySQL password for admin user '{user}': ")

    conn = pymysql.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        database=database,
        charset="utf8mb4",
        autocommit=True,
    )

    with conn.cursor() as cur:
        content = ROLLBACK_SQL.read_text(encoding="utf-8")
        statements = split_sql_script(content)
        print(f"Reverting {len(statements)} statements to original baseline views...")
        for idx, stmt in enumerate(statements, 1):
            clean = strip_sql_comments(stmt).strip()
            if not clean:
                continue
            cur.execute(clean)
            print(f"  ✓ Reverted statement {idx}/{len(statements)}")

        print("\n[✓] Rollback successful: Original baseline Gold views restored.")
    conn.close()
    return True


if __name__ == "__main__":
    run_rollback()
