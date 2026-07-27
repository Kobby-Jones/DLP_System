"""Unit tests for password hashing and JWT tokens."""
import jwt
import pytest

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip():
    h = hash_password("s3cret-pass")
    assert h != "s3cret-pass"
    assert verify_password("s3cret-pass", h)
    assert not verify_password("wrong", h)


def test_verify_password_bad_hash_returns_false():
    assert verify_password("x", "not-a-valid-hash") is False


def test_access_token_roundtrip():
    token = create_access_token(42, {"role": "admin"})
    claims = decode_token(token)
    assert claims["sub"] == "42"
    assert claims["type"] == "access"
    assert claims["role"] == "admin"


def test_refresh_token_has_jti_and_expiry():
    token, jti, expires = create_refresh_token(7)
    claims = decode_token(token)
    assert claims["jti"] == jti
    assert claims["type"] == "refresh"
    assert expires is not None


def test_tampered_token_rejected():
    token = create_access_token(1)
    with pytest.raises(jwt.PyJWTError):
        decode_token(token + "tampered")
