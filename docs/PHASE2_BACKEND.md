# Phase 2 — Backend Foundation (Authentication · Database · Docker)

Working FastAPI backend with JWT authentication, the complete PostgreSQL schema (all 14
tables from the Phase 1 design), Alembic migrations, RBAC, audit logging, and a Dockerised
runtime. No placeholders — every endpoint and migration below actually runs (verified with a
14-test suite and a live end-to-end smoke test).

## What was built

**Core (`app/core`)** — `config.py` (env-driven settings), `security.py` (bcrypt hashing +
JWT access/refresh tokens), `logging.py`.

**Database (`app/db`, `app/models`)** — SQLAlchemy 2.0 models for all 14 tables: roles, users,
refresh_tokens, devices, files, classifications, behaviour_events, decisions, policies, alerts,
incidents, audit_logs, models, settings. Enum columns are portable (VARCHAR + CHECK) so the same
migrations run on both PostgreSQL and SQLite. `files` stores metadata only — no raw documents
(privacy by design).

**Migrations (`alembic/`)** — initial migration creates the full schema; `upgrade` and
`downgrade` both verified.

**Auth & RBAC (`app/api`)** — `/auth/login` (OAuth2 password flow), `/auth/refresh` (rotating
refresh tokens with server-side revocation), `/auth/logout`, `/auth/me`. `require_roles(...)`
dependency enforces role-based access; superusers bypass.

**User & role management** — full CRUD on `/users` (admin-only) and `/roles`, with duplicate-email
protection and self-delete protection.

**Cross-cutting** — request-logging middleware, consistent error handling, append-only audit
logging on auth and user actions, Swagger UI at `/docs`, health endpoints at `/health` and
`/api/v1/health`.

**Seeding** — `python -m app.db.seed` idempotently creates the five baseline roles and the first
admin user from environment config.

**Docker** — `backend/Dockerfile`, `backend/entrypoint.sh` (waits for DB → migrates → seeds →
serves), and root `docker-compose.yml` (PostgreSQL 16 + backend).

## Run it — Docker (recommended)

```bash
cp .env.example .env          # then edit secrets
docker compose up --build     # starts postgres + backend
# API:      http://localhost:8000
# Swagger:  http://localhost:8000/docs
```

The backend container automatically applies migrations and seeds the admin user on startup.

## Run it — local dev (no Docker)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export DATABASE_URL="sqlite:///./dlp.db"   # or a postgresql+psycopg URL
export JWT_SECRET_KEY="dev-secret"

alembic upgrade head          # create schema
python -m app.db.seed         # create roles + admin
uvicorn app.main:app --reload # http://127.0.0.1:8000
```

Default admin (change via env): `admin@dlpsystem.com` / `ChangeMe123!`

## Testing steps

```bash
cd backend
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
```

Expected: **14 passed** — covering password/JWT security, login, `/me`, refresh-token rotation,
logout revocation, user CRUD, and RBAC enforcement (non-admin receives 403).

Quick manual check once the server is running:

```bash
# login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -d "username=admin@dlpsystem.com&password=ChangeMe123!"
# use the returned access_token:
curl http://localhost:8000/api/v1/auth/me -H "Authorization: Bearer <TOKEN>"
```

## Verification checklist

- [x] `alembic upgrade head` creates all 14 tables; `downgrade base` reverses cleanly.
- [x] `docker compose up` starts PostgreSQL + backend; entrypoint migrates and seeds automatically.
- [x] Login returns an access + refresh token pair; wrong password returns 401.
- [x] `/auth/me` returns the authenticated user; missing/invalid token returns 401.
- [x] Refresh rotates tokens and revokes the old one; logout revokes the refresh token.
- [x] Admin-only routes reject non-admin users with 403; users can still read their own profile.
- [x] Auth and user actions are written to the append-only `audit_logs` table.
- [x] Swagger UI is served at `/docs`; OpenAPI exposes all endpoints.
- [x] Automated test suite passes (14/14).
