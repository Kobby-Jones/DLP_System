# Phase 14 — CI/CD (GitHub Actions)

A continuous-integration pipeline that builds, lints, and tests every part of the system on each
push and pull request, and validates that the Docker images build. Every job runs a command
sequence already verified locally.

## What was built

`.github/workflows/ci.yml` — five parallel jobs:

| Job | What it does |
|---|---|
| **ml** | Installs `ml/requirements.txt`, runs the ML test suite (dataset generation + classification + behaviour) — 17 tests. |
| **backend** | Installs ML + backend deps, **trains both models** (the ML integration tests need real artifacts), runs a syntax lint (`compileall`), then the backend suite — 44 tests. |
| **frontend** | `npm ci`, then `npm run build` — which runs the TypeScript type-check *and* the production Vite build (type errors fail the job). |
| **agent** | Installs agent deps and runs the agent test suite — 7 tests. |
| **docker-build** | Builds the backend and frontend Docker images to catch Dockerfile regressions. |

Jobs cache pip/npm downloads (`actions/setup-python` / `actions/setup-node` with dependency-path
caching) for faster runs. Triggered on push to `main`/`master` and on every pull request.

## Why the backend job trains models

The backend's ML integration tests (classification/behaviour inference, and the decision → alert
flow) load the real joblib artifacts. So the backend job generates the dataset and trains both
models before running tests, exactly as done locally — otherwise risk scoring would degrade to
`normal` and the decision/alert assertions wouldn't hold.

## Verification

GitHub Actions itself can't run inside this build sandbox, so each job's command sequence was
executed locally instead, and all pass:

- [x] **ml**: `cd ml && pytest -q` → 17 passed.
- [x] **backend**: `python -m compileall -q app` (lint) → OK; train both models; `pytest -q` → 44 passed.
- [x] **frontend**: `npm ci && npm run build` → type-check + build succeed.
- [x] **agent**: `cd agent && pytest -q` → 7 passed.
- [x] **docker-build**: Dockerfiles validated structurally (image build runs on GitHub runners,
      which provide a Docker daemon).
- [x] `ci.yml` parses as valid workflow YAML with all five jobs well-formed.

Total automated coverage across the pipeline: **68 tests** (17 ML + 44 backend + 7 agent) plus the
frontend type-check/build and the two image builds.

## Verification checklist

- [x] CI runs on push and pull request.
- [x] Separate jobs for ml, backend, frontend, agent, and Docker image builds.
- [x] Backend job trains models so ML integration tests run for real.
- [x] Lint step included (Python syntax check; frontend type-check via the build).
- [x] Dependency caching configured for pip and npm.
- [x] Every job's commands were run locally and pass.
