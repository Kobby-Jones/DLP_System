# Phase 16 — Documentation

The final phase: a complete documentation set covering installation, deployment, daily use,
development and the API — written for the five different people who need it.

## What was written

| Document | Audience | Contents |
|---|---|---|
| **`INSTALLATION.md`** | Anyone setting up | Docker and manual install, agent rollout to workstations, verification, and a troubleshooting table covering every failure encountered during the build |
| **`DEPLOYMENT.md`** | IT / server admin | Production architecture, server preparation, TLS (Let's Encrypt and internal-CA), backups with a tested restore command, operations table, pre-launch security checklist, scaling notes |
| **`USER_MANUAL.md`** | Firm administrators | Non-technical: what the system does, the five responses, working alerts and incidents, policies, reports, audit logs, roles, and FAQs |
| **`DEVELOPER_GUIDE.md`** | Developers | Request flow, layout and conventions, adding endpoints/migrations/collectors, testing, and a debugging table |
| **`API.md`** | Integrators | All 43 endpoints grouped by resource, the two-token auth model, pagination, error codes, rate limits |
| **`ARCHITECTURE.md`** | Everyone | Consolidated view of the built system and the reasoning behind key decisions |
| **`docs/README.md`** | — | Index of all documentation plus the phase-by-phase build history |

## Accuracy over prose

**`API.md` was generated from the running application's OpenAPI schema**, not written from memory —
the endpoint list, methods, paths and grouping were extracted from `app.openapi()` so the document
cannot drift from the code. It reports 43 endpoints across 14 groups, which is what the application
actually exposes.

Every command in the guides is one that was run during the build. The troubleshooting tables are
populated from real failures encountered and fixed in earlier phases — the CORS startup crash, the
agent pointing at `:8000` in production, `503` from untrained models, collectors disabled for
missing optional dependencies — rather than hypothetical problems.

## Documentation choices worth noting

**The user manual assumes no technical background** and explains *why* the system behaves as it
does, including the point that most alerts have innocent explanations. A supervisor who expects
every alert to be a breach will stop using the system within a fortnight.

**It also states the obligations plainly** — that staff must be told they are monitored, and that
undisclosed monitoring damages trust more than the monitoring itself. That belongs in the manual,
not buried in a policy appendix.

**The developer guide records the two constraints that caused real bugs**: keeping
`data_generation/labels.py` dependency-free so inference doesn't pull in Faker, and keeping training
and serving feature distributions aligned (the `file_count` train/serve skew fixed in Phase 15).
Both are the kind of thing a future maintainer would otherwise rediscover the hard way.

**Housekeeping:** a superseded duplicate Phase 4 document (`PHASE4_DATASETS.md`, an earlier draft)
was removed so the index matches the files on disk.

## Verification

- [x] `API.md` generated from the live OpenAPI schema; 43 endpoints confirmed against the app.
- [x] Every install/deploy command reflects a sequence executed during the build.
- [x] Troubleshooting entries correspond to failures actually encountered and resolved.
- [x] Test counts stated in the guides match the suites: backend 61, agent 21, ML 17 (99 total).
- [x] Documentation index lists every file present in `docs/`; duplicate removed.
- [x] Component READMEs (`backend/`, `frontend/`, `ml/`, `agent/`) and the root README remain the
      entry points and are consistent with these guides.
