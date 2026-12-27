"""Milestone 20B — Telemetry ingestion endpoints."""

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_active_user
from backend.app.api.v1.endpoints.admin_user360 import invalidate_user360_overview_cache
from backend.app.core.database import get_db_session
from backend.app.core.security import TokenPayload
from backend.app.services.telemetry_service import upsert_tab_open

router = APIRouter()


class TabOpenRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    tab_key: str = Field(..., min_length=1, max_length=64)
    subtab_key: str = Field(default="", max_length=64)
    dwell_ms: int = Field(default=0, ge=0, le=86_400_000)


class TabOpenResponse(BaseModel):
    recorded: bool


@router.post(
    "/tab-open",
    response_model=TabOpenResponse,
    status_code=status.HTTP_200_OK,
    summary="Record Authenticated User Tab Open & Dwell Telemetry",
)
async def record_tab_open(
    payload: TabOpenRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Records or increments daily tab open count and dwell time for the active user."""
    ok = await upsert_tab_open(
        db=db,
        user_id=current_user.sub,
        tenant_id=current_user.tenant_id,
        tab_key=payload.tab_key,
        subtab_key=payload.subtab_key,
        dwell_ms=payload.dwell_ms,
    )
    if ok:
        try:
            await db.commit()
            invalidate_user360_overview_cache()
        except Exception:
            await db.rollback()
            ok = False
    return TabOpenResponse(recorded=ok)
