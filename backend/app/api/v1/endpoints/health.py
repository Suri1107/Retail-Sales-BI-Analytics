"""System health check and diagnostic endpoints."""

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.core.database import get_db_session

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    environment: str
    version: str
    database_status: str


@router.get("/health", response_model=HealthResponse, status_code=status.HTTP_200_OK)
async def check_health(db: AsyncSession = Depends(get_db_session)):
    """Health check endpoint probing application status and database connectivity."""
    db_status = "unavailable"
    try:
        result = await db.execute(text("SELECT 1"))
        if result.scalar() == 1:
            db_status = "connected"
    except Exception as err:
        db_status = f"error: {str(err)}"

    return HealthResponse(
        status="healthy" if db_status == "connected" else "degraded",
        environment=settings.ENVIRONMENT,
        version="1.0.0",
        database_status=db_status,
    )
