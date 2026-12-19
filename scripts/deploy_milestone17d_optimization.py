"""Automated Milestone 17D deployment script with backfill-before-switch, bounded timeouts, progress reporting, and rollback recovery.

Safety:
- Never accesses `surajdb`.
- Requires BOTH `--live` AND `--confirm-live` to run against live port 3306; otherwise refuses live execution.
"""

from __future__ import annotations

import argparse
import getpass
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from dotenv import load_dotenv
import pymysql


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")
MYSQL_BIN = Path(r"C:\Program Files\MySQL\MySQL Server 8.4\bin")
MYSQL_EXE = MYSQL_BIN / "mysql.exe"
MYSQLDUMP_EXE = MYSQL_BIN / "mysqldump.exe"

MIGRATION_010 = PROJECT_ROOT / "sql/migrations/010_permanent_gold_optimization.sql"
MIGRATION_010B = PROJECT_ROOT / "sql/migrations/010b_switch_gold_views.sql"
ROLLBACK_010 = PROJECT_ROOT / "sql/migrations/010_rollback_permanent_gold_optimization.sql"
BASELINE_006 = PROJECT_ROOT / "sql/migrations/006_create_gold_analytical_views.sql"


def run_sql_file(host: str, port: int, user: str, password: str | None, sql_file: Path, timeout_sec: int = 120) -> float:
    t0 = time.perf_counter()
    cmd = [str(MYSQL_EXE), f"--host={host}", f"--port={port}", f"--user={user}", "--default-character-set=utf8mb4"]
    if password:
        cmd.append(f"--password={password}")
    cmd.append("retail_sales_db")
    proc = subprocess.run(
        cmd,
        input=sql_file.read_bytes(),
        capture_output=True,
        timeout=timeout_sec,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"mysql.exe failed on {sql_file.name}: {proc.stderr.decode('utf-8', errors='replace')}")
    return (time.perf_counter() - t0) * 1000.0


def deploy(
    host: str,
    port: int,
    admin_user: str,
    admin_password: str | None,
    app_user: str,
    app_password: str,
    backfill_timeout_sec: int = 300,
) -> dict:
    views_switched = False
    stats: dict = {"steps": [], "backfilled": []}

    try:
        # [1/5] Create versioned summary tables + sp_refresh_tenant_gold_summaries (baseline views untouched)
        print("[1/5] Applying 010_permanent_gold_optimization.sql (tables + stored procedure; live views unchanged)...")
        ms1 = run_sql_file(host, port, admin_user, admin_password, MIGRATION_010, timeout_sec=120)
        stats["steps"].append({"step": "apply_010_ddl", "ms": round(ms1, 2)})
        print(f"      Done ({ms1:.1f} ms)")

        # [2/5] Discover and backfill ALL active datasets BEFORE switching live views
        print("[2/5] Discovering active datasets in tenant_dataset_active_version...")
        admin_conn = pymysql.connect(
            host=host,
            port=port,
            user=admin_user,
            password=admin_password or "",
            database="retail_sales_db",
            connect_timeout=10,
            read_timeout=backfill_timeout_sec,
            write_timeout=120,
            cursorclass=pymysql.cursors.DictCursor,
        )
        with admin_conn.cursor() as cur:
            # Verify least-privilege grants for definer and app user before backfill
            cur.execute("SHOW GRANTS FOR 'gold_view_definer'@'localhost';")
            definer_grants = "\n".join(str(next(iter(r.values()))) for r in cur.fetchall())
            if "sp_refresh_tenant_gold_summaries" not in definer_grants or "sp_refresh_tenant_affinity_chunk" not in definer_grants:
                raise RuntimeError("Missing EXECUTE grant on M17D procedures for gold_view_definer@localhost")
            cur.execute("SHOW GRANTS FOR 'fastapi_app'@'localhost';")
            app_grants = "\n".join(str(next(iter(r.values()))) for r in cur.fetchall())
            if "sp_refresh_tenant_gold_summaries" not in app_grants or "sp_refresh_tenant_affinity_chunk" not in app_grants:
                raise RuntimeError("Missing EXECUTE grant on M17D procedures for fastapi_app@localhost")

            # Collation compatibility preflight check (must match silver_retail_transactions & tenant_dataset_active_version = utf8mb4_bin)
            cur.execute(
                """
                SELECT TABLE_NAME, COLUMN_NAME, COLLATION_NAME
                FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = 'retail_sales_db'
                  AND TABLE_NAME IN (
                      'tenant_dataset_active_version',
                      'silver_retail_transactions',
                      'gold_agg_sales_overview',
                      'gold_agg_daily_sales',
                      'gold_agg_monthly_trends',
                      'gold_agg_product_performance',
                      'gold_agg_customer_rfm',
                      'gold_agg_country_performance',
                      'gold_agg_product_affinity'
                  )
                  AND COLUMN_NAME IN ('tenant_id', 'dataset_id', 'upload_id', 'active_upload_id');
                """
            )
            bad_cols = [r for r in cur.fetchall() if r["COLLATION_NAME"] != "utf8mb4_bin"]
            if bad_cols:
                raise RuntimeError(f"Collation mismatch on identifier columns (expected utf8mb4_bin): {bad_cols}")

            cur.execute(
                """
                SELECT PARAMETER_NAME, COLLATION_NAME
                FROM information_schema.PARAMETERS
                WHERE SPECIFIC_SCHEMA = 'retail_sales_db'
                  AND SPECIFIC_NAME = 'sp_refresh_tenant_gold_summaries'
                  AND PARAMETER_NAME IN ('p_tenant_id', 'p_dataset_id', 'p_upload_id');
                """
            )
            bad_params = [r for r in cur.fetchall() if r["COLLATION_NAME"] != "utf8mb4_bin"]
            if bad_params:
                raise RuntimeError(f"Collation mismatch on sp_refresh_tenant_gold_summaries parameters: {bad_params}")
            print("      Preflight grants & utf8mb4_bin collation compatibility PASSED.")
            cur.execute(
                """
                SELECT av.tenant_id, av.dataset_id, av.active_upload_id, av.active_fencing_token,
                       COALESCE(t.is_active, 0) AS tenant_is_active
                FROM tenant_dataset_active_version av
                LEFT JOIN app_tenants t ON t.tenant_id = av.tenant_id
                ORDER BY av.tenant_id, av.dataset_id;
                """
            )
            all_pointers = cur.fetchall()
        admin_conn.close()

        active_rows = [r for r in all_pointers if int(r["tenant_is_active"]) == 1]
        inactive_rows = [r for r in all_pointers if int(r["tenant_is_active"]) != 1]
        for inact in inactive_rows:
            print(
                f"      [SKIP] Inactive/orphaned workspace {inact['tenant_id']} / {inact['dataset_id']} "
                f"(upload={inact['active_upload_id']}, is_active=0) preserved untouched."
            )
        print(f"      Found {len(active_rows)} active dataset(s) to backfill ({len(inactive_rows)} inactive skipped).")

        app_conn = pymysql.connect(
            host=host,
            port=port,
            user=app_user,
            password=app_password,
            database="retail_sales_db",
            connect_timeout=10,
            read_timeout=backfill_timeout_sec + 180,  # Safety margin above server max_execution_time
            write_timeout=120,
            cursorclass=pymysql.cursors.DictCursor,
        )
        try:
            with app_conn.cursor() as cur:
                # Prevalidate EVERY active dataset's tenant context BEFORE running expensive backfills
                for row in active_rows:
                    t_id = row["tenant_id"]
                    try:
                        cur.execute("CALL sp_set_app_tenant_context(%s);", (t_id,))
                        cur.execute("SELECT (fn_get_effective_tenant() COLLATE utf8mb4_bin) AS eff;")
                        eff = cur.fetchone()["eff"]
                        if eff != t_id:
                            raise RuntimeError(f"Tenant context mismatch during prevalidation: expected {t_id}, got {eff}")
                    finally:
                        cur.execute("CALL sp_clear_app_tenant_context();")
                print(f"      Tenant context prevalidation PASSED for all {len(active_rows)} active dataset(s).")

                cur.execute(f"SET SESSION max_execution_time = {backfill_timeout_sec * 1000};")
                cur.execute("SET SESSION net_read_timeout = 300;")
                cur.execute("SET SESSION net_write_timeout = 300;")
                cur.execute("SET SESSION innodb_lock_wait_timeout = 120;")
                cur.execute("SELECT CONNECTION_ID() AS cid;")
                app_cid = int(cur.fetchone()["cid"])

                for idx, row in enumerate(active_rows, start=1):
                    t_id = row["tenant_id"]
                    d_id = row["dataset_id"]
                    u_id = row["active_upload_id"]
                    tok = int(row["active_fencing_token"])
                    print(f"      [{idx}/{len(active_rows)}] Backfilling {t_id} / {d_id} (upload={u_id}, token={tok}, conn_id={app_cid})...", flush=True)
                    t0 = time.perf_counter()
                    done_evt = threading.Event()

                    def _monitor_backfill() -> None:
                        while not done_evt.wait(15.0):
                            elapsed_s = time.perf_counter() - t0
                            try:
                                mc = pymysql.connect(
                                    host=host, port=port, user=admin_user, password=admin_password or "",
                                    database="retail_sales_db", connect_timeout=5, read_timeout=10,
                                )
                                try:
                                    with mc.cursor() as mcur:
                                        mcur.execute("SHOW PROCESSLIST;")
                                        proc_info = [p for p in mcur.fetchall() if int(p[0]) == app_cid]
                                        state = proc_info[0][6] if proc_info else "idle"
                                        info_sql = str(proc_info[0][7])[:60] if (proc_info and proc_info[0][7]) else ""
                                        print(f"          ... {elapsed_s:.0f}s elapsed ({state}: {info_sql})", flush=True)
                                        if elapsed_s > backfill_timeout_sec + 30:
                                            print(f"          [TIMEOUT] Cancelling orphaned query on conn_id={app_cid}...", flush=True)
                                            mcur.execute(f"KILL QUERY {app_cid};")
                                            break
                                finally:
                                    mc.close()
                            except Exception:
                                pass

                    mon_thread = threading.Thread(target=_monitor_backfill, daemon=True)
                    mon_thread.start()
                    try:
                        cur.execute("CALL sp_set_app_tenant_context(%s);", (t_id,))
                        cur.execute("CALL sp_refresh_tenant_gold_summaries(%s, %s, %s, %s);", (t_id, d_id, u_id, tok))
                    finally:
                        done_evt.set()
                        mon_thread.join(timeout=2.0)
                        try:
                            cur.execute("CALL sp_clear_app_tenant_context();")
                        except Exception:
                            pass

                    elapsed = (time.perf_counter() - t0) * 1000.0
                    stats["backfilled"].append({"tenant_id": t_id, "dataset_id": d_id, "upload_id": u_id, "token": tok, "ms": round(elapsed, 2)})
                    print(f"          Completed in {elapsed:.1f} ms", flush=True)
        finally:
            app_conn.close()

        # [3/5] Verify every active dataset has populated summaries BEFORE switching views
        print("[3/5] Verifying backfill completeness before switching live views...")
        admin_conn = pymysql.connect(
            host=host,
            port=port,
            user=admin_user,
            password=admin_password or "",
            database="retail_sales_db",
            connect_timeout=10,
            read_timeout=30,
            cursorclass=pymysql.cursors.DictCursor,
        )
        with admin_conn.cursor() as cur:
            cur.execute(
                """
                SELECT av.tenant_id, av.dataset_id, av.active_upload_id, av.active_fencing_token
                FROM tenant_dataset_active_version av
                JOIN app_tenants t
                  ON t.tenant_id = av.tenant_id
                 AND t.is_active = TRUE
                LEFT JOIN gold_agg_sales_overview g
                  ON g.tenant_id = av.tenant_id
                 AND g.dataset_id = av.dataset_id
                 AND g.upload_id = av.active_upload_id
                 AND g.fencing_token = av.active_fencing_token
                WHERE g.tenant_id IS NULL;
                """
            )
            missing = cur.fetchall()
        admin_conn.close()
        if missing:
            raise RuntimeError(f"Backfill verification failed; missing summaries for: {missing}")
        print(f"      All {len(active_rows)} active dataset(s) verified in gold_agg_sales_overview.")

        # [4/5] Switch live v_gold_* views via 010b_switch_gold_views.sql
        print("[4/5] Switching v_gold_* views via 010b_switch_gold_views.sql...")
        views_switched = True
        ms4 = run_sql_file(host, port, admin_user, admin_password, MIGRATION_010B, timeout_sec=60)
        stats["steps"].append({"step": "switch_010b_views", "ms": round(ms4, 2)})
        print(f"      Done ({ms4:.1f} ms)")

        # [5/5] Post-switch smoke check
        print("[5/5] Running post-switch smoke check across active tenants...")
        app_conn = pymysql.connect(
            host=host,
            port=port,
            user=app_user,
            password=app_password,
            database="retail_sales_db",
            connect_timeout=10,
            read_timeout=30,
            cursorclass=pymysql.cursors.DictCursor,
        )
        try:
            with app_conn.cursor() as cur:
                cur.execute("SET SESSION max_execution_time = 10000;")
                for row in active_rows:
                    cur.execute("CALL sp_set_app_tenant_context(%s);", (row["tenant_id"],))
                    cur.execute("SELECT total_orders, net_sales FROM v_gold_sales_overview;")
                    ov = cur.fetchone()
                    if ov is None:
                        raise RuntimeError(f"Post-switch smoke check returned None for {row['tenant_id']}")
                    cur.execute("CALL sp_clear_app_tenant_context();")
        finally:
            app_conn.close()
        print("      Post-switch smoke check PASSED (6 core summaries live; run scripts/run_m17d_affinity_job.py for background affinity).")
        return stats

    except Exception as exc:
        print(f"[ERROR] Deployment failed: {exc}", file=sys.stderr)
        print("[ROLLBACK] Initiating automatic rollback recovery...", file=sys.stderr)
        try:
            rb_conn = pymysql.connect(
                host=host,
                port=port,
                user=admin_user,
                password=admin_password or "",
                database="retail_sales_db",
                connect_timeout=10,
                autocommit=True,
            )
            try:
                with rb_conn.cursor() as rcur:
                    for raw_stmt in ROLLBACK_010.read_text(encoding="utf-8").split(";"):
                        stmt = "\n".join(
                            ln for ln in raw_stmt.splitlines() if ln.strip() and not ln.strip().startswith("--")
                        ).strip()
                        if not stmt or stmt.upper().startswith("USE "):
                            continue
                        try:
                            rcur.execute(stmt)
                        except pymysql.err.MySQLError as rb_sql_err:
                            # Ignore 1141 (no such grant) during partial-failure rollback
                            if rb_sql_err.args and rb_sql_err.args[0] == 1141:
                                continue
                            raise
            finally:
                rb_conn.close()
            if views_switched:
                run_sql_file(host, port, admin_user, admin_password, BASELINE_006, timeout_sec=120)
            print("[ROLLBACK] Rollback recovery completed cleanly.", file=sys.stderr)
        except Exception as rb_exc:
            print(f"[CRITICAL] Rollback recovery encountered error: {rb_exc}", file=sys.stderr)
        raise


def create_backup(host: str, port: int, admin_user: str, admin_password: str | None) -> Path:
    backup_dir = PROJECT_ROOT / "storage" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    out_file = backup_dir / f"retail_sales_db_pre_m17d_{ts}.sql"
    cmd = [
        str(MYSQLDUMP_EXE),
        f"--host={host}",
        f"--port={port}",
        f"--user={admin_user}",
        "--single-transaction",
        "--routines",
        "--triggers",
        "--events",
        "retail_sales_db",
    ]
    if admin_password:
        cmd.append(f"--password={admin_password}")
    with out_file.open("wb") as fh:
        proc = subprocess.run(cmd, stdout=fh, stderr=subprocess.PIPE, timeout=300, check=False)
    if proc.returncode != 0:
        out_file.unlink(missing_ok=True)
        raise RuntimeError(f"mysqldump backup failed: {proc.stderr.decode('utf-8', errors='replace')}")
    print(f"[BACKUP] Created recoverable backup: {out_file} ({out_file.stat().st_size:,} bytes)")
    return out_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Milestone 17D Gold Optimization Automated Deployment")
    parser.add_argument("--host", default=os.getenv("MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=3307)
    parser.add_argument("--admin-user", default=os.getenv("MYSQL_ADMIN_USER", "root"))
    parser.add_argument("--admin-password", default=os.getenv("MYSQL_ROOT_PASSWORD", ""))
    parser.add_argument("--app-user", default=os.getenv("MYSQL_USER", "fastapi_app"))
    parser.add_argument("--app-password", default="")
    parser.add_argument("--backfill-timeout-sec", type=int, default=900)
    parser.add_argument("--create-backup", action="store_true")
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--confirm-live", action="store_true")
    args = parser.parse_args()

    if args.port == 3306 and not (args.live and args.confirm_live):
        print("Refusing live port 3306 execution without both --live and --confirm-live flags.", file=sys.stderr)
        sys.exit(2)

    admin_password = args.admin_password
    if args.live and not admin_password:
        admin_password = getpass.getpass(f"Enter MySQL password for '{args.admin_user}': ")

    app_password = args.app_password or (os.getenv("MYSQL_PASSWORD", "") if args.live else "FastApiTest!2026")
    if args.live and not app_password:
        app_password = getpass.getpass(f"Enter MySQL password for '{args.app_user}': ")

    if args.create_backup:
        create_backup(args.host, args.port, args.admin_user, admin_password)

    # Acquire advisory migration lock to prevent concurrent deployment/activation
    lock_conn = pymysql.connect(
        host=args.host,
        port=args.port,
        user=args.admin_user,
        password=admin_password or "",
        database="retail_sales_db",
        connect_timeout=10,
    )
    try:
        with lock_conn.cursor() as lcur:
            lcur.execute("SELECT GET_LOCK('retail_sales_m17d_deploy', 5);")
            if lcur.fetchone()[0] != 1:
                raise RuntimeError("Could not acquire retail_sales_m17d_deploy advisory lock; another migration is active.")
        deploy(
            host=args.host,
            port=args.port,
            admin_user=args.admin_user,
            admin_password=admin_password,
            app_user=args.app_user,
            app_password=app_password,
            backfill_timeout_sec=args.backfill_timeout_sec,
        )
    finally:
        try:
            with lock_conn.cursor() as lcur:
                lcur.execute("SELECT RELEASE_LOCK('retail_sales_m17d_deploy');")
        except Exception:
            pass
        lock_conn.close()


if __name__ == "__main__":
    main()
