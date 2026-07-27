"""Security primitives: password hashing and JWT token handling.

Uses bcrypt directly for password hashing and PyJWT for signing/verifying
access and refresh tokens. Kept dependency-light and framework-agnostic so it
can be unit-tested in isolation.
"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import bcrypt
import jwt

from app.core.config import settings

ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_TYPE = "refresh"
AGENT_TOKEN_TYPE = "agent"


# --------------------------------------------------------------------------- #
# Password hashing
# --------------------------------------------------------------------------- #
def hash_password(plain_password: str) -> str:
    """Return a salted bcrypt hash for the given plaintext password."""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------- #
# JWT tokens
# --------------------------------------------------------------------------- #
def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _create_token(
    subject: str | int,
    token_type: str,
    expires_delta: dt.timedelta,
    extra_claims: dict[str, Any] | None = None,
) -> tuple[str, str, dt.datetime]:
    """Create a signed JWT. Returns (token, jti, expiry)."""
    jti = uuid.uuid4().hex
    expire = _now() + expires_delta
    payload: dict[str, Any] = {
        "sub": str(subject),
        "type": token_type,
        "jti": jti,
        "iat": _now(),
        "exp": expire,
    }
    if extra_claims:
        payload.update(extra_claims)
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, jti, expire


def create_access_token(
    subject: str | int, extra_claims: dict[str, Any] | None = None
) -> str:
    token, _, _ = _create_token(
        subject,
        ACCESS_TOKEN_TYPE,
        dt.timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        extra_claims,
    )
    return token


def create_refresh_token(subject: str | int) -> tuple[str, str, dt.datetime]:
    """Create a refresh token. Returns (token, jti, expiry) so the jti/expiry
    can be persisted for rotation and revocation."""
    return _create_token(
        subject,
        REFRESH_TOKEN_TYPE,
        dt.timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )


def decode_token(token: str) -> dict[str, Any]:
    """Decode and validate a JWT. Raises jwt.PyJWTError on failure."""
    return jwt.decode(
        token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
    )


def create_agent_token(device_id: str | int) -> str:
    """Long-lived token identifying an enrolled endpoint agent (1 year)."""
    token, _, _ = _create_token(
        device_id, AGENT_TOKEN_TYPE, dt.timedelta(days=365)
    )
    return token
