"""Unit tests for security modules: Argon2id password hashing, strength validation, and JWT tokens."""

from datetime import timedelta
import pytest
from backend.app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    validate_password_strength,
    verify_password,
)


def test_argon2id_password_hashing():
    """Verifies that Argon2id hashes passwords with RFC 9106 production parameters."""
    password = "SuperSecretPassword123!@#"
    hashed = hash_password(password)

    # Assert hash structure adheres to Argon2id RFC specification
    assert hashed.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert verify_password(password, hashed) is True
    assert verify_password("WrongPassword456!@#", hashed) is False
    assert verify_password("", hashed) is False


def test_password_strength_validation():
    """Verifies the 12+ character complex password policy."""
    # Valid strong passwords
    valid, msg = validate_password_strength("ValidPassword123!")
    assert valid is True
    assert msg == ""

    # Short (< 12 chars)
    valid, msg = validate_password_strength("Short1!")
    assert valid is False
    assert "at least 12 characters" in msg

    # Missing uppercase
    valid, msg = validate_password_strength("lowercaseonly123!")
    assert valid is False
    assert "uppercase" in msg

    # Missing lowercase
    valid, msg = validate_password_strength("UPPERCASEONLY123!")
    assert valid is False
    assert "lowercase" in msg

    # Missing digit
    valid, msg = validate_password_strength("NoDigitsHere!@#$")
    assert valid is False
    assert "digit" in msg

    # Missing symbol
    valid, msg = validate_password_strength("NoSymbolsHere12345")
    assert valid is False
    assert "symbol" in msg


def test_jwt_access_token_creation_and_decoding():
    """Verifies JWT token encoding, tenant claim encapsulation, and decoding."""
    token = create_access_token(
        subject="usr_12345",
        tenant_id="TENANT_TEST",
        role="ANALYST",
        email="analyst@retail.com",
        expires_delta=timedelta(minutes=15),
    )
    assert isinstance(token, str)
    assert len(token) > 20

    payload = decode_access_token(token)
    assert payload.sub == "usr_12345"
    assert payload.tenant_id == "TENANT_TEST"
    assert payload.role == "ANALYST"
    assert payload.email == "analyst@retail.com"
    assert payload.exp > payload.iat


def test_jwt_expired_token_rejection():
    """Verifies that expired JWT tokens are strictly rejected."""
    token = create_access_token(
        subject="usr_expired",
        tenant_id="TENANT_TEST",
        role="ANALYST",
        email="expired@retail.com",
        expires_delta=timedelta(seconds=-1),  # Already expired
    )
    with pytest.raises(ValueError, match="Access token has expired"):
        decode_access_token(token)


def test_jwt_tampered_signature_rejection():
    """Verifies that tokens with tampered payloads or signatures fail validation."""
    token = create_access_token(
        subject="usr_legit",
        tenant_id="TENANT_EUR",
        role="ANALYST",
        email="legit@retail.com",
    )
    # Alter token string to simulate signature tampering
    tampered = token[:-4] + "wxyz"
    with pytest.raises(ValueError, match="Invalid access token"):
        decode_access_token(tampered)
