"""Security utilities: Argon2 password hashing, JWT tokens, API keys, and HMAC signing."""

import hashlib
import hmac
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.config import get_settings

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return password_hasher.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    return password_hasher.verify(plain_password, hashed_password)


def generate_webhook_secret() -> str:
    """Generate a cryptographically secure per-tenant HMAC webhook secret."""
    return f"whsec_{secrets.token_hex(32)}"


def generate_api_key() -> tuple[str, str, str]:
    """Generate an API key returning (plaintext_key, sha256_hash, display_prefix)."""
    raw_token = secrets.token_urlsafe(32)
    full_key = f"qf_live_{raw_token}"
    key_hash = hash_api_key(full_key)
    prefix = full_key[:14]
    return full_key, key_hash, prefix


def hash_api_key(api_key: str) -> str:
    """Compute SHA-256 hex digest of an API key for constant-time DB lookup."""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def create_access_token(tenant_id: uuid.UUID, email: str) -> str:
    """Create a signed JWT access token scoped to a tenant."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload: dict[str, Any] = {
        "sub": str(tenant_id),
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT access token."""
    settings = get_settings()
    return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])


def sign_webhook_payload(
    secret: str,
    body_bytes: bytes,
    timestamp: int | None = None,
) -> tuple[str, str]:
    """Compute HMAC-SHA256 signature header for an outbound webhook payload.

    Signs the canonical string ``"{timestamp}.{raw_body}"`` to bind the timestamp
    and prevent replay attacks. Returns ``(signature_header, timestamp_str)``.
    """
    ts = str(int(time.time()) if timestamp is None else timestamp)
    signed_content = ts.encode("utf-8") + b"." + body_bytes
    digest = hmac.new(secret.encode("utf-8"), signed_content, hashlib.sha256).hexdigest()
    return f"v1={digest}", ts


def verify_webhook_signature(
    secret: str,
    body_bytes: bytes,
    timestamp: str,
    signature_header: str,
    tolerance_seconds: int = 300,
    now: int | None = None,
) -> bool:
    """Verify an HMAC-SHA256 webhook signature and optional replay window."""
    try:
        ts_int = int(timestamp)
    except (TypeError, ValueError):
        return False

    current_ts = int(time.time()) if now is None else now
    if tolerance_seconds > 0 and abs(current_ts - ts_int) > tolerance_seconds:
        return False

    expected_sig, _ = sign_webhook_payload(secret, body_bytes, timestamp=ts_int)
    return hmac.compare_digest(expected_sig, signature_header)
