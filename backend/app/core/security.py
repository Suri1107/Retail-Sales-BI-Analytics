"""Security components: Argon2id password hashing, JWT operations, and fingerprint serialization."""

import base64
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import re
import struct
import time
from typing import Any, Dict, Optional, Union
import argon2
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
import jwt
from pydantic import BaseModel, Field

from backend.app.core.config import settings

# ------------------------------------------------------------------------------
# Argon2id Password Hasher (RFC 9106 recommended production parameters)
# ------------------------------------------------------------------------------
# time_cost = 3 iterations, memory_cost = 64 MiB (65536 KiB), parallelism = 4 threads
password_hasher = argon2.PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=argon2.Type.ID,
)


def hash_password(password: str) -> str:
    """Hashes a plaintext password using Argon2id."""
    return password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifies a plaintext password against an Argon2id hash."""
    try:
        return password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def validate_password_strength(password: str) -> tuple[bool, str]:
    """
    Validates minimum password security policy:
    - Minimum 12 characters in length
    - At least one uppercase letter (A-Z)
    - At least one lowercase letter (a-z)
    - At least one digit (0-9)
    - At least one special symbol (!@#$%^&*()_+-=[]{}|;:,.<>?)
    """
    if len(password) < 12:
        return False, "Password must be at least 12 characters in length."
    if not re.search(r"[A-Z]", password):
        return False, "Password must contain at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return False, "Password must contain at least one lowercase letter."
    if not re.search(r"[0-9]", password):
        return False, "Password must contain at least one digit."
    if not re.search(r"[!@#$%^&*()_+\-=\[\]{}|;:,.<>?]", password):
        return False, "Password must contain at least one special symbol."
    return True, ""


# ------------------------------------------------------------------------------
# JWT Token Models & Utilities
# ------------------------------------------------------------------------------
class TokenPayload(BaseModel):
    sub: str = Field(..., description="User ID")
    email: str = Field(..., description="User email address")
    tenant_id: str = Field(..., description="Bound tenant identifier")
    role: str = Field(..., description="User role: ADMIN, ANALYST, AUDITOR, OPERATOR")
    is_platform_owner: bool = Field(default=False, description="True only when authenticated via Admin Portal as PLATFORM_OWNER")
    mfa_verified: bool = Field(default=False, description="True when MFA challenge succeeded")
    sid: Optional[str] = Field(default=None, description="Optional telemetry session identifier")
    iat: int = Field(..., description="Issued at (Unix epoch)")
    exp: int = Field(..., description="Expiration time (Unix epoch)")


def verify_totp_code(secret_b32: str, code: str, window: int = 1) -> bool:
    """Verifies a 6-digit RFC 6238 TOTP code against a Base32 shared secret."""
    clean_code = (code or "").strip().replace(" ", "")
    if not clean_code.isdigit() or len(clean_code) != 6:
        return False
    normalized = secret_b32.strip().replace(" ", "").upper()
    padding = "=" * ((8 - len(normalized) % 8) % 8)
    try:
        key = base64.b32decode(normalized + padding, casefold=True)
    except Exception:
        return False
    current_step = int(time.time() // 30)
    for offset in range(-window, window + 1):
        msg = struct.pack(">Q", current_step + offset)
        digest = hmac.new(key, msg, hashlib.sha1).digest()
        pos = digest[-1] & 0x0F
        otp_int = (struct.unpack(">I", digest[pos : pos + 4])[0] & 0x7FFFFFFF) % 1_000_000
        if hmac.compare_digest(f"{otp_int:06d}", clean_code):
            return True
    return False


def create_access_token(
    subject: str,
    tenant_id: str,
    role: str,
    email: str,
    expires_delta: Optional[timedelta] = None,
    is_platform_owner: bool = False,
    mfa_verified: bool = False,
    sid: Optional[str] = None,
) -> str:
    """Creates a signed JWT access token containing tenant boundary claims."""
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    payload = {
        "sub": subject,
        "email": email,
        "tenant_id": tenant_id,
        "role": role,
        "is_platform_owner": is_platform_owner,
        "mfa_verified": mfa_verified,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    if sid:
        payload["sid"] = sid

    encoded_jwt = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    return encoded_jwt


def decode_access_token(token: str) -> TokenPayload:
    """Decodes and validates a JWT access token, enforcing expiration and signature."""
    try:
        decoded = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
        return TokenPayload(**decoded)
    except jwt.ExpiredSignatureError:
        raise ValueError("Access token has expired.")
    except (jwt.InvalidTokenError, Exception) as exc:
        raise ValueError(f"Invalid access token: {str(exc)}")


# ------------------------------------------------------------------------------
# 11-Field Canonical Fingerprint Engine (Parity with MySQL SHA2)
# ------------------------------------------------------------------------------
UNIT_SEPARATOR: bytes = b"\x1f"  # ASCII 0x1F
NULL_SENTINEL: bytes = b"\x00"   # ASCII 0x00


def serialize_field(value: Any) -> bytes:
    """
    Serializes a single field value to UTF-8 bytes:
    - None -> b'\x00' (NULL sentinel)
    - Empty string -> b'' (zero bytes)
    - Decimal / float -> formatted as string with exactly 2 decimal places and no grouping commas
    - Int -> unpadded decimal string
    - Datetime -> 'YYYY-MM-DD HH:MM:SS'
    - String -> UTF-8 encoded
    """
    if value is None:
        return NULL_SENTINEL

    if isinstance(value, str):
        if value == "":
            return b""
        return value.encode("utf-8")

    if isinstance(value, (Decimal, float)):
        # Exact two decimal places without thousands separators
        return f"{Decimal(str(value)):.2f}".encode("utf-8")

    if isinstance(value, int):
        return str(value).encode("utf-8")

    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S").encode("utf-8")

    return str(value).encode("utf-8")


def detect_reserved_control_characters(values: list[Any]) -> bool:
    """Checks whether any string value contains reserved bytes 0x1F or 0x00."""
    for val in values:
        if isinstance(val, str):
            if "\x1f" in val or "\x00" in val:
                return True
        elif isinstance(val, (bytes, bytearray)):
            if b"\x1f" in val or b"\x00" in val:
                return True
    return hints_reserved_bytes(values)


def hints_reserved_bytes(values: list[Any]) -> bool:
    for val in values:
        if isinstance(val, str):
            for ch in val:
                if ord(ch) in (0x1F, 0x00):
                    return True
    return False


def compute_quarantine_fingerprint(
    tenant_id: str,
    dataset_id: str,
    upload_id: str,
    source_row_index: int,
) -> str:
    """
    Computes deterministic SHA-256 fingerprint for quarantined records:
    LOWER(SHA2(CONCAT_WS(0x1F, tenant_id, dataset_id, upload_id, 'QUARANTINE_RECORD', source_row_index), 256))
    """
    parts = [
        tenant_id.encode("utf-8"),
        dataset_id.encode("utf-8"),
        upload_id.encode("utf-8"),
        b"QUARANTINE_RECORD",
        str(source_row_index).encode("utf-8"),
    ]
    payload = UNIT_SEPARATOR.join(parts)
    return hashlib.sha256(payload).hexdigest().lower()


def compute_record_fingerprint(
    tenant_id: str,
    dataset_id: str,
    upload_id: str,
    invoice_no: Optional[str],
    stock_code: Optional[str],
    description: Optional[str],
    quantity: Optional[int],
    invoice_date: Optional[Union[datetime, str]],
    unit_price: Optional[Union[Decimal, float, str]],
    customer_id: Optional[Union[int, str]],
    country: Optional[str],
    source_row_index: Optional[int] = None,
) -> tuple[str, bool, Optional[str]]:
    """
    Computes the canonical 11-field SHA-256 fingerprint matching MySQL SHA2(CONCAT_WS(0x1F, ...), 256).

    Field Order:
    1. tenant_id
    2. dataset_id
    3. upload_id
    4. invoice_no
    5. stock_code
    6. description
    7. quantity
    8. invoice_date ('YYYY-MM-DD HH:MM:SS')
    9. unit_price (CAST AS CHAR / scale 2, no commas)
    10. customer_id
    11. country

    Returns:
        (fingerprint_hex_lower, is_quarantined, quarantine_reason)
    """
    text_fields = [invoice_no, stock_code, description, country]
    if detect_reserved_control_characters(text_fields):
        # Quarantine record deterministically
        seq = source_row_index if source_row_index is not None else 0
        q_hash = compute_quarantine_fingerprint(tenant_id, dataset_id, upload_id, seq)
        return q_hash, True, "RESERVED_CONTROL_CHARACTER_0x1F_OR_0x00"

    # Format invoice_date
    formatted_date: Optional[str] = None
    if invoice_date is not None:
        if isinstance(invoice_date, datetime):
            formatted_date = invoice_date.strftime("%Y-%m-%d %H:%M:%S")
        else:
            formatted_date = str(invoice_date)

    # Format unit_price
    formatted_price: Optional[str] = None
    if unit_price is not None:
        if isinstance(unit_price, (Decimal, float, int)):
            formatted_price = f"{Decimal(str(unit_price)):.2f}"
        else:
            # If provided as string, parse as Decimal to guarantee .2f formatting
            clean_str = str(unit_price).strip()
            if clean_str:
                formatted_price = f"{Decimal(clean_str):.2f}"
            else:
                formatted_price = ""

    # Format customer_id
    formatted_customer: Optional[str] = None
    if customer_id is not None:
        cust_str = str(customer_id).strip()
        if cust_str.lower() in ("null", "none", ""):
            formatted_customer = None
        else:
            # Handle float strings like '17850.0'
            try:
                formatted_customer = str(int(float(cust_str)))
            except ValueError:
                formatted_customer = cust_str

    # Format quantity
    formatted_qty: Optional[str] = None
    if quantity is not None:
        formatted_qty = str(int(quantity))

    field_values = [
        serialize_field(tenant_id),
        serialize_field(dataset_id),
        serialize_field(upload_id),
        serialize_field(invoice_no),
        serialize_field(stock_code),
        serialize_field(description),
        serialize_field(formatted_qty),
        serialize_field(formatted_date),
        serialize_field(formatted_price),
        serialize_field(formatted_customer),
        serialize_field(country),
    ]

    payload = UNIT_SEPARATOR.join(field_values)
    fingerprint = hashlib.sha256(payload).hexdigest().lower()
    return fingerprint, False, None
