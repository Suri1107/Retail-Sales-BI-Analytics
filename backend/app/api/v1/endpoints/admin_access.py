"""Milestone 20D — Root Admin & Delegated Admin Access Grant Endpoints."""

from __future__ import annotations

from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_active_user
from backend.app.core.database import get_db_session
from backend.app.core.security import TokenPayload
from backend.app.services.admin_access_service import (
    grant_admin_access,
    has_active_admin_access,
    is_root_admin,
    list_admin_grants,
    revoke_admin_access,
)

router = APIRouter()


class AdminAccessContext(BaseModel):
    user: TokenPayload
    access_type: str
    is_root: bool


async def require_admin_access_actor(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db_session),
) -> AdminAccessContext:
    """Requires ROOT_ADMIN_EMAIL or an active non-expired admin_access_grants row."""
    allowed, access_type, _grant = await has_active_admin_access(db, current_user.email)
    if not allowed or not access_type:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Active root or delegated admin access is required.",
        )
    return AdminAccessContext(
        user=current_user,
        access_type=access_type,
        is_root=is_root_admin(current_user.email),
    )


class AdminAccessMeResponse(BaseModel):
    email: str
    is_root_admin: bool
    access_type: str
    can_revoke_permanent: bool


class AdminGrantItem(BaseModel):
    grant_id: str
    email: str
    duration_tier: str
    granted_by_email: str
    granted_at: str
    expires_at: Optional[str] = None
    revoked_at: Optional[str] = None
    revoked_by_email: Optional[str] = None
    status: str
    effective_status: str
    notes: Optional[str] = None


class AdminGrantListResponse(BaseModel):
    items: List[AdminGrantItem] = Field(default_factory=list)
    total_count: int = 0


class CreateAdminGrantRequest(BaseModel):
    email: EmailStr
    duration_tier: Literal["1_WEEK", "4_WEEKS", "6_WEEKS", "PERMANENT"]
    notes: Optional[str] = Field(default=None, max_length=255)


@router.get("/me", response_model=AdminAccessMeResponse, summary="Current Admin Access Capabilities")
async def get_admin_access_me(
    ctx: AdminAccessContext = Depends(require_admin_access_actor),
):
    return AdminAccessMeResponse(
        email=ctx.user.email,
        is_root_admin=ctx.is_root,
        access_type=ctx.access_type,
        can_revoke_permanent=ctx.is_root,
    )


@router.get("/grants", response_model=AdminGrantListResponse, summary="List Delegated Admin Access Grants")
async def get_admin_grants(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    _ctx: AdminAccessContext = Depends(require_admin_access_actor),
    db: AsyncSession = Depends(get_db_session),
):
    rows = await list_admin_grants(db, status_filter=status_filter)
    items = [AdminGrantItem(**r) for r in rows]
    return AdminGrantListResponse(items=items, total_count=len(items))


@router.post("/grants", response_model=AdminGrantItem, status_code=status.HTTP_201_CREATED, summary="Grant Admin Access")
async def create_admin_grant(
    payload: CreateAdminGrantRequest,
    ctx: AdminAccessContext = Depends(require_admin_access_actor),
    db: AsyncSession = Depends(get_db_session),
):
    created = await grant_admin_access(
        db=db,
        actor_email=ctx.user.email,
        actor_user_id=ctx.user.sub,
        target_email=payload.email,
        duration_tier=payload.duration_tier,
        notes=payload.notes,
    )
    return AdminGrantItem(**created)


@router.post("/grants/{grant_id}/revoke", response_model=AdminGrantItem, summary="Revoke Delegated Admin Access")
async def revoke_admin_grant(
    grant_id: str,
    ctx: AdminAccessContext = Depends(require_admin_access_actor),
    db: AsyncSession = Depends(get_db_session),
):
    revoked = await revoke_admin_access(
        db=db,
        actor_email=ctx.user.email,
        actor_user_id=ctx.user.sub,
        grant_id=grant_id,
    )
    return AdminGrantItem(**revoked)
