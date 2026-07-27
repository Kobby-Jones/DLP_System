"""Production hardening: security headers, rate limiting, secret validation."""
import pytest

from app.core.config import Settings, validate_production_settings


def _h(t):
    return {"Authorization": f"Bearer {t}"}


# ----------------------------------------------------------- secret checks --
def test_default_secrets_are_rejected():
    s = Settings(
        JWT_SECRET_KEY="change_me_to_a_long_random_string",
        AGENT_ENROLLMENT_SECRET="change_me",
        FIRST_ADMIN_PASSWORD="ChangeMe123!",
        DATABASE_URL="sqlite:///./dlp.db",
    )
    problems = validate_production_settings(s)
    assert any("JWT_SECRET_KEY" in p for p in problems)
    assert any("AGENT_ENROLLMENT_SECRET" in p for p in problems)
    assert any("FIRST_ADMIN_PASSWORD" in p for p in problems)
    assert any("SQLite" in p for p in problems)


def test_short_jwt_secret_rejected():
    s = Settings(JWT_SECRET_KEY="tooshort", DATABASE_URL="postgresql+psycopg://x/y")
    assert any("32 characters" in p for p in validate_production_settings(s))


def test_strong_configuration_passes():
    s = Settings(
        JWT_SECRET_KEY="k" * 48,
        AGENT_ENROLLMENT_SECRET="a-real-enrollment-secret",
        FIRST_ADMIN_PASSWORD="a-real-admin-password",
        DATABASE_URL="postgresql+psycopg://dlp:pw@postgres:5432/dlp",
    )
    assert validate_production_settings(s) == []


def test_production_refuses_insecure_startup(monkeypatch):
    """A DLP system must not run in production with default secrets."""
    import app.main as main

    monkeypatch.setattr(main.settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(
        main, "validate_production_settings", lambda _s: ["JWT_SECRET_KEY is still a default value"]
    )
    with pytest.raises(RuntimeError, match="Refusing to start"):
        main.create_app()


# -------------------------------------------------------- security headers --
def test_security_headers_present(client):
    r = client.get("/api/v1/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "Referrer-Policy" in r.headers
    assert r.headers["Cache-Control"] == "no-store"      # API responses not cached


# ------------------------------------------------------------ rate limiting --
def test_login_is_rate_limited(client):
    """Brute-forcing the login endpoint must be throttled."""
    codes = [
        client.post(
            "/api/v1/auth/login",
            data={"username": "attacker@dlpsystem.com", "password": f"guess{i}"},
        ).status_code
        for i in range(14)
    ]
    assert 429 in codes, "expected rate limiting to kick in"
    # Everything before the limit should be a normal auth failure, not a crash.
    assert set(codes) <= {401, 429}


def test_rate_limited_response_has_retry_after(client):
    for i in range(14):
        r = client.post(
            "/api/v1/agent/enroll",
            json={"enrollment_secret": "wrong", "hostname": f"h{i}",
                  "user_email": "admin@dlpsystem.com"},
        )
        if r.status_code == 429:
            assert "Retry-After" in r.headers
            return
    pytest.fail("agent enrollment was never rate limited")


def test_normal_endpoints_are_not_rate_limited(client, admin_token):
    """Ordinary dashboard use must not be throttled."""
    codes = {client.get("/api/v1/roles", headers=_h(admin_token)).status_code for _ in range(30)}
    assert codes == {200}
