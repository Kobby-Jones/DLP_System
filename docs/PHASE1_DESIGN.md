# Phase 1 — Project Planning, Architecture & Design

**Project:** ML-Based Data Loss Prevention System for Small Accounting Firms
**Document status:** Design baseline (no code in this phase — this is the blueprint every later phase is built against)
**Source of truth:** The submitted project proposal (UMaT). This document does not add, remove, or redesign any proposal feature; it only makes the design concrete and buildable.

---

## 1. Project Planning

### 1.1 What we are building

A centralised, ML-driven DLP system that protects sensitive accounting documents by combining **two-stage decision logic**: first classify a document's sensitivity, then — only if it is sensitive — assess whether the user's behaviour around it is anomalous, and finally apply a policy response (allow, log, warn, alert, or block). This mirrors the flowchart in the proposal (Figure 3.4) and its stated design goal of *not* blocking every sensitive-file action, only risky ones.

### 1.2 Objectives (traceability to the proposal)

| # | Proposal objective | Where it is realised in this system |
|---|---|---|
| O1 | Document classification (sensitive vs non-sensitive accounting docs) | Document Classification module (TF-IDF + SVM + Random Forest), Phases 4–5, 7 |
| O2 | Behavioural analytics profiling normal activity, flagging anomalies | Behaviour Analytics module (Isolation Forest), Phases 4, 6, 7 |
| O3 | Monitoring + response for email, cloud upload, clipboard, printing, USB | Endpoint Agent + Policy/Alert engines, Phases 8–10 |
| O4 | Evaluation (accuracy, false-positive rate, detection rate, response time) | Model Management + Reporting, Phases 5–6, 12 |

### 1.3 Success criteria (what "done" means to examiners)

- Every module in the proposal exists and works end to end (no stubs).
- A live demo can: log in → run a document through classification → send a behaviour event → watch the policy engine decide → see an alert appear on the dashboard → view the immutable audit trail.
- Models are trained on generated synthetic data with reported metrics (confusion matrix, precision/recall/F1) surfaced in the UI.
- The whole system starts with one `docker compose up` and is reachable behind Nginx.

### 1.4 Constraints & assumptions

- **No real client data.** All training/demo data is synthetic (Faker). This is a proposal requirement, not a shortcut.
- **Privacy by design.** The central backend stores *event metadata, sensitivity labels, risk scores, hashes, alerts and audit logs* — **not** raw client documents. Classification runs on transient content that is discarded after a label is produced. This follows the proposal (§2.7) and keeps the system defensible to examiners.
- **Small-firm scale.** Target 10–50 users; the design favours clarity and low operating overhead over enterprise-scale horizontal scaling.
- **OS realism for the agent.** Some endpoint events (email attachment interception, deep clipboard hooks) are OS-restricted. Where a raw hook is impractical, we implement the closest realistic alternative (e.g. monitored folders for "cloud upload", a print-spooler watcher, a USB mount watcher) and document the limitation. Detail lands in Phase 8; the architecture below already accommodates it.

---

## 2. System Architecture

### 2.1 High-level view

The system is a **centralised monitoring-and-response architecture** (proposal Figure 3.1). Endpoints run a lightweight agent that captures activity and ships event metadata to a FastAPI core. The core classifies document sensitivity, scores behaviour, evaluates policy, then logs, alerts, or instructs a block. Administrators work entirely through a React dashboard.

```
┌─────────────────────┐        ┌──────────────────────────────────────────────┐
│  Staff Workstations │        │                  CORE BACKEND (FastAPI)         │
│                     │        │                                                 │
│  ┌───────────────┐  │  REST  │  ┌────────────┐   ┌──────────────────────────┐ │
│  │ Endpoint Agent│──┼───────▶│  │ Ingest API │──▶│  ML Inference Service     │ │
│  │  (file/USB/   │  │ HTTPS  │  │(events,scan)│   │  ├ Document Classifier    │ │
│  │  clipboard/   │  │  JWT   │  └────────────┘   │  │   (TF-IDF→SVM/RF)       │ │
│  │  print/upload)│  │        │        │          │  └ Behaviour Detector      │ │
│  └───────────────┘  │        │        ▼          │      (Isolation Forest)    │ │
└─────────────────────┘        │  ┌────────────┐   └──────────────────────────┘ │
                               │  │  Policy    │◀────────────┘                   │
┌─────────────────────┐        │  │  Engine    │──▶ Alert Engine ──▶ Alerts      │
│   Administrator      │  REST  │  └────────────┘         │                       │
│  ┌───────────────┐  │ HTTPS  │        │                 ▼                       │
│  │ React Dashboard│─┼───────▶│        └──────▶ Audit Logger (append-only)      │
│  │ (alerts, logs, │  │  JWT   │                          │                       │
│  │  policies,     │  │        │                          ▼                       │
│  │  reports,      │  │        │              ┌──────────────────────┐           │
│  │  model perf.)  │  │        │              │  PostgreSQL           │           │
│  └───────────────┘  │        │              │  (metadata, no raw    │           │
└─────────────────────┘        │              │   documents)          │           │
                               │              └──────────────────────┘           │
                               └──────────────────────────────────────────────┘
        All external traffic terminates at Nginx (TLS, rate limiting, reverse proxy).
```

### 2.2 Components (proposal §3.3.2)

1. **Endpoint Agent** — lightweight desktop process; captures file access, clipboard, USB insertion, printing, file copy, monitored-folder cloud uploads, email attachments (where practical); posts events to the backend.
2. **Document Classification module** — extracts text, vectorises with TF-IDF, predicts class + sensitivity using SVM and Random Forest (with model comparison).
3. **Behaviour Analytics module** — Isolation Forest over activity features (user, role, time, action, channel, device, file count, size, sensitivity score, recent behaviour) → Normal / Suspicious / High Risk.
4. **Policy Engine** — combines sensitivity + behaviour score + risk level + role + action + destination against configurable policies → Allow / Log / Warn / Alert / Block.
5. **Alert Engine** — turns block/alert decisions into alerts, feeds incidents.
6. **Audit Logger** — append-only record of every action, decision, alert and response.
7. **Admin Dashboard** — monitoring, live events, alerts, incidents, policies, users, reports, audit logs, model performance, settings, dark mode, responsive.

### 2.3 The two-stage decision flow (the heart of the system)

```
User action ─▶ Agent captures event ─▶ Classify document
                                             │
                        ┌────────────────────┴────────────────────┐
                   NON-SENSITIVE                              SENSITIVE
                        │                                         │
                   Allow + Log                          Score behaviour (Isolation Forest)
                                                                  │
                                          ┌───────────────────────┴───────────────────┐
                                       NORMAL                                    ANOMALOUS
                                          │                                          │
                                     Allow + Log                    Policy Engine → Block / Alert
                                                                    → Log incident → Admin reviews
```

The **Policy Engine generalises** this flow: rather than hard-coding "anomalous ⇒ block", it evaluates configurable policies over (sensitivity, risk level, role, action, destination) and selects one of Allow / Log / Warn / Alert / Block. The default policy set reproduces the proposal's flowchart exactly; admins can tune it without code changes.

### 2.4 Deployment topology

Single-host Docker Compose for the demo/prototype: `nginx` (TLS + reverse proxy) → `frontend` (static build) and `backend` (FastAPI/uvicorn) → `postgres`. ML artifacts are baked into (or mounted alongside) the backend image and loaded via joblib. Agents are distributed as a standalone build and talk to the backend over HTTPS. Cloud hosting (GCP/AWS) is an optional lift-and-shift of the same compose stack.

---

## 3. Folder Structure (enterprise monorepo)

```
dlp-system/
├── README.md
├── .gitignore
├── .env.example                 # every env var the stack reads (documented)
├── LICENSE
├── docker-compose.yml           # (Phase 2/13) full stack orchestration
│
├── backend/                     # FastAPI application (Phase 2, 7, 9–12)
│   ├── app/
│   │   ├── main.py              # app factory, router mounting, middleware
│   │   ├── core/                # config, security (JWT/hashing), logging, deps
│   │   ├── db/                  # engine, session, base, init
│   │   ├── models/              # SQLAlchemy ORM models (one per table)
│   │   ├── schemas/             # Pydantic request/response models
│   │   ├── api/v1/              # routers grouped by module (auth, users, ...)
│   │   ├── services/            # business logic (policy engine, alerting, ...)
│   │   ├── ml/                  # inference wrappers loading joblib artifacts
│   │   └── tasks/               # background tasks (retraining, batch scoring)
│   ├── alembic/                 # migrations
│   ├── tests/                   # unit + API tests
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/                    # React + TS + Vite dashboard (Phase 3, 12)
│   ├── src/
│   │   ├── main.tsx / App.tsx
│   │   ├── routes/              # pages: Login, Dashboard, Alerts, Policies, ...
│   │   ├── components/          # reusable UI (charts, tables, layout, theme)
│   │   ├── api/                 # Axios client + React Query hooks
│   │   ├── store/               # auth/session state
│   │   └── lib/                 # helpers, types
│   ├── index.html
│   ├── package.json
│   ├── tailwind.config.ts
│   ├── vite.config.ts
│   └── Dockerfile
│
├── ml/                          # ML pipeline (Phase 4–6)
│   ├── data_generation/         # Faker-based synthetic dataset generators
│   ├── datasets/                # generated CSV/JSONL (git-ignored)
│   ├── classification/          # TF-IDF + SVM + Random Forest training/eval
│   ├── behaviour/               # Isolation Forest training/eval
│   ├── pipeline/                # train/test/evaluate/save/load/retrain orchestration
│   ├── artifacts/               # persisted .joblib models + metrics (git-ignored)
│   ├── requirements.txt
│   └── README.md
│
├── agent/                       # lightweight desktop endpoint agent (Phase 8)
│   ├── src/
│   │   ├── collectors/          # file, clipboard, usb, print, upload watchers
│   │   ├── transport/           # REST client, buffering, retry
│   │   └── main.py
│   ├── requirements.txt
│   └── README.md
│
├── infrastructure/              # deployment (Phase 13–15)
│   ├── nginx/                   # nginx.conf, TLS config
│   ├── docker/                  # shared/base Dockerfiles if needed
│   └── env/                     # environment templates (prod/dev)
│
├── docs/                        # documentation (Phase 16 + this file)
│   ├── PHASE1_DESIGN.md         # ← this document
│   ├── ARCHITECTURE.md
│   ├── API.md
│   ├── DEPLOYMENT.md
│   ├── INSTALLATION.md
│   ├── DEVELOPER_GUIDE.md
│   └── USER_MANUAL.md
│
├── scripts/                     # dev/ops helper scripts (seed, migrate, backup)
│
├── tests/                       # cross-cutting integration/e2e tests
│
└── .github/workflows/           # CI/CD pipelines (Phase 14)
```

Empty directories carry a short `README.md` describing their purpose and the phase that populates them (git does not track empty folders).

---

## 4. Database Design (PostgreSQL, SQLAlchemy ORM)

The schema covers every table named in the proposal: Users, Roles, Policies, Files, Classifications, Behaviour Events, Audit Logs, Alerts, Incidents, Devices, Models, Settings. Two supporting tables — `decisions` (policy-evaluation results) and `refresh_tokens` (JWT rotation) — make the audit trail and auth complete.

### 4.1 Entity-relationship diagram

```mermaid
erDiagram
    ROLES ||--o{ USERS : "has"
    USERS ||--o{ DEVICES : "assigned"
    USERS ||--o{ BEHAVIOUR_EVENTS : "generates"
    USERS ||--o{ AUDIT_LOGS : "acts"
    USERS ||--o{ REFRESH_TOKENS : "owns"
    DEVICES ||--o{ BEHAVIOUR_EVENTS : "source"
    DEVICES ||--o{ FILES : "seen_on"
    FILES ||--o{ CLASSIFICATIONS : "classified_as"
    FILES ||--o{ BEHAVIOUR_EVENTS : "referenced_by"
    MODELS ||--o{ CLASSIFICATIONS : "produced"
    MODELS ||--o{ DECISIONS : "scored"
    BEHAVIOUR_EVENTS ||--o| DECISIONS : "evaluated_into"
    CLASSIFICATIONS ||--o| DECISIONS : "informs"
    POLICIES ||--o{ DECISIONS : "matched_by"
    DECISIONS ||--o{ ALERTS : "raises"
    INCIDENTS ||--o{ ALERTS : "groups"
    USERS ||--o{ INCIDENTS : "assigned_to"

    ROLES { int id PK }
    USERS { int id PK }
    DEVICES { int id PK }
    FILES { int id PK }
    CLASSIFICATIONS { int id PK }
    BEHAVIOUR_EVENTS { int id PK }
    DECISIONS { int id PK }
    POLICIES { int id PK }
    ALERTS { int id PK }
    INCIDENTS { int id PK }
    AUDIT_LOGS { int id PK }
    MODELS { int id PK }
    SETTINGS { int id PK }
    REFRESH_TOKENS { int id PK }
```

### 4.2 Table definitions

**roles** — RBAC roles.

| column | type | notes |
|---|---|---|
| id | PK | |
| name | varchar unique | admin, supervisor, accountant, staff, auditor |
| description | text | |
| created_at | timestamptz | |

**users**

| column | type | notes |
|---|---|---|
| id | PK | |
| email | varchar unique, indexed | login identity |
| full_name | varchar | |
| hashed_password | varchar | bcrypt/argon2 hash only |
| role_id | FK → roles.id | |
| is_active | bool | |
| is_superuser | bool | |
| last_login_at | timestamptz null | |
| created_at / updated_at | timestamptz | |

**devices** — enrolled endpoints running the agent.

| column | type | notes |
|---|---|---|
| id | PK | |
| hostname | varchar | |
| os / os_version | varchar | drives agent capability matrix |
| agent_version | varchar | |
| mac_address | varchar null | |
| assigned_user_id | FK → users.id null | |
| enrollment_token | varchar unique | agent auth bootstrap |
| status | enum | pending / enrolled / revoked |
| last_seen_at | timestamptz | heartbeat |
| created_at | timestamptz | |

**files** — metadata only; **no raw content stored** (privacy by design).

| column | type | notes |
|---|---|---|
| id | PK | |
| file_hash | char(64) indexed | SHA-256, dedup key |
| file_name / file_extension | varchar | |
| size_bytes | bigint | |
| source_path | text | path on endpoint |
| device_id | FK → devices.id null | |
| owner_user_id | FK → users.id null | |
| first_seen_at / last_seen_at | timestamptz | |

**classifications** — one row per classification run on a file.

| column | type | notes |
|---|---|---|
| id | PK | |
| file_id | FK → files.id | |
| model_id | FK → models.id | which classifier produced this |
| predicted_class | enum | payroll, tax, invoice, financial_statement, bank_statement, client_records, administrative, unknown |
| sensitivity_label | enum | sensitive / non_sensitive |
| confidence | float | |
| class_probabilities | jsonb | full per-class distribution |
| classified_at | timestamptz | |

**behaviour_events** — raw activity captured by the agent.

| column | type | notes |
|---|---|---|
| id | PK | |
| user_id | FK → users.id | |
| device_id | FK → devices.id | |
| file_id | FK → files.id null | if the event concerns a file |
| action | enum | file_access, clipboard, usb_insert, print, file_copy, cloud_upload, email_attachment |
| channel | varchar | e.g. usb, email, cloud, printer, local |
| file_count | int | |
| total_size_bytes | bigint | |
| sensitivity_score | float | derived from classification |
| features | jsonb | full feature vector (time, recent-behaviour counts, etc.) |
| occurred_at / received_at | timestamptz | |

**decisions** — policy-engine output; the audit spine linking event → classification → policy → response.

| column | type | notes |
|---|---|---|
| id | PK | |
| behaviour_event_id | FK → behaviour_events.id | |
| classification_id | FK → classifications.id null | |
| behaviour_model_id | FK → models.id null | Isolation Forest used |
| matched_policy_id | FK → policies.id null | |
| risk_level | enum | normal / suspicious / high_risk |
| final_response | enum | allow / log / warn / alert / block |
| reason | text | human-readable justification |
| decided_at | timestamptz | |

**policies** — configurable rules the engine evaluates.

| column | type | notes |
|---|---|---|
| id | PK | |
| name | varchar | |
| description | text | |
| priority | int | lower = evaluated first |
| is_active | bool | |
| conditions | jsonb | {sensitivity, risk_level, role, action, destination} matchers |
| response | enum | allow / log / warn / alert / block |
| created_by | FK → users.id | |
| created_at / updated_at | timestamptz | |

**alerts**

| column | type | notes |
|---|---|---|
| id | PK | |
| decision_id | FK → decisions.id | |
| incident_id | FK → incidents.id null | |
| severity | enum | low / medium / high / critical |
| title / message | varchar / text | |
| status | enum | open / acknowledged / resolved / dismissed |
| assigned_to | FK → users.id null | |
| created_at / updated_at | timestamptz | |

**incidents** — groups related alerts for investigation.

| column | type | notes |
|---|---|---|
| id | PK | |
| title / description | varchar / text | |
| severity | enum | |
| status | enum | open / investigating / contained / closed |
| opened_by / assigned_to | FK → users.id | |
| opened_at / closed_at | timestamptz | |

**audit_logs** — append-only; never updated or deleted.

| column | type | notes |
|---|---|---|
| id | PK | |
| actor_user_id | FK → users.id null | null when actor is system/agent |
| actor_type | enum | user / system / agent |
| action | varchar | e.g. policy.update, alert.acknowledge |
| entity_type / entity_id | varchar / int | target of the action |
| ip_address / user_agent | varchar null | |
| metadata | jsonb | before/after or context |
| created_at | timestamptz indexed | |

**models** — registry of trained ML artifacts.

| column | type | notes |
|---|---|---|
| id | PK | |
| name | varchar | |
| model_type | enum | document_classifier / behaviour_detector |
| algorithm | enum | svm / random_forest / isolation_forest / tfidf_svm / tfidf_rf |
| version | varchar | |
| artifact_path | text | joblib location |
| metrics | jsonb | accuracy, precision, recall, f1, confusion_matrix |
| is_active | bool | one active per type |
| trained_at | timestamptz | |
| created_by | FK → users.id null | |

**settings** — key/value app configuration editable from the UI.

| column | type | notes |
|---|---|---|
| id | PK | |
| key | varchar unique | |
| value | jsonb | |
| category | varchar | |
| description | text | |
| updated_by | FK → users.id null | |
| updated_at | timestamptz | |

**refresh_tokens** — supports JWT rotation/logout.

| column | type | notes |
|---|---|---|
| id | PK | |
| user_id | FK → users.id | |
| token_hash | varchar indexed | |
| expires_at | timestamptz | |
| revoked | bool | |
| created_at | timestamptz | |

### 4.3 Indexing & integrity notes

- Indexes on `users.email`, `files.file_hash`, `behaviour_events.occurred_at`, `audit_logs.created_at`, `alerts.status`, `decisions.decided_at` (dashboard and reporting query paths).
- `audit_logs` is treated as append-only at the application layer (no update/delete routes).
- All timestamps `timestamptz` (UTC); enums implemented as PostgreSQL enums or constrained varchars via SQLAlchemy.
- Alembic owns all schema changes from Phase 2 onward.

---

## 5. API Design (FastAPI, REST, `/api/v1`, JWT + RBAC, Swagger at `/docs`)

Auth uses a short-lived **access token** + rotating **refresh token**. Every route declares required role(s) via a FastAPI dependency; RBAC is enforced centrally.

| Group | Method & path | Purpose | Min role |
|---|---|---|---|
| Auth | `POST /auth/login` | issue access+refresh | public |
| | `POST /auth/refresh` | rotate tokens | authenticated |
| | `POST /auth/logout` | revoke refresh | authenticated |
| | `GET /auth/me` | current user profile | authenticated |
| Users | `GET/POST /users`, `GET/PATCH/DELETE /users/{id}` | user management | admin |
| Roles | `GET /roles` | list roles | supervisor |
| Devices/Agent | `POST /agent/enroll` | enroll endpoint via token | agent token |
| | `POST /agent/heartbeat` | liveness | agent |
| | `POST /agent/events` | bulk behaviour-event ingest | agent |
| | `GET/PATCH /devices`, `/devices/{id}` | manage endpoints | admin |
| Files/Classification | `POST /files/scan` | classify content/metadata → label | agent/service |
| | `GET /files`, `GET /files/{id}` | browse file metadata | supervisor |
| | `GET /classifications` | classification history | supervisor |
| Behaviour | `GET /behaviour/events` | query events | supervisor |
| | `GET /behaviour/events/{id}` | event detail + decision | supervisor |
| Policies | `GET/POST /policies`, `GET/PATCH/DELETE /policies/{id}` | manage rules | admin |
| | `POST /policies/evaluate` | evaluate a candidate event (internal) | service |
| Decisions | `GET /decisions`, `GET /decisions/{id}` | audit spine query | supervisor |
| Alerts | `GET /alerts`, `PATCH /alerts/{id}` | list / acknowledge / resolve | supervisor |
| Incidents | `GET/POST /incidents`, `GET/PATCH /incidents/{id}` | investigation lifecycle | supervisor |
| Audit | `GET /audit-logs` | immutable trail (filter/paginate) | auditor/admin |
| Reports | `GET /reports/summary`, `/reports/alerts`, `/reports/behaviour`, `GET /reports/export` | analytics + export | supervisor |
| Models | `GET /models`, `POST /models/{type}/train`, `POST /models/{id}/activate`, `GET /models/{id}/metrics` | model lifecycle | admin |
| Predict | `POST /predict/classify`, `POST /predict/behaviour` | direct inference | service |
| Dashboard | `GET /dashboard/stats`, `GET /dashboard/live-events` | KPIs + feed | supervisor |
| Settings | `GET /settings`, `PUT /settings/{key}` | app config | admin |
| Health | `GET /health` | liveness/readiness | public |

Conventions: cursor/offset pagination on list endpoints, Pydantic validation on every body, consistent error envelope, request/response logging middleware, rate limiting on `/auth/*` and `/agent/*`.

---

## 6. Technology Decisions

Every choice below matches the proposal's stack (Table 1.1) and prompt; the rationale is what we'll defend to examiners.

| Layer | Choice | Why |
|---|---|---|
| Backend framework | **FastAPI** | Async, first-class Pydantic validation, auto Swagger — fast to demo, easy to document. |
| ORM / DB | **SQLAlchemy + PostgreSQL + Alembic** | Mature ORM, JSONB for flexible feature/metric storage, versioned migrations for a defensible schema history. |
| Auth | **JWT (access+refresh) + bcrypt/argon2 + RBAC** | Stateless auth suited to agent + dashboard clients; role gating matches the proposal's user/admin separation. |
| Doc classification | **TF-IDF → SVM & Random Forest** | Lightweight, explainable, trains on modest data — the proposal explicitly prefers these over heavy LLM pipelines for interpretability. |
| Behaviour analytics | **Isolation Forest** | Unsupervised outlier detection; no large labelled attack set required — ideal for small firms (proposal §2.5). |
| Text processing | **spaCy + pandas + numpy** | Preprocessing, entity extraction, feature engineering. |
| Synthetic data | **Faker** | Generates realistic accounting docs + behaviour without touching real client data (ethics requirement). |
| Persistence of models | **joblib** | Standard scikit-learn artifact serialisation; loaded by the backend inference layer. |
| Frontend | **React + TypeScript + Vite + Tailwind + React Router + React Query + Axios + Recharts** | Type-safe SPA, fast dev server, server-state caching for live dashboards, charts for model metrics. |
| Deployment | **Docker + Compose + Nginx + GitHub Actions + Ubuntu** | Reproducible one-command startup; TLS/reverse proxy/rate limiting at the edge; automated CI/CD. |

**Deviations from the proposal:** none. Two *additions* that don't change scope — a `decisions` table (makes the audit trail complete and traceable) and `refresh_tokens` (secure JWT rotation). Both serve stated requirements (audit logging, security) rather than adding features.

---

## 7. Development Roadmap

Sixteen phases, built and verified one at a time. Each phase is only started after explicit approval, and must be fully working before the next begins.

| Phase | Deliverable | Depends on | Done when |
|---|---|---|---|
| 1 | Planning, architecture, folder structure, DB & API design, roadmap *(this doc)* | — | Design reviewed & approved |
| 2 | Backend foundation: auth, DB, migrations, Docker | 1 | Login works; migrations apply; container runs |
| 3 | React frontend: auth + dashboard layout | 2 | Log in via UI; protected routes; dark mode |
| 4 | ML dataset generator (synthetic docs + behaviour) | 1 | Datasets generate reproducibly |
| 5 | Document classification model (TF-IDF+SVM+RF, metrics) | 4 | Models trained; confusion matrix + P/R/F1 reported |
| 6 | Behaviour analytics model (Isolation Forest) | 4 | Model flags Normal/Suspicious/High-Risk |
| 7 | Backend ML integration (inference + model registry) | 2,5,6 | `/predict/*` returns live labels/scores |
| 8 | Endpoint agent (collectors + transport) | 2,7 | Agent enrolls and streams real events |
| 9 | Policy engine | 7 | Configurable Allow/Log/Warn/Alert/Block decisions |
| 10 | Alert engine | 9 | Alerts raised, routed, acknowledgeable |
| 11 | Audit logs | 2,9 | Every action/decision immutably logged |
| 12 | Reports | 10,11 | Dashboard analytics + export |
| 13 | Docker deployment (Nginx, prod compose) | 2,3 | `docker compose up` serves full stack behind Nginx |
| 14 | CI/CD (GitHub Actions) | 13 | Build/test/lint pipeline green on push |
| 15 | Production hardening | 13 | Rate limits, secrets, secure headers, backups |
| 16 | Documentation (deploy/install/dev/user/API) | all | Full doc set complete |

---

## Testing & Verification for Phase 1

Phase 1 produces design artifacts (no runnable code yet), so verification is a **design review**:

- [ ] Architecture covers all seven proposal components and the two-stage decision flow.
- [ ] Every proposal database table is present in §4 (Users, Roles, Policies, Files, Classifications, Behaviour Events, Audit Logs, Alerts, Incidents, Devices, Models, Settings).
- [ ] API surface covers every module (auth, users, devices/agent, files/classification, behaviour, policies, alerts, incidents, audit, reports, models, dashboard, settings).
- [ ] Technology decisions match the proposal's stack with no unapproved feature changes.
- [ ] Roadmap sequences all 16 phases with dependencies and acceptance criteria.
- [ ] Privacy-by-design (no raw client documents centrally) is reflected in the `files` table.

**Suggested first commit**

```bash
cd dlp-system
git init
git add .
git commit -m "chore: Phase 1 — project scaffold, architecture, DB & API design, roadmap"
```
