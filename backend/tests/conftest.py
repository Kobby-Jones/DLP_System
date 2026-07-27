"""Pytest fixtures: isolated SQLite DB, seeded data, authenticated client."""
from __future__ import annotations

import os
import tempfile
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Configure an isolated database BEFORE importing app modules that read settings.
_db_fd, _db_path = tempfile.mkstemp(suffix=".db")
os.close(_db_fd)
os.environ["DATABASE_URL"] = f"sqlite:///{_db_path}"
os.environ["JWT_SECRET_KEY"] = "test-secret"
os.environ["FIRST_ADMIN_EMAIL"] = "admin@dlpsystem.com"
os.environ["FIRST_ADMIN_PASSWORD"] = "AdminPass123!"

from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.db import seed as seed_module  # noqa: E402
from app.main import app  # noqa: E402

_engine = create_engine(
    os.environ["DATABASE_URL"], connect_args={"check_same_thread": False}
)
_TestSession = sessionmaker(bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False)


@pytest.fixture(scope="session", autouse=True)
def _setup_database() -> Generator[None, None, None]:
    Base.metadata.create_all(_engine)
    # Seed roles + admin using the test session factory.
    seed_module.SessionLocal = _TestSession  # type: ignore[attr-defined]
    with _TestSession() as db:
        roles = seed_module.seed_roles(db)
        seed_module.seed_admin(db, roles)
        seed_module.seed_policies(db)
        db.commit()
    yield
    Base.metadata.drop_all(_engine)
    os.unlink(_db_path)


def _override_get_db() -> Generator:
    db = _TestSession()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_get_db


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def admin_token(client: TestClient) -> str:
    resp = client.post(
        "/api/v1/auth/login",
        data={"username": "admin@dlpsystem.com", "password": "AdminPass123!"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture
def db_session() -> Generator:
    db = _TestSession()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Clear rate-limit counters between tests.

    The limiter keeps in-process state, so without this a test that
    deliberately trips the limit would throttle unrelated tests that log in.
    """
    from app.core.security_middleware import RateLimitMiddleware

    for mw in getattr(app, "user_middleware", []):
        instance = getattr(mw, "cls", None)
        if instance is RateLimitMiddleware:
            break
    # The middleware instance is created per-app; clear via the app's stack.
    stack = getattr(app, "middleware_stack", None)
    node = stack
    while node is not None:
        if isinstance(node, RateLimitMiddleware):
            node._hits.clear()
            break
        node = getattr(node, "app", None)
    yield
