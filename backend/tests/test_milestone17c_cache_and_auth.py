"""Unit tests for Milestone 17C: dataset-version-aware caching and singleflight coalescing."""

from __future__ import annotations

import asyncio
import pytest

from backend.app.core.cache import TenantTTLCache


@pytest.mark.asyncio
async def test_tenant_cache_dataset_version_invalidation_and_singleflight():
    cache = TenantTTLCache(max_entries=16)
    cache.set_dataset_version("TENANT_DEFAULT", "UPL_1#1")

    call_count = 0

    async def expensive_query():
        nonlocal call_count
        call_count += 1
        await asyncio.sleep(0.05)
        return {"net_sales": 1234.56, "calls": call_count}

    # Concurrent calls share ONE underlying DB computation (singleflight)
    r1, r2, r3 = await asyncio.gather(
        cache.get_or_compute("TENANT_DEFAULT", "overview", "default", expensive_query),
        cache.get_or_compute("TENANT_DEFAULT", "overview", "default", expensive_query),
        cache.get_or_compute("TENANT_DEFAULT", "overview", "default", expensive_query),
    )
    assert call_count == 1
    assert r1 == r2 == r3

    # Warm hit returns immediately without calling factory
    warm = await cache.get_or_compute("TENANT_DEFAULT", "overview", "default", expensive_query)
    assert call_count == 1
    assert warm["net_sales"] == 1234.56

    # Dataset activation updates version -> automatically invalidates old cache entries
    cache.set_dataset_version("TENANT_DEFAULT", "UPL_2#2")
    assert cache.get("TENANT_DEFAULT", "overview", "default") is None
