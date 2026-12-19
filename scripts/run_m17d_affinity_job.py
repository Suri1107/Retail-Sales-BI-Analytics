"""Resumable chunked Product Affinity background job runner for Milestone 17D.

Processes active datasets in bounded invoice batches using
sp_refresh_tenant_affinity_chunk(), tracking progress in
gold_agg_affinity_job_status so incomplete results are never served.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import time
from dotenv import load_dotenv
import pymysql

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


def run_affinity_job(
    host: str,
    port: int,
    app_user: str,
    app_password: str,
    tenant_id: str | None = None,
    batch_size: int = 500,
    chunk_timeout_sec: int = 120,
) -> list[dict]:
    conn = pymysql.connect(
        host=host,
        port=port,
        user=app_user,
        password=app_password,
        database="retail_sales_db",
        connect_timeout=10,
        read_timeout=chunk_timeout_sec + 30,
        write_timeout=60,
        cursorclass=pymysql.cursors.DictCursor,
    )
    results: list[dict] = []
    try:
        with conn.cursor() as cur:
            cur.execute(f"SET SESSION max_execution_time = {chunk_timeout_sec * 1000};")
            if tenant_id:
                cur.execute(
                    """
                    SELECT av.tenant_id, av.dataset_id, av.active_upload_id, av.active_fencing_token
                    FROM tenant_dataset_active_version av
                    JOIN app_tenants t ON t.tenant_id = av.tenant_id AND t.is_active = TRUE
                    WHERE av.tenant_id = %s;
                    """,
                    (tenant_id,),
                )
            else:
                cur.execute(
                    """
                    SELECT av.tenant_id, av.dataset_id, av.active_upload_id, av.active_fencing_token
                    FROM tenant_dataset_active_version av
                    JOIN app_tenants t ON t.tenant_id = av.tenant_id AND t.is_active = TRUE
                    ORDER BY av.tenant_id, av.dataset_id;
                    """
                )
            targets = cur.fetchall()

            for row in targets:
                t_id = row["tenant_id"]
                d_id = row["dataset_id"]
                u_id = row["active_upload_id"]
                tok = int(row["active_fencing_token"])
                print(f"[AFFINITY] Starting/resuming {t_id} / {d_id} (upload={u_id}, token={tok}, batch={batch_size})...", flush=True)
                t0 = time.perf_counter()
                done = 0
                chunks = 0
                try:
                    cur.execute("CALL sp_set_app_tenant_context(%s);", (t_id,))
                    while not done:
                        chunks += 1
                        cur.execute("SET @m17d_aff_done = 0;")
                        cur.execute(
                            "CALL sp_refresh_tenant_affinity_chunk(%s, %s, %s, %s, %s, @m17d_aff_done);",
                            (t_id, d_id, u_id, tok, batch_size),
                        )
                        cur.execute("SELECT @m17d_aff_done AS done;")
                        done = int(cur.fetchone()["done"] or 0)
                        cur.execute(
                            "SELECT status, processed_invoices, total_invoices, pairs_upserted "
                            "FROM gold_agg_affinity_job_status "
                            "WHERE tenant_id=%s AND dataset_id=%s AND upload_id=%s AND fencing_token=%s;",
                            (t_id, d_id, u_id, tok),
                        )
                        st = cur.fetchone()
                        if st and (chunks % 5 == 0 or done):
                            print(
                                f"           chunk={chunks} status={st['status']} "
                                f"invoices={st['processed_invoices']}/{st['total_invoices']} "
                                f"pairs_upserted={st['pairs_upserted']}",
                                flush=True,
                            )
                finally:
                    try:
                        cur.execute("CALL sp_clear_app_tenant_context();")
                    except Exception:
                        pass
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                results.append({"tenant_id": t_id, "upload_id": u_id, "chunks": chunks, "ms": round(elapsed_ms, 2)})
                print(f"[AFFINITY] Completed {t_id} in {elapsed_ms:.1f} ms ({chunks} chunk(s)).", flush=True)
    finally:
        conn.close()
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Run resumable Milestone 17D Product Affinity job")
    parser.add_argument("--host", default=os.getenv("MYSQL_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MYSQL_PORT", "3306")))
    parser.add_argument("--app-user", default=os.getenv("MYSQL_USER", "fastapi_app"))
    parser.add_argument("--app-password", default=os.getenv("MYSQL_PASSWORD", ""))
    parser.add_argument("--tenant-id", default=None)
    parser.add_argument("--batch-size", type=int, default=500)
    parser.add_argument("--chunk-timeout-sec", type=int, default=120)
    args = parser.parse_args()

    run_affinity_job(
        host=args.host,
        port=args.port,
        app_user=args.app_user,
        app_password=args.app_password,
        tenant_id=args.tenant_id,
        batch_size=args.batch_size,
        chunk_timeout_sec=args.chunk_timeout_sec,
    )


if __name__ == "__main__":
    main()
