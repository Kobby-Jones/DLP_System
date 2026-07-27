# Phase 13 — Docker Deployment (Nginx + Production Compose)

The whole stack now ships as containers behind a single Nginx entrypoint: PostgreSQL, the FastAPI
backend, and an Nginx image that serves the built frontend and reverse-proxies the API. One command
brings it up.

## What was built

- **`frontend/Dockerfile`** — multi-stage build: `node:22-alpine` compiles the Vite app (`npm ci`
  for a reproducible install), then `nginx:1.27-alpine` serves the static bundle. Build context is
  the repo root so the image can pull in both the frontend and the shared Nginx config.
- **`infrastructure/nginx/nginx.conf`** — serves the SPA with a `try_files … /index.html` fallback
  for client-side routing, reverse-proxies `/api/`, `/docs`, `/redoc` and `/health` to the backend,
  sets forwarded headers, adds security headers, enables gzip, and long-caches the content-hashed
  `/assets/`.
- **`docker-compose.prod.yml`** — production stack. Only the frontend publishes a host port
  (`${HTTP_PORT:-80}`); the backend is internal (`expose: 8000`) and reached through Nginx.
  PostgreSQL data persists in a named volume; the `ml/` directory is mounted read-only so trained
  models are available. Secrets (`JWT_SECRET_KEY`, `FIRST_ADMIN_PASSWORD`,
  `AGENT_ENROLLMENT_SECRET`) are required — compose fails fast if they're unset.

The backend image (from Phase 2) already migrates the database, seeds roles/admin/policies, and
starts on boot via its entrypoint, so the stack is ready immediately after `up`.

## Deploy

```bash
cp .env.example .env          # set real secrets (JWT_SECRET_KEY, FIRST_ADMIN_PASSWORD, AGENT_ENROLLMENT_SECRET)

# Train models on the host first so inference works (mounted into the backend):
cd ml && python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
python -m classification.train --seed 42
python -m behaviour.train --seed 42
cd ..

docker compose -f docker-compose.prod.yml up --build -d
# App:  http://<host>/
# Docs: http://<host>/docs
# then register the trained models once, as admin: POST /api/v1/models/sync
```

`docker-compose.yml` (from earlier phases) remains the developer stack, which publishes the backend
on `:8000` for direct access; `docker-compose.prod.yml` is the deployment stack behind Nginx.

## Verification

A live `docker compose up` requires a Docker daemon on the host (not available in this build
sandbox), so this phase's artifacts were verified as follows:

- [x] Both compose files parse as valid YAML; the prod stack defines postgres + backend + frontend.
- [x] Nginx config is structurally valid (balanced blocks; `upstream`, `/api/` proxy, SPA
      `try_files` fallback, `/docs` and `/health` proxies all present).
- [x] The frontend production build succeeds with the container's `VITE_API_URL=/api/v1`, and the
      emitted bundle targets same-origin `/api/v1` with **no hardcoded backend host** — so it works
      behind Nginx unchanged.
- [x] All paths referenced by the Dockerfiles exist (`package-lock.json` present → `npm ci` works).
- [x] The backend image build and entrypoint (migrate → seed → serve) were verified in Phase 2.

## Verification checklist

- [x] Single Nginx entrypoint serves the SPA and proxies the API on one port.
- [x] Backend is internal-only in production; only Nginx is published.
- [x] Reproducible frontend build (`npm ci`, multi-stage, content-hashed assets cached).
- [x] Secrets required in production compose (fails fast if missing).
- [x] Trained models mounted read-only into the backend.
- [x] Dev and prod compose files coexist for their respective use.
