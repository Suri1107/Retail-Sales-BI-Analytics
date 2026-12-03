"""Authentication and user session endpoints."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import get_current_active_user
from backend.app.core.config import settings
from backend.app.core.database import get_db_session
from backend.app.core.security import (
    TokenPayload,
    create_access_token,
    verify_password,
)

router = APIRouter()


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    tenant_id: str
    user_id: str
    email: str
    role: str


class UserProfileResponse(BaseModel):
    user_id: str
    email: str
    tenant_id: str
    role: str


class DirectLoginRequest(BaseModel):
    email: EmailStr
    password: str
    tenant_id: Optional[str] = None


@router.post("/login", response_model=TokenResponse)
async def login_for_access_token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db_session),
):
    """
    OAuth2 compatible token login, getting an access token for future requests.
    Extracts user by email (username), validates Argon2id password hash, and issues signed JWT.
    """
    email = form_data.username.strip()
    password = form_data.password

    # Query user from app_users table
    try:
        query = text(
            """
            SELECT u.user_id, u.tenant_id, u.email, u.password_hash, u.full_name, u.user_role, u.is_active,
                   t.is_active AS tenant_is_active
            FROM app_users u
            JOIN app_tenants t ON t.tenant_id = u.tenant_id
            WHERE u.email = :email
            LIMIT 1
            """
        )
        result = await db.execute(query, {"email": email})
        user = result.mappings().first()
    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database authentication failure: {str(err)}",
        )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    if not user["tenant_is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant account is deactivated.",
        )

    if not verify_password(password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Issue JWT with server-side derived tenant context
    access_token = create_access_token(
        subject=user["user_id"],
        tenant_id=user["tenant_id"],
        role=user["user_role"],
        email=user["email"],
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        tenant_id=user["tenant_id"],
        user_id=user["user_id"],
        email=user["email"],
        role=user["user_role"],
    )


@router.get("/me", response_model=UserProfileResponse)
async def get_current_user_profile(
    current_user: TokenPayload = Depends(get_current_active_user),
):
    """Returns the authenticated user's profile and active tenant boundary."""
    return UserProfileResponse(
        user_id=current_user.sub,
        email=current_user.email,
        tenant_id=current_user.tenant_id,
        role=current_user.role,
    )
