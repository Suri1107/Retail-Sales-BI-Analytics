"""Bounded tenant-isolated in-memory TTL cache for expensive Gold view reads."""

import time
from typing import Any, Dict, Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings


class TenantTTLCache:
    """Thread/task-safe in-memory TTL cache keyed strictly by (tenant_id, namespace, key)."""

    def __init__(self, max_entries: int = 256) -> None:
        self.max_entries = max_entries
        self._store: Dict[Tuple[str, str, str], Tuple[float, Any]] = {}

    def get(self, tenant_id: str, namespace: str, key: str = "") -> Optional[Any]:
        ttl = float(settings.ANALYTICS_CACHE_TTL_SECONDS)
        if ttl <= 0:
            return None
        full_key = (tenant_id, namespace, key)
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
            # Evict oldest entry cleanly without unbounded memory growth
            oldest = next(iter(self._store))
            self._store.pop(oldest, None)
        self._store[(tenant_id, namespace, key)] = (time.monotonic() + ttl, value)

    def clear_tenant(self, tenant_id: str) -> None:
        for k in [k for k in self._store if k[0] == tenant_id]:
            self._store.pop(k, None)

    def clear_all(self) -> None:
        self._store.clear()

    def stats(self) -> Dict[str, int]:
        now = time.monotonic()
        active = sum(1 for exp, _ in self._store.values() if exp > now)
        return {"active_entries": active, "max_entries": self.max_entries}


analytics_cache = TenantTTLCache(max_entries=256)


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
