"""Audit & Activity Persistence Helper Service."""

import json
from typing import Any, Dict, Optional
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


def parse_json_field(value: Any, default: Any = None) -> Any:
    """Safely decodes MySQL JSON string/dict column values."""
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, (bytes, bytearray)):
        value = value.decode("utf-8", errors="replace")
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return default
    return default


async def record_login_event(
    db: AsyncSession,
    tenant_id: str,
    email: str,
    login_status: str,
    user_id: Optional[str] = None,
    failure_reason: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> None:
    """Persists an authentication attempt into app_user_login_history."""
    stmt = text(
        """
        INSERT INTO app_user_login_history (
            tenant_id, user_id, email, login_status, failure_reason, ip_address, user_agent
        ) VALUES (
            :tenant_id, :user_id, :email, :login_status, :failure_reason, :ip_address, :user_agent
        );
        """
    )
    await db.execute(
        stmt,
        {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "email": email[:255],
            "login_status": login_status,
            "failure_reason": failure_reason[:255] if failure_reason else None,
            "ip_address": ip_address[:64] if ip_address else None,
            "user_agent": user_agent[:512] if user_agent else None,
        },
    )


async def record_activity(
    db: AsyncSession,
    tenant_id: str,
    user_id: str,
    user_role: str,
    action_type: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None,
) -> None:
    """Appends an immutable user activity audit entry to app_user_activity_logs."""
    stmt = text(
        """
        INSERT INTO app_user_activity_logs (
            tenant_id, user_id, user_role, action_type, resource_type, resource_id, details_json, ip_address
        ) VALUES (
            :tenant_id, :user_id, :user_role, :action_type, :resource_type, :resource_id, :details_json, :ip_address
        );
        """
    )
    await db.execute(
        stmt,
        {
            "tenant_id": tenant_id,
            "user_id": user_id,
            "user_role": user_role,
            "action_type": action_type,
            "resource_type": resource_type,
            "resource_id": resource_id[:128] if resource_id else None,
            "details_json": json.dumps(details or {}, default=str),
            "ip_address": ip_address[:64] if ip_address else None,
        },
    )
