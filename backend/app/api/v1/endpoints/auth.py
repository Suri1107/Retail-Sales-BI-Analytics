"""Authentication, User Management, Login History, Activity Audit, Preferences & Tenant Settings."""

import json
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import (
    get_current_active_user,
    get_tenant_db_session,
    require_roles,
    require_workspace_owner_or_roles,
)
from backend.app.core.config import settings
from backend.app.core.database import get_db_session
from backend.app.core.rate_limiter import SlidingWindowRateLimiter
from backend.app.core.security import (
    TokenPayload,
    create_access_token,
    hash_password,
    validate_password_strength,
    verify_password,
    verify_totp_code,
)
from backend.app.schemas.persistence import (
    ActivityLogItem,
    ActivityLogResponse,
    LoginHistoryItem,
    LoginHistoryResponse,
    PublicSignupRequest,
    TenantDirectoryItem,
    TenantDirectoryResponse,
    TenantSettingsRequest,
    TenantSettingsResponse,
    UserListResponse,
    UserPreferencesRequest,
    UserPreferencesResponse,
    UserRegisterRequest,
    UserRoleUpdateRequest,
    UserSummaryItem,
)
from backend.app.services.audit_service import (
    parse_json_field,
    record_activity,
    record_login_event,
)
from backend.app.services.admin_access_service import has_active_admin_access, is_root_admin
from backend.app.services.telemetry_service import record_sign_in, record_sign_out

router = APIRouter()

PRIVILEGED_ROLES = ("ADMIN", "TENANT_ADMIN", "AUDITOR")
login_rate_limiter = SlidingWindowRateLimiter(
    max_attempts=settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS,
    window_seconds=settings.AUTH_RATE_LIMIT_WINDOW_SECONDS,
)
signup_rate_limiter = SlidingWindowRateLimiter(
    max_attempts=settings.AUTH_RATE_LIMIT_MAX_ATTEMPTS,
    window_seconds=settings.AUTH_RATE_LIMIT_WINDOW_SECONDS,
)
SELF_SIGNUP_DEFAULT_ROLE = "ANALYST"
WORKSPACE_OWNER_ROLE = "OPERATOR"
PRIVATE_WORKSPACE_PREFIX = "WS_"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    tenant_id: str
    user_id: str
    email: str
    role: str
    is_platform_owner: bool = False
    mfa_verified: bool = False


class UserProfileResponse(BaseModel):
    user_id: str
    email: str
    tenant_id: str
    role: str
    is_platform_owner: bool = False
    mfa_verified: bool = False


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str
    mfa_code: Optional[str] = None


class AdminMFAStatusResponse(BaseModel):
    mfa_required: bool
    mfa_configured: bool


class DirectLoginRequest(BaseModel):
    email: EmailStr
    password: str
    tenant_id: Optional[str] = None


TENANT_REGION_LABELS = {
    "TENANT_DEFAULT": "Global",
    "TENANT_APAC": "Asia-Pacific",
    "TENANT_EUR": "Europe",
    "TENANT_US": "North America",
    "TENANT_SA": "South America",
    "TENANT_MEA": "Middle East & Africa",
}


@router.get(
    "/tenants",
    response_model=TenantDirectoryResponse,
    summary="List Active Registered Tenants",
)
async def list_active_tenants(
    db: AsyncSession = Depends(get_db_session),
):
    """Returns active tenants directly from app_tenants so client selectors match DB records."""
    res = await db.execute(
        text(
            """
            SELECT t.tenant_id, t.tenant_name, t.is_active, s.settings_json
            FROM app_tenants t
            LEFT JOIN app_tenant_settings s ON s.tenant_id = t.tenant_id
            WHERE t.is_active = TRUE
              AND t.tenant_id NOT LIKE 'WS\\_%'
            ORDER BY CASE WHEN t.tenant_id = 'TENANT_DEFAULT' THEN 0 ELSE 1 END, t.tenant_id ASC;
            """
        )
    )
    rows = res.mappings().all()
    items = []
    for r in rows:
        meta = parse_json_field(r.get("settings_json"), {})
        region = meta.get("region") if isinstance(meta, dict) else None
        if not region:
            region = TENANT_REGION_LABELS.get(r["tenant_id"], "Regional")
        items.append(
            TenantDirectoryItem(
                tenant_id=r["tenant_id"],
                tenant_name=r["tenant_name"],
                region=region,
                is_active=bool(r["is_active"]),
            )
        )
    return TenantDirectoryResponse(items=items, total_count=len(items))


@router.post("/login", response_model=TokenResponse)
async def login_for_access_token(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    expected_role: Optional[str] = Form(default=None),
    db: AsyncSession = Depends(get_db_session),
):
    """
    OAuth2 compatible token login, validating Argon2id hash, updating last_login_at,
    persisting login history & audit log, and issuing signed HS256 JWT.
    """
    email = form_data.username.strip()
    password = form_data.password
    ip_addr = request.client.host if request and request.client else "unknown"
    user_agent = request.headers.get("user-agent") if request else None
    rl_key = f"{ip_addr}:{email.lower()}"

    allowed, retry_after = login_rate_limiter.check_allowed(rl_key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )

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
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication database is temporarily unavailable.",
        )

    if not user:
        login_rate_limiter.record_failure(rl_key)
        try:
            from backend.app.services.admin_ops_service import create_alert

            await create_alert(
                db=db,
                severity="WARNING",
                category="SECURITY",
                title="Failed Login Attempt (Unknown Email)",
                message=f"Failed login attempt for unknown email '{email}' from {ip_addr}.",
            )
        except Exception:
            pass
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user["is_active"]:
        try:
            await record_login_event(
                db, user["tenant_id"], email, "ACCOUNT_DISABLED",
                user_id=user["user_id"], failure_reason="User account deactivated",
                ip_address=ip_addr, user_agent=user_agent,
            )
            await db.commit()
        except Exception:
            await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is deactivated.",
        )

    if not user["tenant_is_active"]:
        try:
            await record_login_event(
                db, user["tenant_id"], email, "TENANT_DISABLED",
                user_id=user["user_id"], failure_reason="Tenant account deactivated",
                ip_address=ip_addr, user_agent=user_agent,
            )
            await db.commit()
        except Exception:
            await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant account is deactivated.",
        )

    if not verify_password(password, user["password_hash"]):
        login_rate_limiter.record_failure(rl_key)
        try:
            from backend.app.services.admin_ops_service import create_alert

            await record_login_event(
                db, user["tenant_id"], email, "FAILED_CREDENTIALS",
                user_id=user["user_id"], failure_reason="Invalid password",
                ip_address=ip_addr, user_agent=user_agent,
            )
            await create_alert(
                db=db,
                severity="WARNING",
                category="SECURITY",
                title="Failed Login Attempt",
                message=f"Invalid password login attempt for {email} from {ip_addr}.",
                user_id=user["user_id"],
                tenant_id=user["tenant_id"],
            )
            await db.commit()
        except Exception:
            await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    login_rate_limiter.reset(rl_key)

    if expected_role:
        expected_upper = expected_role.strip().upper()
        actual_upper = str(user["user_role"] or "").strip().upper()
        if expected_upper in ("ADMIN", "OPERATOR", "ANALYST", "AUDITOR") and actual_upper != expected_upper:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This account is registered as {actual_upper}, not {expected_upper}. Please use the {actual_upper} sign-in portal.",
            )

    # Persist successful login timestamp, login history, activity log, and session telemetry
    session_id: Optional[str] = None
    try:
        await db.execute(
            text("UPDATE app_users SET last_login_at = NOW(6) WHERE user_id = :user_id;"),
            {"user_id": user["user_id"]},
        )
        await record_login_event(
            db, user["tenant_id"], user["email"], "SUCCESS",
            user_id=user["user_id"], ip_address=ip_addr, user_agent=user_agent,
        )
        await record_activity(
            db, user["tenant_id"], user["user_id"], user["user_role"],
            action_type="LOGIN", resource_type="AUTH_SESSION", resource_id=user["user_id"],
            details={"email": user["email"]}, ip_address=ip_addr,
        )
        session_id = await record_sign_in(
            db, user["user_id"], user["tenant_id"],
            ip_address=ip_addr, user_agent=user_agent,
        )
        await db.commit()
    except Exception:
        await db.rollback()

    access_token = create_access_token(
        subject=user["user_id"],
        tenant_id=user["tenant_id"],
        role=user["user_role"],
        email=user["email"],
        sid=session_id,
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


@router.get("/admin/mfa-status", response_model=AdminMFAStatusResponse, summary="Check whether Admin MFA is configured/required")
async def get_admin_mfa_status():
    return AdminMFAStatusResponse(
        mfa_required=bool(settings.ADMIN_MFA_REQUIRED or settings.ADMIN_MFA_SECRET),
        mfa_configured=bool(settings.ADMIN_MFA_SECRET),
    )


@router.post("/admin/login", response_model=TokenResponse, summary="Dedicated Platform Owner Admin Portal Log In with MFA")
async def login_platform_admin(
    request: Request,
    payload: AdminLoginRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """Authenticates strictly PLATFORM_OWNER (TENANT_DEFAULT ADMIN) with optional/enforced TOTP MFA."""
    email = payload.email.strip()
    ip_addr = request.client.host if request and request.client else "unknown"
    user_agent = request.headers.get("user-agent") if request else None
    rl_key = f"admin:{ip_addr}:{email.lower()}"

    allowed, retry_after = login_rate_limiter.check_allowed(rl_key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed admin login attempts. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )

    res = await db.execute(
        text(
            """
            SELECT u.user_id, u.tenant_id, u.email, u.password_hash, u.user_role, u.is_active,
                   t.is_active AS tenant_is_active
            FROM app_users u
            JOIN app_tenants t ON t.tenant_id = u.tenant_id
            WHERE LOWER(u.email) = LOWER(:email)
            LIMIT 1;
            """
        ),
        {"email": email},
    )
    user = res.mappings().first()
    if not user or not verify_password(payload.password, user["password_hash"]):
        login_rate_limiter.record_failure(rl_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator credentials.",
        )

    if not user["is_active"] or not user["tenant_is_active"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator account or tenant is inactive.")

    has_delegated_access = False
    try:
        has_delegated_access, _acc_type, _grant = await has_active_admin_access(db, user["email"])
    except Exception:
        has_delegated_access = is_root_admin(user["email"])

    is_legacy_platform_owner = user["user_role"] == "ADMIN" and user["tenant_id"] == "TENANT_DEFAULT"
    if not has_delegated_access and not is_legacy_platform_owner:
        login_rate_limiter.record_failure(rl_key)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Only the Platform Owner or an authorized Admin may sign in to the Admin Portal.",
        )

    if settings.PLATFORM_OWNER_EMAILS and not has_delegated_access:
        allowed_emails = {e.lower() for e in settings.PLATFORM_OWNER_EMAILS}
        if user["email"].lower() not in allowed_emails:
            login_rate_limiter.record_failure(rl_key)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Account is not listed as an authorized Platform Owner.",
            )

    mfa_verified = False
    if settings.ADMIN_MFA_SECRET:
        if not payload.mfa_code or not verify_totp_code(settings.ADMIN_MFA_SECRET, payload.mfa_code):
            login_rate_limiter.record_failure(rl_key)
            try:
                await record_login_event(
                    db, user["tenant_id"], user["email"], "MFA_FAILED",
                    user_id=user["user_id"], failure_reason="Invalid or missing TOTP MFA code",
                    ip_address=ip_addr, user_agent=user_agent,
                )
                await db.commit()
            except Exception:
                await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Valid 6-digit MFA verification code is required.",
            )
        mfa_verified = True
    elif settings.ADMIN_MFA_REQUIRED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin MFA is required by policy but ADMIN_MFA_SECRET is not configured.",
        )

    login_rate_limiter.reset(rl_key)

    if expected_role:
        expected_upper = expected_role.strip().upper()
        actual_upper = str(user["user_role"] or "").strip().upper()
        if expected_upper in ("ADMIN", "OPERATOR", "ANALYST", "AUDITOR") and actual_upper != expected_upper:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This account is registered as {actual_upper}, not {expected_upper}. Please use the {actual_upper} sign-in portal.",
            )
    admin_sid: Optional[str] = None
    try:
        await db.execute(
            text("UPDATE app_users SET last_login_at = CURRENT_TIMESTAMP(6) WHERE user_id = :user_id;"),
            {"user_id": user["user_id"]},
        )
        await record_login_event(
            db, user["tenant_id"], user["email"], "SUCCESS",
            user_id=user["user_id"], ip_address=ip_addr, user_agent=user_agent,
        )
        await record_activity(
            db, user["tenant_id"], user["user_id"], "PLATFORM_OWNER",
            action_type="ADMIN_PORTAL_LOGIN", resource_type="ADMIN_SESSION", resource_id=user["user_id"],
            details={"mfa_verified": mfa_verified},
            ip_address=ip_addr if ip_addr != "unknown" else None,
        )
        admin_sid = await record_sign_in(
            db, user["user_id"], user["tenant_id"],
            ip_address=ip_addr, user_agent=user_agent,
        )
        await db.commit()
    except Exception:
        await db.rollback()

    access_token = create_access_token(
        subject=user["user_id"],
        tenant_id=user["tenant_id"],
        role=user["user_role"],
        email=user["email"],
        is_platform_owner=True,
        mfa_verified=mfa_verified,
        sid=admin_sid,
    )

    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in_seconds=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        tenant_id=user["tenant_id"],
        user_id=user["user_id"],
        email=user["email"],
        role=user["user_role"],
        is_platform_owner=True,
        mfa_verified=mfa_verified,
    )


@router.post("/logout", status_code=status.HTTP_200_OK, summary="Record User Sign-Out Telemetry")
async def logout_session(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db_session),
):
    """Marks the caller's active telemetry session as manually signed out."""
    ok = await record_sign_out(
        db=db,
        user_id=current_user.sub,
        session_id=current_user.sid,
        reason="MANUAL",
    )
    if ok:
        try:
            await db.commit()
        except Exception:
            await db.rollback()
            ok = False
    return {"logged_out": True, "telemetry_recorded": ok}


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
        is_platform_owner=bool(current_user.is_platform_owner),
        mfa_verified=bool(current_user.mfa_verified),
    )


@router.post(
    "/signup",
    response_model=UserSummaryItem,
    status_code=status.HTTP_201_CREATED,
    summary="Self-service Create Account (provisions private isolated customer workspace)",
)
async def signup_new_account(
    request: Request,
    payload: PublicSignupRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """Creates a private isolated workspace (WS_*) and non-ADMIN owner account with Argon2id hashing."""
    ip_addr = request.client.host if request and request.client else "unknown"
    rl_key = f"signup:{ip_addr}"
    allowed, retry_after = signup_rate_limiter.check_allowed(rl_key)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many account creation attempts. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )

    is_valid_pw, pw_msg = validate_password_strength(payload.password)
    if not is_valid_pw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=pw_msg)

    email = payload.email.strip().lower()
    dup = await db.execute(
        text("SELECT user_id FROM app_users WHERE LOWER(email) = :email LIMIT 1;"),
        {"email": email},
    )
    if dup.mappings().first():
        signup_rate_limiter.record_failure(rl_key)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    new_user_id = f"usr_{uuid.uuid4().hex[:12]}"
    full_name = payload.full_name.strip()
    requested_tenant = (payload.tenant_id or "").strip()
    provision_private_workspace = requested_tenant == "" or requested_tenant.upper() == "PRIVATE_WORKSPACE"

    requested_role = (payload.requested_role or "").strip().upper()
    if requested_role == "ADMIN":
        allowed_admin = is_root_admin(email)
        if not allowed_admin:
            try:
                grant_allowed, _atype, _grant = await has_active_admin_access(db, email)
                allowed_admin = bool(grant_allowed)
            except Exception:
                allowed_admin = False
        if not allowed_admin:
            signup_rate_limiter.record_failure(rl_key)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Admin account creation requires root admin email or an active Admin Access Grant.",
            )
        resolved_role = "ADMIN"
    elif requested_role in ("OPERATOR", "ANALYST", "AUDITOR"):
        resolved_role = requested_role
    else:
        resolved_role = WORKSPACE_OWNER_ROLE if provision_private_workspace else SELF_SIGNUP_DEFAULT_ROLE

    if provision_private_workspace:
        tenant_id = f"{PRIVATE_WORKSPACE_PREFIX}{uuid.uuid4().hex[:12].upper()}"
        safe_role = resolved_role
        await db.execute(
            text(
                """
                INSERT INTO app_tenants (tenant_id, tenant_name, company_registration, is_active)
                VALUES (:tenant_id, :tenant_name, :company_registration, TRUE);
                """
            ),
            {
                "tenant_id": tenant_id,
                "tenant_name": f"{full_name}'s Workspace",
                "company_registration": f"WS-{new_user_id.upper()}",
            },
        )
        await db.execute(
            text(
                """
                INSERT INTO app_tenant_settings (
                    tenant_id, default_currency, timezone, retention_days, max_upload_mb, settings_json
                ) VALUES (
                    :tenant_id, 'GBP', 'UTC', 365, 50, :settings_json
                );
                """
            ),
            {
                "tenant_id": tenant_id,
                "settings_json": json.dumps(
                    {"workspace_type": "PRIVATE_CUSTOMER", "owner_user_id": new_user_id}
                ),
            },
        )
    else:
        tenant_id = requested_tenant
        tenant_res = await db.execute(
            text("SELECT tenant_id, is_active FROM app_tenants WHERE tenant_id = :tenant_id LIMIT 1;"),
            {"tenant_id": tenant_id},
        )
        tenant_row = tenant_res.mappings().first()
        if not tenant_row or not tenant_row["is_active"]:
            signup_rate_limiter.record_failure(rl_key)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Selected tenant is invalid or inactive.",
            )
        safe_role = resolved_role

    pw_hash = hash_password(payload.password)

    await db.execute(
        text(
            """
            INSERT INTO app_users (
                user_id, tenant_id, email, password_hash, full_name, user_role, is_active
            ) VALUES (
                :user_id, :tenant_id, :email, :password_hash, :full_name, :user_role, TRUE
            );
            """
        ),
        {
            "user_id": new_user_id,
            "tenant_id": tenant_id,
            "email": email,
            "password_hash": pw_hash,
            "full_name": full_name,
            "user_role": safe_role,
        },
    )
    try:
        await record_activity(
            db,
            tenant_id,
            new_user_id,
            safe_role,
            action_type="USER_SELF_REGISTER",
            resource_type="WORKSPACE" if provision_private_workspace else "USER",
            resource_id=tenant_id if provision_private_workspace else new_user_id,
            details={
                "email": email,
                "assigned_role": safe_role,
                "workspace_mode": "PRIVATE_WORKSPACE" if provision_private_workspace else "TENANT_SCOPED",
            },
            ip_address=ip_addr if ip_addr != "unknown" else None,
        )
        await record_sign_in(
            db,
            new_user_id,
            tenant_id,
            ip_address=ip_addr if ip_addr != "unknown" else None,
            user_agent=request.headers.get("user-agent"),
        )
    except Exception:
        pass
    await db.commit()

    return UserSummaryItem(
        user_id=new_user_id,
        tenant_id=tenant_id,
        email=email,
        full_name=full_name,
        role=safe_role,
        is_active=True,
        created_at="",
        last_login_at=None,
    )


@router.post(
    "/register",
    response_model=UserSummaryItem,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles(["ADMIN", "TENANT_ADMIN"]))],
    summary="Register a new tenant user (Admin only)",
)
async def register_tenant_user(
    request: Request,
    payload: UserRegisterRequest,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    """Creates a persisted user inside the caller's tenant boundary using Argon2id."""
    is_valid_pw, pw_msg = validate_password_strength(payload.password)
    if not is_valid_pw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=pw_msg)

    email = payload.email.strip().lower()
    dup = await db.execute(
        text("SELECT user_id FROM app_users WHERE email = :email LIMIT 1;"),
        {"email": email},
    )
    if dup.mappings().first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"User with email '{email}' already exists.",
        )

    new_user_id = f"usr_{uuid.uuid4().hex[:12]}"
    pw_hash = hash_password(payload.password)
    ip_addr = request.client.host if request and request.client else None

    await db.execute(
        text(
            """
            INSERT INTO app_users (
                user_id, tenant_id, email, password_hash, full_name, user_role, is_active
            ) VALUES (
                :user_id, :tenant_id, :email, :password_hash, :full_name, :user_role, TRUE
            );
            """
        ),
        {
            "user_id": new_user_id,
            "tenant_id": current_user.tenant_id,
            "email": email,
            "password_hash": pw_hash,
            "full_name": payload.full_name.strip(),
            "user_role": payload.role,
        },
    )
    await record_activity(
        db, current_user.tenant_id, current_user.sub, current_user.role,
        action_type="USER_REGISTER", resource_type="USER", resource_id=new_user_id,
        details={"email": email, "assigned_role": payload.role}, ip_address=ip_addr,
    )
    await db.commit()

    row_res = await db.execute(
        text(
            """
            SELECT user_id, tenant_id, email, full_name, user_role, is_active, created_at, last_login_at
            FROM app_users WHERE user_id = :user_id AND tenant_id = :tenant_id LIMIT 1;
            """
        ),
        {"user_id": new_user_id, "tenant_id": current_user.tenant_id},
    )
    created = row_res.mappings().first()
    if not created:
        return UserSummaryItem(
            user_id=new_user_id,
            tenant_id=current_user.tenant_id,
            email=email,
            full_name=payload.full_name.strip(),
            role=payload.role,
            is_active=True,
            created_at="",
            last_login_at=None,
        )
    return UserSummaryItem(
        user_id=created["user_id"],
        tenant_id=created["tenant_id"],
        email=created["email"],
        full_name=created["full_name"],
        role=created["user_role"],
        is_active=bool(created["is_active"]),
        created_at=str(created["created_at"]),
        last_login_at=str(created["last_login_at"]) if created["last_login_at"] else None,
    )


@router.get(
    "/users",
    response_model=UserListResponse,
    dependencies=[Depends(require_roles(["ADMIN", "TENANT_ADMIN", "AUDITOR"]))],
    summary="List registered users in active tenant",
)
async def list_tenant_users(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    res = await db.execute(
        text(
            """
            SELECT user_id, tenant_id, email, full_name, user_role, is_active, created_at, last_login_at
            FROM app_users
            WHERE tenant_id = :tenant_id
            ORDER BY created_at DESC;
            """
        ),
        {"tenant_id": current_user.tenant_id},
    )
    rows = res.mappings().all()
    items = [
        UserSummaryItem(
            user_id=r["user_id"],
            tenant_id=r["tenant_id"],
            email=r["email"],
            full_name=r["full_name"],
            role=r["user_role"],
            is_active=bool(r["is_active"]),
            created_at=str(r["created_at"]),
            last_login_at=str(r["last_login_at"]) if r["last_login_at"] else None,
        )
        for r in rows
    ]
    return UserListResponse(items=items, total_count=len(items))


@router.patch(
    "/users/{target_user_id}",
    response_model=UserSummaryItem,
    dependencies=[Depends(require_roles(["ADMIN", "TENANT_ADMIN"]))],
    summary="Update user role or active status",
)
async def update_tenant_user(
    target_user_id: str,
    payload: UserRoleUpdateRequest,
    request: Request,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    existing_res = await db.execute(
        text(
            """
            SELECT user_id, tenant_id, email, full_name, user_role, is_active, created_at, last_login_at
            FROM app_users WHERE user_id = :uid AND tenant_id = :tenant_id LIMIT 1;
            """
        ),
        {"uid": target_user_id, "tenant_id": current_user.tenant_id},
    )
    existing = existing_res.mappings().first()
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found in tenant.")

    new_role = payload.role if payload.role is not None else existing["user_role"]
    new_active = payload.is_active if payload.is_active is not None else bool(existing["is_active"])
    ip_addr = request.client.host if request and request.client else None

    await db.execute(
        text(
            """
            UPDATE app_users
            SET user_role = :user_role, is_active = :is_active
            WHERE user_id = :uid AND tenant_id = :tenant_id;
            """
        ),
        {
            "user_role": new_role,
            "is_active": new_active,
            "uid": target_user_id,
            "tenant_id": current_user.tenant_id,
        },
    )
    await record_activity(
        db, current_user.tenant_id, current_user.sub, current_user.role,
        action_type="USER_UPDATE", resource_type="USER", resource_id=target_user_id,
        details={"role": new_role, "is_active": new_active}, ip_address=ip_addr,
    )
    await db.commit()

    return UserSummaryItem(
        user_id=existing["user_id"],
        tenant_id=existing["tenant_id"],
        email=existing["email"],
        full_name=existing["full_name"],
        role=new_role,
        is_active=bool(new_active),
        created_at=str(existing["created_at"]),
        last_login_at=str(existing["last_login_at"]) if existing["last_login_at"] else None,
    )


@router.get("/login-history", response_model=LoginHistoryResponse, summary="Get Login History")
async def get_login_history(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    if current_user.role in PRIVILEGED_ROLES:
        stmt = text(
            """
            SELECT login_id, tenant_id, user_id, email, login_status, failure_reason, ip_address, user_agent, logged_at
            FROM app_user_login_history
            WHERE tenant_id = :tenant_id
            ORDER BY logged_at DESC
            LIMIT :limit;
            """
        )
        params = {"tenant_id": current_user.tenant_id, "limit": limit}
    else:
        stmt = text(
            """
            SELECT login_id, tenant_id, user_id, email, login_status, failure_reason, ip_address, user_agent, logged_at
            FROM app_user_login_history
            WHERE tenant_id = :tenant_id AND user_id = :user_id
            ORDER BY logged_at DESC
            LIMIT :limit;
            """
        )
        params = {"tenant_id": current_user.tenant_id, "user_id": current_user.sub, "limit": limit}

    res = await db.execute(stmt, params)
    rows = res.mappings().all()
    items = [
        LoginHistoryItem(
            login_id=int(r["login_id"]),
            tenant_id=r["tenant_id"],
            user_id=r["user_id"],
            email=r["email"],
            login_status=r["login_status"],
            failure_reason=r["failure_reason"],
            ip_address=r["ip_address"],
            user_agent=r["user_agent"],
            logged_at=str(r["logged_at"]),
        )
        for r in rows
    ]
    return LoginHistoryResponse(items=items, total_count=len(items))


@router.get("/activity", response_model=ActivityLogResponse, summary="Get User Activity Audit Logs")
async def get_activity_logs(
    limit: int = Query(default=50, ge=1, le=200),
    action_type: Optional[str] = Query(default=None),
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    query = """
        SELECT activity_id, tenant_id, user_id, user_role, action_type, resource_type, resource_id, details_json, ip_address, created_at
        FROM app_user_activity_logs
        WHERE tenant_id = :tenant_id
    """
    params: dict = {"tenant_id": current_user.tenant_id, "limit": limit}
    if current_user.role not in PRIVILEGED_ROLES:
        query += " AND user_id = :user_id"
        params["user_id"] = current_user.sub
    if action_type:
        query += " AND action_type = :action_type"
        params["action_type"] = action_type
    query += " ORDER BY created_at DESC LIMIT :limit;"

    res = await db.execute(text(query), params)
    rows = res.mappings().all()
    items = [
        ActivityLogItem(
            activity_id=int(r["activity_id"]),
            tenant_id=r["tenant_id"],
            user_id=r["user_id"],
            user_role=r["user_role"],
            action_type=r["action_type"],
            resource_type=r["resource_type"],
            resource_id=r["resource_id"],
            details_json=parse_json_field(r["details_json"], {}),
            ip_address=r["ip_address"],
            created_at=str(r["created_at"]),
        )
        for r in rows
    ]
    return ActivityLogResponse(items=items, total_count=len(items))


@router.get("/preferences", response_model=UserPreferencesResponse, summary="Get User Dashboard Preferences")
async def get_user_preferences(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    res = await db.execute(
        text(
            """
            SELECT tenant_id, user_id, default_tab, default_date_range, default_sort_by, filters_json, ui_settings_json, updated_at
            FROM app_user_preferences
            WHERE tenant_id = :tenant_id AND user_id = :user_id
            LIMIT 1;
            """
        ),
        {"tenant_id": current_user.tenant_id, "user_id": current_user.sub},
    )
    row = res.mappings().first()
    if not row:
        return UserPreferencesResponse(
            tenant_id=current_user.tenant_id,
            user_id=current_user.sub,
        )
    return UserPreferencesResponse(
        tenant_id=row["tenant_id"],
        user_id=row["user_id"],
        default_tab=row["default_tab"],
        default_date_range=row["default_date_range"],
        default_sort_by=row["default_sort_by"],
        filters_json=parse_json_field(row["filters_json"], {}),
        ui_settings_json=parse_json_field(row["ui_settings_json"], {}),
        updated_at=str(row["updated_at"]) if row["updated_at"] else None,
    )


@router.put("/preferences", response_model=UserPreferencesResponse, summary="Save User Dashboard Preferences")
async def save_user_preferences(
    payload: UserPreferencesRequest,
    request: Request,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    await db.execute(
        text(
            """
            INSERT INTO app_user_preferences (
                tenant_id, user_id, default_tab, default_date_range, default_sort_by, filters_json, ui_settings_json
            ) VALUES (
                :tenant_id, :user_id, :default_tab, :default_date_range, :default_sort_by, :filters_json, :ui_settings_json
            )
            ON DUPLICATE KEY UPDATE
                default_tab = VALUES(default_tab),
                default_date_range = VALUES(default_date_range),
                default_sort_by = VALUES(default_sort_by),
                filters_json = VALUES(filters_json),
                ui_settings_json = VALUES(ui_settings_json);
            """
        ),
        {
            "tenant_id": current_user.tenant_id,
            "user_id": current_user.sub,
            "default_tab": payload.default_tab,
            "default_date_range": payload.default_date_range,
            "default_sort_by": payload.default_sort_by,
            "filters_json": json.dumps(payload.filters_json),
            "ui_settings_json": json.dumps(payload.ui_settings_json),
        },
    )
    ip_addr = request.client.host if request and request.client else None
    await record_activity(
        db, current_user.tenant_id, current_user.sub, current_user.role,
        action_type="PREFERENCE_UPDATE", resource_type="USER_PREFERENCES", resource_id=current_user.sub,
        details={"default_tab": payload.default_tab, "default_sort_by": payload.default_sort_by},
        ip_address=ip_addr,
    )
    await db.commit()
    return await get_user_preferences(current_user=current_user, db=db)


@router.get("/tenant-settings", response_model=TenantSettingsResponse, summary="Get Tenant Settings")
async def get_tenant_settings(
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    res = await db.execute(
        text(
            """
            SELECT tenant_id, default_currency, timezone, retention_days, max_upload_mb, settings_json, updated_by_user, updated_at
            FROM app_tenant_settings
            WHERE tenant_id = :tenant_id
            LIMIT 1;
            """
        ),
        {"tenant_id": current_user.tenant_id},
    )
    row = res.mappings().first()
    if not row:
        return TenantSettingsResponse(tenant_id=current_user.tenant_id)
    return TenantSettingsResponse(
        tenant_id=row["tenant_id"],
        default_currency=row["default_currency"],
        timezone=row["timezone"],
        retention_days=int(row["retention_days"]),
        max_upload_mb=int(row["max_upload_mb"]),
        settings_json=parse_json_field(row["settings_json"], {}),
        updated_by_user=row["updated_by_user"],
        updated_at=str(row["updated_at"]) if row["updated_at"] else None,
    )


@router.put(
    "/tenant-settings",
    response_model=TenantSettingsResponse,
    dependencies=[Depends(require_workspace_owner_or_roles(["ADMIN", "TENANT_ADMIN"]))],
    summary="Update Tenant Settings (Admin or Private Workspace Owner)",
)
async def update_tenant_settings(
    payload: TenantSettingsRequest,
    request: Request,
    current_user: TokenPayload = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_tenant_db_session),
):
    await db.execute(
        text(
            """
            INSERT INTO app_tenant_settings (
                tenant_id, default_currency, timezone, retention_days, max_upload_mb, settings_json, updated_by_user
            ) VALUES (
                :tenant_id, :default_currency, :timezone, :retention_days, :max_upload_mb, :settings_json, :updated_by_user
            )
            ON DUPLICATE KEY UPDATE
                default_currency = VALUES(default_currency),
                timezone = VALUES(timezone),
                retention_days = VALUES(retention_days),
                max_upload_mb = VALUES(max_upload_mb),
                settings_json = VALUES(settings_json),
                updated_by_user = VALUES(updated_by_user);
            """
        ),
        {
            "tenant_id": current_user.tenant_id,
            "default_currency": payload.default_currency,
            "timezone": payload.timezone,
            "retention_days": payload.retention_days,
            "max_upload_mb": payload.max_upload_mb,
            "settings_json": json.dumps(payload.settings_json),
            "updated_by_user": current_user.sub,
        },
    )
    ip_addr = request.client.host if request and request.client else None
    await record_activity(
        db, current_user.tenant_id, current_user.sub, current_user.role,
        action_type="TENANT_SETTINGS_UPDATE", resource_type="TENANT_SETTINGS", resource_id=current_user.tenant_id,
        details={"default_currency": payload.default_currency, "timezone": payload.timezone},
        ip_address=ip_addr,
    )
    await db.commit()
    return await get_tenant_settings(current_user=current_user, db=db)
