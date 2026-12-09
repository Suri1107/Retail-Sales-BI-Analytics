"""Milestone 15 — Production Readiness, Security, Caching, Health & Rate Limit Tests."""

import time
import httpx
import pytest
from sqlalchemy.exc import DBAPIError

from backend.app.core.cache import TenantTTLCache, analytics_cache, invalidate_tenant_caches
from backend.app.core.config import Settings
from backend.app.core.database import get_db_session
from backend.app.core.rate_limiter import SlidingWindowRateLimiter
from backend.app.main import app


def test_production_secret_validation_fails_closed():
    insecure = Settings(ENVIRONMENT="production")
    with pytest.raises(RuntimeError, match="Production configuration blocked"):
        insecure.validate_production_secrets()

    secure = Settings(
        ENVIRONMENT="production",
        JWT_SECRET_KEY="a" * 48,
        APP_INTERNAL_SECRET="b" * 32,
        MYSQL_PASSWORD="StrongRandomProductionPassword!99",
    )
    assert secure.validate_production_secrets() == []


def test_tenant_cache_isolation_and_invalidation():
    cache = TenantTTLCache(max_entries=10)
    cache.set("TENANT_A", "overview", "default", {"net_sales": 100.0})
    cache.set("TENANT_B", "overview", "default", {"net_sales": 999.0})

    assert cache.get("TENANT_A", "overview", "default") == {"net_sales": 100.0}
    assert cache.get("TENANT_B", "overview", "default") == {"net_sales": 999.0}

    cache.clear_tenant("TENANT_A")
    assert cache.get("TENANT_A", "overview", "default") is None
    assert cache.get("TENANT_B", "overview", "default") == {"net_sales": 999.0}

    analytics_cache.set("TENANT_Z", "daily", "k", [1, 2, 3])
    invalidate_tenant_caches("TENANT_Z")
    assert analytics_cache.get("TENANT_Z", "daily", "k") is None


def test_sliding_window_rate_limiter_blocks_and_resets():
    rl = SlidingWindowRateLimiter(max_attempts=3, window_seconds=60)
    key = "127.0.0.1:user@example.com"
    for _ in range(3):
        allowed, _ = rl.check_allowed(key)
        assert allowed is True
        rl.record_failure(key)

    allowed, retry_after = rl.check_allowed(key)
    assert allowed is False
    assert retry_after >= 1

    rl.reset(key)
    allowed_after, _ = rl.check_allowed(key)
    assert allowed_after is True


@pytest.mark.asyncio
async def test_security_headers_and_readiness_probe_fail_closed():
    class HealthyMockDB:
        async def execute(self, *args, **kwargs):
            class _R:
                def scalar(self):
                    return 1
            return _R()

    class BrokenMockDB:
        async def execute(self, *args, **kwargs):
            raise ConnectionError("MySQL down")

    app.dependency_overrides[get_db_session] = lambda: HealthyMockDB()
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver") as client:
            live = await client.get("/api/v1/health/live")
            assert live.status_code == 200
            assert live.headers.get("X-Content-Type-Options") == "nosniff"
            assert live.headers.get("X-Frame-Options") == "DENY"
            assert live.headers.get("X-Request-ID")

            ready = await client.get("/api/v1/health/ready")
            assert ready.status_code == 200
            assert ready.json()["status"] == "ready"

            app.dependency_overrides[get_db_session] = lambda: BrokenMockDB()
            degraded_ready = await client.get("/api/v1/health/ready")
            assert degraded_ready.status_code == 503
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_dbapi_tenant_security_error_codes_map_to_403():
    from fastapi import Request
    from backend.app.main import dbapi_exception_handler

    scope = {"type": "http", "method": "GET", "path": "/api/v1/test", "headers": []}
    req = Request(scope)
    req.state.request_id = "req-test-403"

    for sqlstate in ("45213", "20323", "20326", "45000"):
        exc = DBAPIError("SELECT 1", {}, Exception(f"({sqlstate}, 'Security Violation')"))
        resp = await dbapi_exception_handler(req, exc)
        assert resp.status_code == 403
