"""Controlled Model Verification & Activation Script for Milestone 12 Part A.

1. Verifies artifact existence, JSON SHA-256, and trusted .joblib SHA-256 for
   MDL_CUST_5906AFE772 (Customer Segmentation) and MDL_PROD_B372BF8302 (Product Recommendation).
2. Runs pre-activation inference smoke tests using the verified artifacts.
3. Activates MDL_CUST_5906AFE772 and MDL_PROD_B372BF8302, and restores MDL_FC_HEURISTIC_V1
   for SALES_FORECAST (preserving all historical ml_model_registry rows).
4. Runs post-activation MLService inference verification and prints active registry snapshot.
"""

import asyncio
import hashlib
import json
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
from backend.app.services.ml_service import MLService
from backend.app.services.ml_trainers.common import verify_and_load_pipeline


async def execute_part_a():
    tenant = "TENANT_DEFAULT"
    targets = ("MDL_CUST_5906AFE772", "MDL_PROD_B372BF8302")

    async with async_session_factory() as db:
        u = (
            await db.execute(
                text("SELECT user_id, user_role FROM app_users WHERE tenant_id = :t AND is_active = 1 LIMIT 1;"),
                {"t": tenant},
            )
        ).mappings().first()
        assert u is not None, "Active admin user required for audited activation."
        uid, urole = u["user_id"], u["user_role"]

        # Steps 1 & 2: Verify artifact files & SHA-256 checksums BEFORE activation
        rows = (
            await db.execute(
                text(
                    """
                    SELECT model_version_id, model_name, artifact_relative_path, artifact_sha256
                    FROM ml_model_registry
                    WHERE tenant_id = :t AND model_version_id IN ('MDL_CUST_5906AFE772', 'MDL_PROD_B372BF8302');
                    """
                ),
                {"t": tenant},
            )
        ).mappings().all()
        assert len(rows) == 2, f"Expected both candidate models in registry, found {len(rows)}"

        verified = {}
        for r in rows:
            mid = r["model_version_id"]
            json_path = (settings.MODEL_ARTIFACT_DIR / r["artifact_relative_path"]).resolve()
            assert json_path.exists(), f"Missing artifact JSON: {json_path}"
            raw_bytes = json_path.read_bytes()
            actual_sha = hashlib.sha256(raw_bytes).hexdigest().lower()
            assert actual_sha == str(r["artifact_sha256"]).lower(), f"JSON SHA-256 mismatch for {mid}"
            meta = json.loads(raw_bytes.decode("utf-8"))
            pipe = verify_and_load_pipeline(json_path, meta)
            assert pipe is not None, f"Failed to load trusted pipeline for {mid}"
            verified[mid] = (meta, pipe)
            print(f"[Verified SHA-256] {mid}: json={actual_sha[:16]}... | pipeline={meta['pipeline_sha256'][:16]}...")

        # Step 3: Pre-activation smoke test on loaded artifacts directly
        seg_meta, seg_pipe = verified["MDL_CUST_5906AFE772"]
        assert len(seg_pipe["centroids"]) == 5 and "scaler_pipe" in seg_pipe
        import numpy as np
        sample_vec = seg_pipe["scaler_pipe"].transform(np.array([[20.0, 200.0, 1.9, 7.6, 2.0, 0.0]]))
        pred_cluster = int(seg_pipe["cluster_model"].predict(sample_vec)[0])
        assert str(pred_cluster) in seg_pipe["cluster_label_map"]
        print(f"[Pre-Activate Smoke] MDL_CUST_5906AFE772 predicted tier={seg_pipe['cluster_label_map'][str(pred_cluster)]}")

        prod_meta, prod_pipe = verified["MDL_PROD_B372BF8302"]
        prod_nb = prod_pipe["top_neighbors"].get("22423", [])[:3]
        assert len(prod_nb) == 3, "Missing top neighbors for sample SKU 22423"
        print(f"[Pre-Activate Smoke] MDL_PROD_B372BF8302 SKU 22423 -> {[x['stock_code'] for x in prod_nb]}")

        # Steps 4, 5 & 6: Activate verified winners + restore MDL_FC_HEURISTIC_V1, preserving all history
        await db.execute(text("CALL sp_set_app_tenant_context(:t);"), {"t": tenant})
        try:
            a1 = await MLService.activate_model(db, tenant, uid, urole, "MDL_CUST_5906AFE772")
            a2 = await MLService.activate_model(db, tenant, uid, urole, "MDL_PROD_B372BF8302")
            a3 = await MLService.activate_model(db, tenant, uid, urole, "MDL_FC_HEURISTIC_V1")
            print(f"[Activated] {a1.model_name} -> {a1.model_version_id} (is_active={a1.is_active})")
            print(f"[Activated] {a2.model_name} -> {a2.model_version_id} (is_active={a2.is_active})")
            print(f"[Restored ] {a3.model_name} -> {a3.model_version_id} (is_active={a3.is_active}, is_heuristic={a3.is_heuristic})")

            # Post-activation end-to-end MLService inference verification
            seg_resp = await MLService.get_customer_segmentation(db, tenant, limit=15, user_id=uid, user_role=urole)
            rec_resp = await MLService.get_product_recommendations(db, tenant, stock_code="22423", top_n=5, user_id=uid, user_role=urole)
            fc_resp = await MLService.get_sales_forecast(db, tenant, horizon_days=7, user_id=uid, user_role=urole)

            assert seg_resp.model_version_id == "MDL_CUST_5906AFE772" and seg_resp.is_heuristic is False
            assert rec_resp.model_version_id == "MDL_PROD_B372BF8302" and rec_resp.is_heuristic is False
            assert fc_resp.model_version_id == "MDL_FC_HEURISTIC_V1" and fc_resp.is_heuristic is True

            print(f"[Post-Activate Inference] SEG={seg_resp.model_version_id} counts={seg_resp.summary.segment_counts}")
            print(f"[Post-Activate Inference] REC={rec_resp.model_version_id} top={[r.stock_code for r in rec_resp.recommendations]} basis={rec_resp.recommendations[0].recommendation_basis}")
            print(f"[Post-Activate Inference] FC ={fc_resp.model_version_id} heuristic={fc_resp.is_heuristic} points={len(fc_resp.forecast_points)}")

            reg_cnt = (await db.execute(text("SELECT COUNT(*) FROM ml_model_registry WHERE tenant_id = :t;"), {"t": tenant})).scalar()
            active_rows = (
                await db.execute(
                    text("SELECT model_name, model_version_id, version_tag, is_heuristic, is_active FROM ml_model_registry WHERE tenant_id = :t AND is_active = 1 ORDER BY model_name;"),
                    {"t": tenant},
                )
            ).mappings().all()
            print(f"[Registry Preserved] Total historical rows={reg_cnt} | Active per domain:")
            for ar in active_rows:
                print(f"  - {ar['model_name']}: {ar['model_version_id']} ({ar['version_tag']}, heuristic={bool(ar['is_heuristic'])})")
        finally:
            await db.execute(text("CALL sp_clear_app_tenant_context();"))


if __name__ == "__main__":
    async def _main():
        try:
            await execute_part_a()
        finally:
            await engine.dispose()

    asyncio.run(_main())
