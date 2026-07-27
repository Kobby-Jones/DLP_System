"""Regression tests for settings parsing.

BACKEND_CORS_ORIGINS previously crashed the app at startup when set to an empty
string (as the production compose does, since the UI and API are same-origin
behind Nginx): the field was typed List[str], so pydantic-settings tried to
JSON-decode the value before any validator ran. These tests pin the accepted
forms so that regression can't return.
"""
import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("", []),                                        # production behind Nginx
        ("   ", []),                                     # whitespace only
        ("http://localhost:5173", ["http://localhost:5173"]),
        ("http://a.com,http://b.com", ["http://a.com", "http://b.com"]),
        ("http://a.com, http://b.com ", ["http://a.com", "http://b.com"]),
        ('["http://a.com","http://b.com"]', ["http://a.com", "http://b.com"]),
        ("[not valid json", ["[not valid json"]),        # falls back, does not raise
    ],
)
def test_cors_origins_parsing(raw, expected):
    assert Settings(BACKEND_CORS_ORIGINS=raw).cors_origins == expected


def test_empty_cors_does_not_raise_at_construction(monkeypatch):
    """The exact production case: env var present but empty must not crash."""
    monkeypatch.setenv("BACKEND_CORS_ORIGINS", "")
    settings = Settings()          # previously raised SettingsError
    assert settings.cors_origins == []


def test_app_starts_with_empty_cors(monkeypatch):
    """The app factory must build cleanly with no CORS origins configured."""
    monkeypatch.setenv("BACKEND_CORS_ORIGINS", "")
    from app.main import create_app

    assert create_app() is not None
