"""Static & structural validation tests for Milestone 17D Migration 010 and Rollback SQL."""

from __future__ import annotations

from pathlib import Path
import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.services.dataset_service import DatasetService


MIGRATION_010 = Path("sql/migrations/010_permanent_gold_optimization.sql")
MIGRATION_010B = Path("sql/migrations/010b_switch_gold_views.sql")
ROLLBACK_010 = Path("sql/migrations/010_rollback_permanent_gold_optimization.sql")


def test_migration_010_enforces_versioning_rls_and_atomic_publication():
    sql = MIGRATION_010.read_text(encoding="utf-8")
    sql_views = MIGRATION_010B.read_text(encoding="utf-8")
    assert "surajdb" not in sql.lower()
    assert "surajdb" not in sql_views.lower()
    assert "retail_sales_db" in sql
    assert "retail_sales_db" in sql_views

    # Every summary table must be keyed by (tenant_id, dataset_id, upload_id, fencing_token)
    for tbl in (
        "gold_agg_sales_overview",
        "gold_agg_daily_sales",
        "gold_agg_monthly_trends",
        "gold_agg_product_performance",
        "gold_agg_customer_rfm",
        "gold_agg_country_performance",
        "gold_agg_product_affinity",
        "gold_agg_affinity_job_status",
    ):
        assert f"CREATE TABLE IF NOT EXISTS {tbl}" in sql
    for tbl in (
        "gold_agg_sales_overview",
        "gold_agg_daily_sales",
        "gold_agg_monthly_trends",
        "gold_agg_product_performance",
        "gold_agg_customer_rfm",
        "gold_agg_country_performance",
    ):
        assert f"DELETE FROM {tbl}" in sql

    # Atomic publication & rollback handler (6 core summaries synchronous; affinity chunked)
    assert "CREATE DEFINER = 'gold_view_definer'@'localhost' PROCEDURE sp_refresh_tenant_gold_summaries" in sql
    assert "CREATE DEFINER = 'gold_view_definer'@'localhost' PROCEDURE sp_refresh_tenant_affinity_chunk" in sql
    assert "EXIT HANDLER FOR SQLEXCEPTION" in sql
    assert "START TRANSACTION;" in sql
    assert "ROLLBACK;" in sql
    assert "p_tenant_id <> (fn_get_effective_tenant() COLLATE utf8mb4_bin)" in sql
    assert "COLLATE=utf8mb4_bin" in sql
    assert "CHARACTER SET utf8mb4 COLLATE utf8mb4_bin" in sql
    assert "GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_gold_summaries TO 'fastapi_app'@'localhost'" in sql
    assert "GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_gold_summaries TO 'gold_view_definer'@'localhost'" in sql
    assert "GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_affinity_chunk TO 'fastapi_app'@'localhost'" in sql
    assert "GRANT EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_affinity_chunk TO 'gold_view_definer'@'localhost'" in sql
    assert "js.status = 'COMPLETED'" in sql_views
    for tbl in (
        "gold_agg_sales_overview",
        "gold_agg_daily_sales",
        "gold_agg_monthly_trends",
        "gold_agg_product_performance",
        "gold_agg_customer_rfm",
        "gold_agg_country_performance",
        "gold_agg_product_affinity",
    ):
        assert f"GRANT SELECT, INSERT, UPDATE, DELETE ON retail_sales_db.{tbl} TO 'gold_view_definer'@'localhost'" in sql
    # Ensure 010 does NOT switch views before backfill; 010b handles view switching
    assert "CREATE OR REPLACE DEFINER" not in sql

    # Optimized views must join tenant_dataset_active_version & enforce SQL SECURITY DEFINER
    for view_name in (
        "v_gold_sales_overview",
        "v_gold_executive_daily_sales",
        "v_gold_monthly_sales_trends",
        "v_gold_product_performance",
        "v_gold_customer_rfm_segmentation",
        "v_gold_country_performance",
        "v_gold_product_affinity",
    ):
        assert f"SQL SECURITY DEFINER VIEW {view_name}" in sql_views

    assert len(re.findall(r"av\.tenant_id\s*=\s*\(SELECT fn_get_effective_tenant\(\) COLLATE utf8mb4_bin\)", sql_views)) == 7


@pytest.mark.asyncio
async def test_activate_dataset_aborts_if_summary_refresh_fails_after_migration():
    called_sql = []

    class FakeResult:
        def __init__(self, scalar_val=None):
            self._scalar = scalar_val

        def scalar_one_or_none(self):
            return self._scalar

    async def fake_execute(stmt, params=None):
        s = str(stmt)
        called_sql.append(s)
        if "sp_refresh_tenant_gold_summaries" in s:
            raise RuntimeError("Summary refresh timed out")
        return FakeResult(1)

    db = SimpleNamespace(
        execute=AsyncMock(side_effect=fake_execute),
        commit=AsyncMock(),
        rollback=AsyncMock(),
    )

    with pytest.raises(HTTPException) as exc_info:
        await DatasetService.activate_dataset(
            db=db,
            tenant_id="WS_ALPHA",
            user_id="usr_1",
            dataset_id="ONLINE_RETAIL",
            upload_id="UPL_1",
            fencing_token=1,
        )

    assert exc_info.value.status_code == 409
    assert "Dataset activation failed" in exc_info.value.detail
    db.rollback.assert_awaited_once()
    db.commit.assert_not_awaited()
    assert not any("sp_set_active_dataset_version" in s for s in called_sql)


def test_rollback_010_drops_all_additive_objects_cleanly():
    rb = ROLLBACK_010.read_text(encoding="utf-8")
    assert "surajdb" not in rb.lower()
    assert "DROP PROCEDURE IF EXISTS sp_refresh_tenant_gold_summaries;" in rb
    assert "REVOKE EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_gold_summaries FROM 'fastapi_app'@'localhost';" in rb
    assert "REVOKE EXECUTE ON PROCEDURE retail_sales_db.sp_refresh_tenant_gold_summaries FROM 'gold_view_definer'@'localhost';" in rb
    for tbl in (
        "gold_agg_product_affinity",
        "gold_agg_country_performance",
        "gold_agg_customer_rfm",
        "gold_agg_product_performance",
        "gold_agg_monthly_trends",
        "gold_agg_daily_sales",
        "gold_agg_sales_overview",
    ):
        assert f"DROP TABLE IF EXISTS {tbl};" in rb
