"""FastAPI dependencies: JWT authentication, tenant isolation, and connection hygiene."""

from typing import AsyncGenerator, Callable, List
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.core.database import async_session_factory
from backend.app.core.security import TokenPayload, decode_access_token

# OAuth2 password bearer scheme pointing to login endpoint
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/auth/login"
)


async def get_current_token_payload(
    token: str = Depends(oauth2_scheme),
) -> TokenPayload:
    """
    Validates the bearer token and extracts cryptographically verified user claims.
    Rejects expired tokens or invalid signatures with HTTP 401.
    """
    try:
        payload = decode_access_token(token)
        return payload
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(err),
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_active_user(
    token_payload: TokenPayload = Depends(get_current_token_payload),
) -> TokenPayload:
    """
    Guarantees that the caller has a valid, authenticated user payload.
    Ensures tenant_id claim is non-empty.
    """
    if not token_payload.tenant_id or not token_payload.tenant_id.strip():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Token does not contain a valid tenant boundary claim.",
        )
    return token_payload


def require_roles(allowed_roles: List[str]) -> Callable[[TokenPayload], TokenPayload]:
    """Factory creating role-based access control (RBAC) guard dependencies."""
    async def role_checker(
        current_user: TokenPayload = Depends(get_current_active_user),
    ) -> TokenPayload:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: User role '{current_user.role}' is unauthorized for this endpoint. Required: {allowed_roles}",
            )
        return current_user

    return role_checker


def require_workspace_owner_or_roles(allowed_roles: List[str]) -> Callable[[TokenPayload], TokenPayload]:
    """Allows specified global/tenant roles OR an OPERATOR inside their own private WS_* workspace."""
    async def workspace_checker(
        current_user: TokenPayload = Depends(get_current_active_user),
    ) -> TokenPayload:
        is_private_owner = (
            current_user.role == "OPERATOR"
            and bool(current_user.tenant_id)
            and current_user.tenant_id.startswith("WS_")
        )
        if current_user.role not in allowed_roles and not is_private_owner:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: User role '{current_user.role}' is unauthorized for this endpoint.",
            )
        return current_user

    return workspace_checker


async def require_platform_owner(
    current_user: TokenPayload = Depends(get_current_active_user),
) -> TokenPayload:
    """Restricts private administration endpoints exclusively to the platform owner."""
    if current_user.role != "ADMIN" or current_user.tenant_id != "TENANT_DEFAULT":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Platform owner administrator privileges required.",
        )
    if settings.PLATFORM_OWNER_EMAILS:
        allowed = {e.lower() for e in settings.PLATFORM_OWNER_EMAILS}
        if current_user.email.lower() not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Account is not authorized as platform owner.",
            )
    if settings.ADMIN_MFA_REQUIRED and not current_user.mfa_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Multi-factor authentication (MFA) verification required for platform owner access.",
        )
    return current_user


async def get_tenant_db_session(
    current_user: TokenPayload = Depends(get_current_active_user),
) -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI session dependency guaranteeing connection context hygiene (Resolving NEW-02):
    1. Checks out an asynchronous connection from the pool.
    2. Executes `CALL sp_set_app_tenant_context(:tenant_id)` to bind `@app_verified_tenant_id`.
    3. Yields the session to the API endpoint.
    4. In a `finally:` block, executes `CALL sp_clear_app_tenant_context()` to reset `@app_verified_tenant_id = NULL`
       before releasing the connection back to the shared pool.
    """
    async with async_session_factory() as session:
        try:
            # Set verified tenant boundary on checkout from authenticated user claim
            await session.execute(
                text("CALL sp_set_app_tenant_context(:tenant_id)"),
                {"tenant_id": current_user.tenant_id},
            )
            yield session
        finally:
            # Mandatory hygiene reset before returning connection to pool
            try:
                await session.execute(text("CALL sp_clear_app_tenant_context()"))
                await session.commit()
            except Exception:
                # If transaction failed or connection dropped, rollback safely
                await session.rollback()
            await session.close()
