"""Reproducible Single-Domain Runner for Milestone 12 ML Training & Evaluation.

Trains ONE specified model domain at a time against live retail_sales_db (TENANT_DEFAULT),
registers candidate WITHOUT auto-activating (activate=False), verifies artifact SHA-256,
and saves persistent progress checkpoint under storage/models/TENANT_DEFAULT/m12_progress.json.
"""

import argparse
import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import text

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
load_dotenv(REPO_ROOT / ".env")

from backend.app.core.config import settings
from backend.app.core.database import async_session_factory, engine
from backend.app.schemas.persistence import MLTrainRequest
from backend.app.services.ml_training_service import MLTrainingService

DEFAULT_VERSION_TAGS = {
    "SALES_FORECAST": "v2.0.0-m12-forecast",
    "CUSTOMER_SEGMENTATION": "v2.0.0-m12-segmentation",
    "PURCHASE_PROPENSITY": "v2.0.0-m12-propensity",
    "PRODUCT_RECOMMENDATION": "v2.0.0-m12-recommender",
}


async def run_domain(domain: str, version_tag: str, seed: int = 42):
    tenant_id = "TENANT_DEFAULT"
    ckpt_path = settings.MODEL_ARTIFACT_DIR / tenant_id / "m12_progress.json"
    ckpt_path.parent.mkdir(parents=True, exist_ok=True)

    async with async_session_factory() as db:
        u_res = await db.execute(
            text("SELECT user_id, user_role FROM app_users WHERE tenant_id = :t AND is_active = TRUE AND user_role IN ('ADMIN','TENANT_ADMIN','DATA_ENGINEER') LIMIT 1;"),
            {"t": tenant_id},
        )
        u_row = u_res.mappings().first()
        assert u_row is not None, "No authorized admin/engineer user found in TENANT_DEFAULT."
        user_id, user_role = u_row["user_id"], u_row["user_role"]

        await db.execute(text("CALL sp_set_app_tenant_context(:t);"), {"t": tenant_id})
        try:
            req = MLTrainRequest(
                model_name=domain,
                version_tag=version_tag,
                activate=False,  # Mandatory rule: do NOT auto-activate trained candidates
                random_seed=seed,
            )
            resp = await MLTrainingService.train_and_register(db, tenant_id, user_id, user_role, req)
        finally:
            await db.execute(text("CALL sp_clear_app_tenant_context();"))

    # Verify saved artifact integrity independently
    art_json_path = settings.MODEL_ARTIFACT_DIR / resp.model.artifact_relative_path
    actual_sha = hashlib.sha256(art_json_path.read_bytes()).hexdigest().lower()
    assert actual_sha == resp.model.artifact_sha256, "Artifact SHA-256 mismatch after registration!"
    assert resp.model.is_active is False, "Trained candidate must NOT be auto-activated!"

    ckpt = json.loads(ckpt_path.read_text(encoding="utf-8")) if ckpt_path.exists() else {}
    ckpt[domain] = {
        "model_version_id": resp.model.model_version_id,
        "version_tag": resp.model.version_tag,
        "algorithm": resp.model.algorithm,
        "training_status": resp.model.training_status,
        "is_active": resp.model.is_active,
        "artifact_relative_path": resp.model.artifact_relative_path,
        "artifact_sha256": resp.model.artifact_sha256,
        "training_dataset_upload_id": resp.model.training_dataset_upload_id,
        "training_fencing_token": resp.model.training_fencing_token,
        "evaluation_metrics": resp.model.evaluation_metrics_json,
        "hyperparameters": resp.model.hyperparameters_json,
        "training_notes": resp.model.training_notes,
    }
    ckpt_path.write_text(json.dumps(ckpt, indent=2, default=str), encoding="utf-8")

    print("=" * 72)
    print(f"COMPLETED DOMAIN: {domain}")
    print(f"Model Version ID : {resp.model.model_version_id} ({resp.model.version_tag})")
    print(f"Selected Algo    : {resp.model.algorithm}")
    print(f"Registry Status  : {resp.model.training_status} (is_active={resp.model.is_active})")
    print(f"Artifact SHA-256 : {resp.model.artifact_sha256}")
    print(f"Metrics Summary  : {json.dumps(resp.model.evaluation_metrics_json, indent=2, default=str)}")
    print(f"Checkpoint Saved : {ckpt_path}")
    print("=" * 72)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Milestone 12 single-domain trainer")
    parser.add_argument("--domain", required=True, choices=list(DEFAULT_VERSION_TAGS.keys()))
    parser.add_argument("--version", default=None)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    vtag = args.version or DEFAULT_VERSION_TAGS[args.domain]

    async def _main():
        try:
            await run_domain(args.domain, vtag, args.seed)
        finally:
            await engine.dispose()

    asyncio.run(_main())
