"""Milestone 21 — Idempotent backfill of existing uploaded datasets into user_dataset_output_snapshots."""

from __future__ import annotations

import asyncio
from pathlib import Path
import sys
from typing import Dict, Optional

from sqlalchemy import text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.extend([str(PROJECT_ROOT), str(PROJECT_ROOT / "backend")])

from app.core.database import async_session_factory, engine  # noqa: E402
from app.services.telemetry_service import capture_dataset_snapshot_from_db  # noqa: E402


async def backfill() -> None:
    async with async_session_factory() as db:
        users_res = await db.execute(
            text("SELECT user_id, tenant_id, email, user_role FROM app_users ORDER BY created_at ASC;")
        )
        users = [dict(r) for r in users_res.mappings().all()]
        user_by_id: Dict[str, Dict] = {u["user_id"]: u for u in users}
        owner_by_tenant: Dict[str, Dict] = {}
        for u in users:
            if u["tenant_id"] not in owner_by_tenant or u["user_role"] in ("ADMIN", "OPERATOR"):
                owner_by_tenant[u["tenant_id"]] = u

        uploads_res = await db.execute(
            text(
                """
                SELECT u.tenant_id, u.dataset_id, u.upload_id, u.current_fencing_token,
                       u.worker_id, u.source_file_name,
                       av.active_upload_id, av.active_fencing_token, av.activated_by_user
                FROM tenant_dataset_upload_registry u
                LEFT JOIN tenant_dataset_active_version av
                  ON av.tenant_id = u.tenant_id AND av.dataset_id = u.dataset_id
                ORDER BY u.created_at ASC;
                """
            )
        )
        uploads = [dict(r) for r in uploads_res.mappings().all()]

        count = 0
        for row in uploads:
            tid = row["tenant_id"]
            did = row["dataset_id"]
            uid = row["upload_id"]
            ft = int(
                row["active_fencing_token"]
                if row.get("active_upload_id") == uid and row.get("active_fencing_token") is not None
                else row["current_fencing_token"]
            )

            # Resolve owner user_id: activated_by_user -> worker_id suffix -> tenant owner
            owner_uid: Optional[str] = None
            if row.get("activated_by_user") and row["activated_by_user"] in user_by_id:
                owner_uid = row["activated_by_user"]
            elif row.get("worker_id") and str(row["worker_id"]).startswith("fastapi_worker_"):
                cand = str(row["worker_id"]).replace("fastapi_worker_", "", 1)
                if cand in user_by_id:
                    owner_uid = cand
            if not owner_uid and tid in owner_by_tenant:
                owner_uid = owner_by_tenant[tid]["user_id"]

            if not owner_uid:
                print(f"SKIP {tid}/{uid}: no matching owner user_id")
                continue

            snap_id = await capture_dataset_snapshot_from_db(
                db=db,
                user_id=owner_uid,
                tenant_id=tid,
                dataset_id=did,
                upload_id=uid,
                fencing_token=ft,
            )
            await db.commit()
            owner_email = user_by_id.get(owner_uid, {}).get("email", owner_uid)
            print(f"BACKFILLED {snap_id} -> {owner_email} ({tid}) | {did}:{uid}:{ft} ({row['source_file_name']})")
            count += 1

        check_res = await db.execute(
            text(
                """
                SELECT d.snapshot_id, u.email, d.tenant_id, d.dataset_version_id,
                       d.raw_row_count, d.silver_row_count, d.quarantine_row_count, d.total_revenue_gbp
                FROM user_dataset_output_snapshots d
                JOIN app_users u ON u.user_id = d.user_id
                ORDER BY d.captured_at DESC;
                """
            )
        )
        rows = check_res.mappings().all()
        print(f"TOTAL_PROCESSED={count} TOTAL_SNAPSHOTS_IN_DB={len(rows)}")
        for r in rows:
            print(
                f"  {r['email']} | {r['tenant_id']} | {r['dataset_version_id']} | "
                f"raw={r['raw_row_count']} silver={r['silver_row_count']} quar={r['quarantine_row_count']} rev=£{r['total_revenue_gbp']}"
            )
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(backfill())
