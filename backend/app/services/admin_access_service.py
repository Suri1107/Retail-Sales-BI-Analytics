"""Milestone 20D — Root Admin & Delegated Admin Access Grants Service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import logging
from typing import Any, Dict, List, Optional, Tuple
import uuid

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings

app_logger = logging.getLogger("retail_bi")

DURATION_DAYS: Dict[str, Optional[int]] = {
    "1_WEEK": 7,
    "4_WEEKS": 28,
    "6_WEEKS": 42,
    "PERMANENT": None,
}


def is_root_admin(email: Optional[str]) -> bool:
    """Case-insensitive match against configured ROOT_ADMIN_EMAIL."""
    if not email:
        return False
    return email.strip().lower() == settings.ROOT_ADMIN_EMAIL.strip().lower()


def _parse_dt(val: Any) -> Optional[datetime]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.replace(tzinfo=None) if val.tzinfo else val
    s = str(val).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s[:26], fmt)
        except ValueError:
            continue
    return None


def compute_expires_at(duration_tier: str, now: Optional[datetime] = None) -> Optional[datetime]:
    tier = (duration_tier or "").strip().upper()
    if tier not in DURATION_DAYS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid duration_tier '{duration_tier}'. Must be one of {list(DURATION_DAYS.keys())}.",
        )
    days = DURATION_DAYS[tier]
    if days is None:
        return None
    base = now or datetime.now(timezone.utc).replace(tzinfo=None)
    return base + timedelta(days=days)


def compute_effective_status(status_val: str, expires_at: Any, now: Optional[datetime] = None) -> str:
    st = (status_val or "ACTIVE").strip().upper()
    if st in ("REVOKED", "EXPIRED"):
        return st
    exp_dt = _parse_dt(expires_at)
    ref = now or datetime.now(timezone.utc).replace(tzinfo=None)
    if exp_dt is not None and exp_dt <= ref:
        return "EXPIRED"
    return "ACTIVE"


async def _log_admin_audit(
    db: AsyncSession,
    admin_user_id: str,
    action: str,
    meta: Dict[str, Any],
    target_user_id: Optional[str] = None,
) -> None:
    try:
        event_id = f"EVT_{uuid.uuid4().hex[:20].upper()}"
        await db.execute(
            text(
                """
                INSERT INTO admin_telemetry_audit (event_id, admin_user_id, target_user_id, action, meta_json, created_at)
                VALUES (:event_id, :admin_user_id, :target_user_id, :action, :meta_json, NOW(6));
                """
            ),
            {
                "event_id": event_id,
                "admin_user_id": admin_user_id,
                "target_user_id": target_user_id,
                "action": action,
                "meta_json": json.dumps(meta, default=str),
            },
        )
    except Exception as exc:
        app_logger.warning("Admin access audit log skipped (%s): %s", type(exc).__name__, exc)


async def has_active_admin_access(
    db: AsyncSession,
    email: Optional[str],
    now: Optional[datetime] = None,
) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
    """
    Returns (is_allowed, access_type: 'ROOT' | 'PERMANENT' | 'TEMPORARY' | None, grant_row | None).
    Auto-treats expired temporary grants (expires_at <= NOW) as inactive.
    """
    if not email:
        return False, None, None
    if is_root_admin(email):
        return True, "ROOT", None

    res = await db.execute(
        text(
            """
            SELECT grant_id, email, duration_tier, granted_by_email, granted_at,
                   expires_at, revoked_at, revoked_by_email, status, notes
            FROM admin_access_grants
            WHERE LOWER(email) = LOWER(:email)
              AND status = 'ACTIVE'
            ORDER BY granted_at DESC
            LIMIT 1;
            """
        ),
        {"email": email.strip().lower()},
    )
    row = res.mappings().first()
    if not row:
        return False, None, None

    eff = compute_effective_status(row["status"], row.get("expires_at"), now=now)
    if eff != "ACTIVE":
        return False, None, None

    access_type = "PERMANENT" if row["duration_tier"] == "PERMANENT" else "TEMPORARY"
    return True, access_type, dict(row)


async def grant_admin_access(
    db: AsyncSession,
    actor_email: str,
    actor_user_id: str,
    target_email: str,
    duration_tier: str,
    notes: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    clean_target = (target_email or "").strip().lower()
    if not clean_target:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Target email is required.")
    if is_root_admin(clean_target):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target email is already the permanent Root Admin.",
        )

    tier = (duration_tier or "").strip().upper()
    ref_now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    expires_at = compute_expires_at(tier, now=ref_now)
    grant_id = f"GRT_{uuid.uuid4().hex[:20].upper()}"

    # Supersede any prior ACTIVE grants for target_email so there are never duplicate active grants
    await db.execute(
        text(
            """
            UPDATE admin_access_grants
            SET status = 'REVOKED',
                revoked_at = :now_dt,
                revoked_by_email = :actor_email
            WHERE LOWER(email) = LOWER(:target_email)
              AND status = 'ACTIVE';
            """
        ),
        {"now_dt": ref_now, "actor_email": actor_email.strip().lower(), "target_email": clean_target},
    )

    await db.execute(
        text(
            """
            INSERT INTO admin_access_grants (
                grant_id, email, duration_tier, granted_by_email, granted_at,
                expires_at, status, notes
            ) VALUES (
                :grant_id, :email, :duration_tier, :granted_by_email, :granted_at,
                :expires_at, 'ACTIVE', :notes
            );
            """
        ),
        {
            "grant_id": grant_id,
            "email": clean_target,
            "duration_tier": tier,
            "granted_by_email": actor_email.strip().lower(),
            "granted_at": ref_now,
            "expires_at": expires_at,
            "notes": (notes or "").strip()[:255] or None,
        },
    )

    await _log_admin_audit(
        db,
        admin_user_id=actor_user_id,
        action="GRANT_ADMIN_ACCESS",
        meta={"grant_id": grant_id, "target_email": clean_target, "duration_tier": tier, "expires_at": expires_at},
    )
    await db.commit()

    return {
        "grant_id": grant_id,
        "email": clean_target,
        "duration_tier": tier,
        "granted_by_email": actor_email.strip().lower(),
        "granted_at": str(ref_now),
        "expires_at": str(expires_at) if expires_at is not None else None,
        "revoked_at": None,
        "revoked_by_email": None,
        "status": "ACTIVE",
        "effective_status": "ACTIVE",
        "notes": (notes or "").strip()[:255] or None,
    }


async def revoke_admin_access(
    db: AsyncSession,
    actor_email: str,
    actor_user_id: str,
    grant_id: str,
    now: Optional[datetime] = None,
) -> Dict[str, Any]:
    res = await db.execute(
        text(
            """
            SELECT grant_id, email, duration_tier, granted_by_email, granted_at,
                   expires_at, revoked_at, revoked_by_email, status, notes
            FROM admin_access_grants
            WHERE grant_id = :grant_id
            LIMIT 1;
            """
        ),
        {"grant_id": grant_id},
    )
    grant = res.mappings().first()
    if not grant:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Grant '{grant_id}' not found.")

    if is_root_admin(grant["email"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Root admin access cannot be revoked.",
        )

    if grant["duration_tier"] == "PERMANENT" and not is_root_admin(actor_email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the root admin can revoke permanent admin access",
        )

    ref_now = now or datetime.now(timezone.utc).replace(tzinfo=None)
    await db.execute(
        text(
            """
            UPDATE admin_access_grants
            SET status = 'REVOKED',
                revoked_at = :revoked_at,
                revoked_by_email = :revoked_by_email
            WHERE grant_id = :grant_id;
            """
        ),
        {
            "revoked_at": ref_now,
            "revoked_by_email": actor_email.strip().lower(),
            "grant_id": grant_id,
        },
    )

    await _log_admin_audit(
        db,
        admin_user_id=actor_user_id,
        action="REVOKE_ADMIN_ACCESS",
        meta={"grant_id": grant_id, "target_email": grant["email"], "duration_tier": grant["duration_tier"]},
    )
    await db.commit()

    return {
        "grant_id": grant["grant_id"],
        "email": grant["email"],
        "duration_tier": grant["duration_tier"],
        "granted_by_email": grant["granted_by_email"],
        "granted_at": str(grant["granted_at"]),
        "expires_at": str(grant["expires_at"]) if grant.get("expires_at") is not None else None,
        "revoked_at": str(ref_now),
        "revoked_by_email": actor_email.strip().lower(),
        "status": "REVOKED",
        "effective_status": "REVOKED",
        "notes": grant.get("notes"),
    }


async def list_admin_grants(
    db: AsyncSession,
    status_filter: Optional[str] = None,
    now: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    res = await db.execute(
        text(
            """
            SELECT grant_id, email, duration_tier, granted_by_email, granted_at,
                   expires_at, revoked_at, revoked_by_email, status, notes
            FROM admin_access_grants
            ORDER BY granted_at DESC;
            """
        )
    )
    items: List[Dict[str, Any]] = []
    target_status = status_filter.strip().upper() if status_filter else None
    for r in res.mappings().all():
        eff = compute_effective_status(r["status"], r.get("expires_at"), now=now)
        if target_status and eff != target_status:
            continue
        items.append(
            {
                "grant_id": r["grant_id"],
                "email": r["email"],
                "duration_tier": r["duration_tier"],
                "granted_by_email": r["granted_by_email"],
                "granted_at": str(r["granted_at"]),
                "expires_at": str(r["expires_at"]) if r.get("expires_at") is not None else None,
                "revoked_at": str(r["revoked_at"]) if r.get("revoked_at") is not None else None,
                "revoked_by_email": r.get("revoked_by_email"),
                "status": r["status"],
                "effective_status": eff,
                "notes": r.get("notes"),
            }
        )
    return items
