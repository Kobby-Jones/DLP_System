"""Application configuration.

Settings are read from environment variables (and an optional .env file).
Every value the backend needs is declared here so configuration is centralised
and type-checked at startup.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ---- App ----
    ENVIRONMENT: str = "development"
    API_V1_PREFIX: str = "/api/v1"
    PROJECT_NAME: str = "DLP System"

    # ---- Database ----
    # Full SQLAlchemy URL. Defaults to a local SQLite file so the app is runnable
    # out of the box; production supplies a PostgreSQL URL via the environment.
    DATABASE_URL: str = "sqlite:///./dlp.db"

    # ---- Auth / Security ----
    JWT_SECRET_KEY: str = "change_me_to_a_long_random_string"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ---- CORS ----
    # Declared as a raw string on purpose. If this were typed `List[str]`,
    # pydantic-settings would try to JSON-decode the environment value *before*
    # any validator runs, so an empty or comma-separated value (e.g. the
    # same-origin production deployment behind Nginx, which needs no CORS at
    # all) would crash the app at startup. Parsing happens in `cors_origins`.
    BACKEND_CORS_ORIGINS: str = "http://localhost:5173"

    # ---- Agent enrollment ----
    AGENT_ENROLLMENT_SECRET: str = "change_me"

    # ---- Default admin (seeded on first run) ----
    FIRST_ADMIN_EMAIL: str = "admin@dlpsystem.com"
    FIRST_ADMIN_PASSWORD: str = "ChangeMe123!"
    FIRST_ADMIN_NAME: str = "System Administrator"

    # ---- ML ----
    # Path to the importable `ml` package (containing classification/, behaviour/).
    # Empty => derived as <repo_root>/ml relative to the backend source tree.
    ML_PACKAGE_DIR: str = ""
    # Directory holding the trained joblib artifacts. Empty/nonexistent => <ml>/artifacts.
    ML_ARTIFACTS_DIR: str = ""

    @property
    def cors_origins(self) -> List[str]:
        """Allowed CORS origins.

        Accepts an empty value (no cross-origin access needed — the production
        stack serves the UI and API from the same origin via Nginx), a
        comma-separated list, or a JSON array.
        """
        raw = (self.BACKEND_CORS_ORIGINS or "").strip()
        if not raw:
            return []
        if raw.startswith("["):
            try:
                parsed = json.loads(raw)
                return [str(o).strip() for o in parsed if str(o).strip()]
            except json.JSONDecodeError:
                pass
        return [o.strip() for o in raw.split(",") if o.strip()]


# Placeholder values that must never reach production.
_INSECURE_DEFAULTS = {
    "change_me",
    "change_me_to_a_long_random_string",
    "ChangeMe123!",
    "dev-secret",
    "secret",
}


def validate_production_settings(s: "Settings") -> list[str]:
    """Return a list of production misconfigurations (empty when safe).

    Kept as a pure function so it is testable and so non-production runs can log
    warnings without refusing to start.
    """
    problems: list[str] = []
    if s.JWT_SECRET_KEY in _INSECURE_DEFAULTS:
        problems.append("JWT_SECRET_KEY is still a default value")
    elif len(s.JWT_SECRET_KEY) < 32:
        problems.append("JWT_SECRET_KEY is shorter than 32 characters")
    if s.AGENT_ENROLLMENT_SECRET in _INSECURE_DEFAULTS:
        problems.append("AGENT_ENROLLMENT_SECRET is still a default value")
    if s.FIRST_ADMIN_PASSWORD in _INSECURE_DEFAULTS:
        problems.append("FIRST_ADMIN_PASSWORD is still a default value")
    if s.DATABASE_URL.startswith("sqlite"):
        problems.append("DATABASE_URL points at SQLite; use PostgreSQL in production")
    return problems


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()


settings = get_settings()
