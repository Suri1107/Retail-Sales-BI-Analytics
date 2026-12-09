"""System health, liveness, readiness, and connection-pool diagnostic endpoints."""

from typing import Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.cache import analytics_cache
from backend.app.core.config import settings
from backend.app.core.database import engine, get_db_session
from backend.app.services.ai_provider_service import AIProviderService

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    environment: str
    version: str
    database_status: str
    pool_metrics: Optional[Dict[str, int]] = None
    cache_metrics: Optional[Dict[str, int]] = None
    ai_provider_mode: Optional[str] = None


def _safe_pool_metrics() -> Dict[str, int]:
    try:
        pool = engine.pool
        return {
            "pool_size": int(getattr(pool, "size", lambda: 0)()),
            "checked_in": int(getattr(pool, "checkedin", lambda: 0)()),
            "checked_out": int(getattr(pool, "checkedout", lambda: 0)()),
            "overflow": int(getattr(pool, "overflow", lambda: 0)()),
        }
    except Exception:
        return {}


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
async def check_health(db: AsyncSession = Depends(get_db_session)):
    """Health check endpoint probing application status, MySQL pool, and cache metrics."""
    db_status = "unavailable"
    try:
        result = await db.execute(text("SELECT 1"))
        if result.scalar() == 1:
            db_status = "connected"
    except Exception:
        db_status = "error"

    ai_mode, _ = AIProviderService.resolve_provider()
    return HealthResponse(
        status="healthy" if db_status == "connected" else "degraded",
        environment=settings.ENVIRONMENT,
        version="1.0.0",
        database_status=db_status,
        pool_metrics=_safe_pool_metrics(),
        cache_metrics=analytics_cache.stats(),
        ai_provider_mode=ai_mode,
    )


@router.get("/health/live", status_code=status.HTTP_200_OK, summary="Container Liveness Probe")
async def check_liveness():
    """Fast process liveness probe for load balancers and Kubernetes/Docker."""
    return {"status": "alive", "environment": settings.ENVIRONMENT}


@router.get("/health/ready", status_code=status.HTTP_200_OK, summary="Fail-Closed Readiness Probe")
async def check_readiness(db: AsyncSession = Depends(get_db_session)):
    """Verifies active MySQL connectivity; returns HTTP 503 if database is unreachable."""
    try:
        result = await db.execute(text("SELECT 1"))
        if result.scalar() != 1:
            raise RuntimeError("Database probe returned unexpected scalar")
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Readiness check failed: database unreachable.",
        )

    return {
        "status": "ready",
        "database_status": "connected",
        "pool_metrics": _safe_pool_metrics(),
    }
