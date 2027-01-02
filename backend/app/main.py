"""FastAPI main application entrypoint."""

import asyncio
from contextlib import asynccontextmanager
import time
import uuid
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

from backend.app.api.v1.router import api_router
from backend.app.core.config import settings
from backend.app.core.logging_config import app_logger
from backend.app.core.metrics import runtime_metrics


async def _prewarm_default_tenant_caches() -> None:
    """Non-blocking startup warm-up for TENANT_DEFAULT Gold caches so post-login KPIs load instantaneously."""
    await asyncio.sleep(0.5)
    try:
        from sqlalchemy import text
        from backend.app.core.database import async_session_factory
        from backend.app.core.security import TokenPayload
        from backend.app.api.v1.endpoints.analytics import (
            get_cancellations_analysis,
            get_country_performance,
            get_customer_rfm,
            get_data_quality_exceptions,
            get_data_quality_metrics,
            get_product_performance,
            get_sales_overview,
        )
        from backend.app.services.agent_service import AgentService
        from backend.app.services.appsmith_admin_service import AppsmithAdminService
        from backend.app.services.ml_service import MLService

        warm_user = TokenPayload(
            sub="system_prewarm",
            email="system@retailbi.internal",
            tenant_id="TENANT_DEFAULT",
            role="ADMIN",
            iat=0,
            exp=9999999999,
        )

        sem = asyncio.Semaphore(2)

        async def _warm_call(coro_fn):
            async with sem:
                try:
                    async with async_session_factory() as s:
                        await s.execute(text("CALL sp_set_app_tenant_context('TENANT_DEFAULT');"))
                        try:
                            return await coro_fn(s)
                        finally:
                            try:
                                await s.execute(text("CALL sp_clear_app_tenant_context();"))
                                await s.commit()
                            except Exception:
                                await s.rollback()
                except Exception as exc:
                    app_logger.warning("Startup cache prewarm step failed: %s: %s", type(exc).__name__, exc)
                    return None

        await _warm_call(lambda s: get_sales_overview(current_user=warm_user, db=s))
        await asyncio.gather(
            _warm_call(lambda s: get_product_performance(limit=5, offset=0, sort_by="net_revenue", current_user=warm_user, db=s)),
            _warm_call(lambda s: get_customer_rfm(limit=50, offset=0, repeat_only=False, current_user=warm_user, db=s)),
            _warm_call(lambda s: get_country_performance(current_user=warm_user, db=s)),
            _warm_call(lambda s: get_cancellations_analysis(current_user=warm_user, db=s)),
            _warm_call(lambda s: get_data_quality_metrics(current_user=warm_user, db=s)),
            _warm_call(lambda s: get_data_quality_exceptions(limit=50, current_user=warm_user, db=s)),
        )
        await asyncio.gather(
            _warm_call(lambda s: MLService.get_sales_forecast(s, "TENANT_DEFAULT", horizon_days=30)),
            _warm_call(lambda s: MLService.get_customer_segmentation(s, "TENANT_DEFAULT", limit=50)),
            _warm_call(lambda s: MLService.get_product_recommendations(s, "TENANT_DEFAULT", stock_code="22423", top_n=6)),
            _warm_call(lambda s: AgentService.detect_anomalies(s, "TENANT_DEFAULT", log_audit=False)),
            _warm_call(lambda s: AgentService.generate_recommendations(s, "TENANT_DEFAULT", log_audit=False)),
        )
        await _warm_call(lambda s: AppsmithAdminService.get_analytics_snapshot(s, "TENANT_DEFAULT"))
        app_logger.info("Background Gold cache prewarm completed for TENANT_DEFAULT.")
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        app_logger.warning("Startup cache prewarm skipped: %s", type(exc).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown routines."""
    issues = settings.validate_production_secrets()
    if issues:
        app_logger.warning("Development secret warnings (%s): %s", settings.ENVIRONMENT, "; ".join(issues))
    app_logger.info("Starting %s in environment='%s'", settings.APP_NAME, settings.ENVIRONMENT)
    prewarm_task = asyncio.create_task(_prewarm_default_tenant_caches())
    yield
    prewarm_task.cancel()
    # Shutdown: connection pool & caches cleanup
    from backend.app.core.database import engine
    await engine.dispose()
    app_logger.info("Disposed database connection pool cleanly.")


_docs_enabled = settings.ENABLE_DOCS and settings.ENVIRONMENT.strip().lower() != "production"

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Multi-tenant Retail Sales BI Analytics API with Medallion Architecture",
    openapi_url=f"{settings.API_V1_STR}/openapi.json" if _docs_enabled else None,
    docs_url=f"{settings.API_V1_STR}/docs" if _docs_enabled else None,
    redoc_url=f"{settings.API_V1_STR}/redoc" if _docs_enabled else None,
    lifespan=lifespan,
)


async def _persist_hourly_metric(method: str, path: str, status_code: int, elapsed_ms: float) -> None:
    try:
        from backend.app.core.database import async_session_factory
        from backend.app.services.admin_ops_service import create_alert, record_api_metric_hourly

        async with async_session_factory() as s:
            ok = await record_api_metric_hourly(s, method, path, status_code, elapsed_ms)
            if status_code >= 500:
                await create_alert(
                    db=s,
                    severity="CRITICAL",
                    category="PERFORMANCE",
                    title=f"HTTP {status_code} Server Error",
                    message=f"{method} {path} returned {status_code} in {elapsed_ms:.1f}ms.",
                )
            elif ok:
                await s.commit()
    except Exception:
        pass


@app.middleware("http")
async def security_and_observability_middleware(request: Request, call_next):
    """Attaches request IDs, latency logging, and HTTP security headers to all responses."""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = request_id
    t0 = time.perf_counter()

    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    path = request.url.path
    runtime_metrics.record(request.method, path, response.status_code, elapsed_ms, request_id)
    try:
        from backend.app.services.sensor_service import record_ring_buffer_metric

        record_ring_buffer_metric(request.method, path, response.status_code, elapsed_ms)
    except Exception:
        pass

    if not (
        path.startswith(f"{settings.API_V1_STR}/health")
        or path in ("/", "/favicon.ico", f"{settings.API_V1_STR}/docs", f"{settings.API_V1_STR}/redoc", f"{settings.API_V1_STR}/openapi.json")
    ):
        route_obj = request.scope.get("route")
        route_pattern = getattr(route_obj, "path", path)
        asyncio.create_task(_persist_hourly_metric(request.method, route_pattern, response.status_code, elapsed_ms))

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if path.startswith(f"{settings.API_V1_STR}/auth") or path.startswith(f"{settings.API_V1_STR}/admin"):
        response.headers["Cache-Control"] = "no-store, private"

    app_logger.info("%s %s -> %s (%.2fms) req_id=%s", request.method, path, response.status_code, elapsed_ms, request_id)
    return response


# Configure GZip HTTP response compression (~70-85% reduction on JSON payloads)
app.add_middleware(GZipMiddleware, minimum_size=500)

# Configure Cross-Origin Resource Sharing (CORS)
if settings.BACKEND_CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin) for origin in settings.BACKEND_CORS_ORIGINS],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Tenant-ID", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )

# Mount API v1 router
app.include_router(api_router, prefix=settings.API_V1_STR)


@app.exception_handler(DBAPIError)
async def dbapi_exception_handler(request: Request, exc: DBAPIError):
    orig = getattr(exc, "orig", None)
    err_msg = str(orig) if orig else str(exc)
    req_id = getattr(request.state, "request_id", None)
    if any(code in err_msg for code in ("45201", "45100", "45210", "45213", "45000", "20323", "20326")):
        app_logger.warning("Tenant security enforcement triggered req_id=%s path=%s", req_id, request.url.path)
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"detail": "Tenant isolation or fencing token violation.", "code": "TENANT_SECURITY_ERROR", "request_id": req_id},
        )
    app_logger.error("Database operation error req_id=%s path=%s: %s", req_id, request.url.path, type(exc).__name__)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Database operation encountered an error.", "code": "DATABASE_ERROR", "request_id": req_id},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    req_id = getattr(request.state, "request_id", None)
    app_logger.error("Unhandled exception req_id=%s path=%s: %s", req_id, request.url.path, type(exc).__name__)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error.", "code": "INTERNAL_ERROR", "request_id": req_id},
    )


@app.get("/", tags=["Root"])
async def root():
    """Root endpoint returning platform identity and documentation links."""
    return JSONResponse(
        content={
            "app_name": settings.APP_NAME,
            "version": "1.0.0",
            "environment": settings.ENVIRONMENT,
            "documentation": f"{settings.API_V1_STR}/docs",
            "health_check": f"{settings.API_V1_STR}/health",
        }
    )
