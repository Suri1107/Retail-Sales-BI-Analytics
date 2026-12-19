"""Bounded tenant/dataset-version-aware TTL cache with singleflight request coalescing."""

import asyncio
import time
from typing import Any, Awaitable, Callable, Dict, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings


class TenantTTLCache:
    """Task-safe in-memory TTL cache keyed by (tenant_id, dataset_version, namespace, key)."""

    def __init__(self, max_entries: int = 512) -> None:
        self.max_entries = max_entries
        self._store: Dict[Tuple[str, str, str, str], Tuple[float, Any]] = {}
        self._tenant_versions: Dict[str, str] = {}
        self._inflight: Dict[Tuple[str, str, str, str], asyncio.Future] = {}

    def set_dataset_version(self, tenant_id: str, version_tag: str) -> None:
        prev = self._tenant_versions.get(tenant_id)
        if prev is not None and prev != version_tag:
            self.clear_tenant(tenant_id)
        self._tenant_versions[tenant_id] = version_tag

    def get_dataset_version(self, tenant_id: str) -> str:
        return self._tenant_versions.get(tenant_id, "v0")

    def get(self, tenant_id: str, namespace: str, key: str = "") -> Optional[Any]:
        ttl = float(settings.ANALYTICS_CACHE_TTL_SECONDS)
        if ttl <= 0:
            return None
        ver = self.get_dataset_version(tenant_id)
        full_key = (tenant_id, ver, namespace, key)
        entry = self._store.get(full_key)
        if not entry:
            return None
        expires_at, value = entry
        if time.monotonic() >= expires_at:
            self._store.pop(full_key, None)
            return None
        return value

    def set(self, tenant_id: str, namespace: str, key: str, value: Any) -> None:
        ttl = float(settings.ANALYTICS_CACHE_TTL_SECONDS)
        if ttl <= 0:
            return
        if len(self._store) >= self.max_entries:
            oldest = next(iter(self._store))
            self._store.pop(oldest, None)
        ver = self.get_dataset_version(tenant_id)
        self._store[(tenant_id, ver, namespace, key)] = (time.monotonic() + ttl, value)

    async def get_or_compute(
        self,
        tenant_id: str,
        namespace: str,
        key: str,
        factory: Callable[[], Awaitable[Any]],
    ) -> Any:
        """Returns cached value or coalesces concurrent misses onto one async DB execution."""
        cached = self.get(tenant_id, namespace, key)
        if cached is not None:
            return cached

        ver = self.get_dataset_version(tenant_id)
        full_key = (tenant_id, ver, namespace, key)
        existing_fut = self._inflight.get(full_key)
        if existing_fut is not None and not existing_fut.done():
            return await asyncio.shield(existing_fut)

        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        self._inflight[full_key] = fut
        try:
            value = await factory()
            self.set(tenant_id, namespace, key, value)
            if not fut.done():
                fut.set_result(value)
            return value
        except Exception as exc:
            if not fut.done():
                fut.set_exception(exc)
            raise
        finally:
            self._inflight.pop(full_key, None)

    def clear_tenant(self, tenant_id: str) -> None:
        for k in [k for k in self._store if k[0] == tenant_id]:
            self._store.pop(k, None)

    def clear_all(self) -> None:
        self._store.clear()
        self._tenant_versions.clear()

    def stats(self) -> Dict[str, int]:
        now = time.monotonic()
        active = sum(1 for exp, _ in self._store.values() if exp > now)
        return {"active_entries": active, "max_entries": self.max_entries}


analytics_cache = TenantTTLCache(max_entries=512)


def is_cacheable_db_session(db: Any) -> bool:
    """Only cache on live SQLAlchemy AsyncSession instances (never test mocks)."""
    return isinstance(db, AsyncSession)


def invalidate_tenant_caches(tenant_id: Optional[str] = None) -> None:
    """Clears analytics & agent snapshot caches (e.g., on dataset version activation)."""
    if tenant_id:
        analytics_cache.clear_tenant(tenant_id)
    else:
        analytics_cache.clear_all()
    try:
        from backend.app.services.agent_service import clear_agent_snapshot_cache
        clear_agent_snapshot_cache(tenant_id)
    except Exception:
        pass
