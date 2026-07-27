# Developer Guide

For anyone extending or maintaining the codebase.

---

## Getting set up

Four components, each with its own virtual environment. See `INSTALLATION.md` for the full
walkthrough; the short version:

```bash
# ML first — the backend's tests need trained models
cd ml && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m classification.train --seed 42 && python -m behaviour.train --seed 42

cd ../backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL="sqlite:///./dlp.db" JWT_SECRET_KEY="dev-secret"
alembic upgrade head && python -m app.db.seed && uvicorn app.main:app --reload

cd ../frontend && npm install && npm run dev
```

---

## How a request flows

Understanding one path explains most of the system — an event arriving from an agent:

```
POST /agent/events
  → agent.py router            validates the batch, authenticates the device token
  → BehaviourEvent persisted   raw activity recorded
  → decision_service           derives sensitivity, scores behaviour (Isolation Forest)
  → policy_engine              matches priority-ordered policies → response
  → Decision persisted         event → policy → response, with a reason
  → alert_engine               warn/alert/block become an Alert (+ Incident)
  → audit_service              records that the batch was ingested
```

Everything is committed in one transaction, so an event never exists without its decision.

---

## Layout and conventions

```
backend/app/
├── core/        config, security (JWT/hashing), middleware, logging
├── db/          engine, session, declarative base, seeding
├── models/      SQLAlchemy ORM — one module per area, enums in enums.py
├── schemas/     Pydantic request/response models
├── api/
│   ├── deps.py       get_current_user, require_roles(...)
│   ├── deps_agent.py get_current_device (agent tokens)
│   └── v1/routers/   one router per resource
├── services/    business logic — routers stay thin
└── ml/          loader for the trained artifacts
```

**Rules that keep the codebase coherent:**

- **Routers are thin.** Validation and HTTP concerns in the router; logic in a service. If a router
  grows past simple orchestration, extract a service.
- **Services take a `Session` and don't commit.** The caller owns the transaction, so several
  services can compose atomically.
- **Enums live in `models/enums.py`** and are shared by ORM and schemas — never redefine string
  literals.
- **Columns use portable enums** (`str_enum` in `db/base_class.py`), rendering as VARCHAR + CHECK
  so migrations run identically on PostgreSQL and SQLite.
- **Never store document contents.** Files are metadata plus a SHA-256 hash. This is a design
  constraint, not a preference.

---

## Adding an endpoint

1. Schema in `app/schemas/`.
2. Logic in `app/services/` (a function taking `db: Session`).
3. Router in `app/api/v1/routers/`, guarded with `require_roles(...)`.
4. Register it in `app/api/v1/router.py`.
5. Audit anything that changes state: `audit_service.record(db, action="thing.update", ...)`.
6. Test it in `backend/tests/`.

## Changing the database

```bash
# edit the model, then:
alembic revision --autogenerate -m "add x to y"
# review the generated file — autogenerate is a starting point, not an oracle
alembic upgrade head
alembic downgrade -1     # confirm the downgrade works too
```

Never edit an applied migration; add a new one.

## Working on the ML models

```
ml/
├── data_generation/   Faker generators (labels.py is dependency-free by design)
├── classification/    TF-IDF + SVM / Random Forest
├── behaviour/         Isolation Forest + risk banding
└── artifacts/         trained .joblib + metrics JSON
```

Retrain, then restart the backend and call `POST /models/sync` to register the new metrics.

**Two constraints worth knowing before you change anything here:**

1. **`data_generation/labels.py` must stay dependency-free.** The backend imports the label
   constants for inference; pulling Faker into that path would drag data-generation dependencies
   into production.
2. **Keep training and serving features aligned.** The agent must emit the same feature
   distribution the model was trained on. This was a real bug: the agent emitted one event per file,
   pinning `file_count` to 1, while training data had anomalies averaging 117 files — the model's
   strongest feature was dead in production. Fixed by burst aggregation in `agent/src/agent.py`. If
   you add a feature, add it to the generator, the model, *and* the agent.

## Frontend

```
frontend/src/
├── api/        axios client (token refresh) + service functions
├── context/    Auth, Theme
├── hooks/      TanStack Query hooks
├── components/ layout + ui/ primitives
└── routes/     one file per page
```

Add a page: service function in `api/` → hook in `hooks/queries.ts` → page in `routes/` → route in
`App.tsx` → nav entry in `Sidebar.tsx`. Types in `lib/types.ts` mirror the backend schemas — keep
them in step.

## Agent

```
agent/src/
├── collectors/   one per monitored surface; each implements poll() -> list[Event]
├── agent.py      orchestration + burst aggregation
├── runner.py     shared startup for console/service/tray
├── service.py    Windows Service
└── tray.py       system-tray app
```

New collector: subclass `Collector`, implement `poll()`, set `available` honestly (disable rather
than crash when a dependency is missing), and register it in `Agent._build_collectors`. A collector
must never raise into the loop — the orchestrator catches, but degrade deliberately.

---

## Testing

```bash
cd ml       && pytest -q     # 17 — generation, classification, behaviour
cd backend  && pytest -q     # 61 — auth, RBAC, ML integration, policy, alerts, audit, hardening
cd agent    && pytest -q     # 21 — collectors, orchestration, aggregation, deployment config
cd frontend && npm run build # type-check + production build
```

**99 automated tests.** CI runs all of it plus Docker image builds on every push
(`.github/workflows/ci.yml`).

Notes:
- Backend tests need trained models — the ML integration tests load real artifacts, not mocks.
- `tests/conftest.py` uses an isolated SQLite database per session and clears rate-limit state
  between tests (in-process counters would otherwise leak across tests).
- Prefer testing through the API with `TestClient` over mocking internals; it catches wiring bugs
  that unit tests miss.

---

## Debugging notes

| Symptom | Where to look |
|---|---|
| Backend won't start | Configuration. `pydantic-settings` parses complex types *before* validators run — that's why `BACKEND_CORS_ORIGINS` is a `str` with a parsing property rather than a `List[str]`. |
| Predictions return 503 | Models not trained, or `ML_ARTIFACTS_DIR` wrong. |
| Everything scores "normal" | Usually correct. Check the feature vector actually sent — channel (`usb`/`cloud`) moves risk far more than volume alone. |
| Agent sends nothing | Collector availability is logged at startup; missing optional deps disable collectors silently by design. |
| Tests pass locally, fail in CI | CI trains models fresh; a stale local artifact may differ. |

---

## Conventions

- Type hints everywhere; `from __future__ import annotations` at the top of Python modules.
- Docstrings explain *why*, not *what* — the code says what.
- Commits: `type: short imperative summary` (`fix: parse empty CORS origins without crashing`).
- Never commit `.env`, `*.joblib`, datasets, or `node_modules` — all git-ignored.
- Keep dependency versions pinned; the backend and `ml/` **must** pin identical
  scikit-learn/numpy versions or joblib unpickling breaks across the boundary.
