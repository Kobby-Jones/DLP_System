# Backend (FastAPI)

Core API: authentication (JWT), RBAC, the full database schema + migrations, audit logging,
and user/role management. ML inference, policy engine, alerting and reporting arrive in later
phases (7, 9–12).

## Quick start (local)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL="sqlite:///./dlp.db"
export JWT_SECRET_KEY="dev-secret"
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --reload
```
Swagger: http://127.0.0.1:8000/docs · Default admin: `admin@dlpsystem.com` / `ChangeMe123!`

## Tests
```bash
pytest -q
```

## Layout
`app/core` (config/security/logging) · `app/db` (engine/session/base/seed) ·
`app/models` (ORM, one module per area) · `app/schemas` (Pydantic) ·
`app/api/v1/routers` (auth, users, roles, health) · `app/services` (user, audit) ·
`alembic/` (migrations) · `tests/` (pytest).

See `../docs/PHASE2_BACKEND.md` for the full write-up.
