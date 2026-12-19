"""FastAPI main application entrypoint."""

from contextlib import asynccontextmanager
import time
import uuid
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

from backend.app.api.v1.router import api_router
from backend.app.core.config import settings
from backend.app.core.logging_config import app_logger
from backend.app.core.metrics import runtime_metrics


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown routines."""
    issues = settings.validate_production_secrets()
    if issues:
        app_logger.warning("Development secret warnings (%s): %s", settings.ENVIRONMENT, "; ".join(issues))
    app_logger.info("Starting %s in environment='%s'", settings.APP_NAME, settings.ENVIRONMENT)
    yield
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


@app.middleware("http")
async def security_and_observability_middleware(request: Request, call_next):
    """Attaches request IDs, latency logging, and HTTP security headers to all responses."""
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = request_id
    t0 = time.perf_counter()

    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    runtime_metrics.record(request.method, request.url.path, response.status_code, elapsed_ms, request_id)

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"

    app_logger.info("%s %s -> %s (%.2fms) req_id=%s", request.method, request.url.path, response.status_code, elapsed_ms, request_id)
    return response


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
