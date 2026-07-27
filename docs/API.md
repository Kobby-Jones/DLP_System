# API Documentation

Base URL: `/api/v1` · Interactive docs: `/docs` (Swagger UI) and `/redoc` · Machine-readable spec:
`/api/v1/openapi.json`

**49 endpoints** across 16 groups. This document is generated from the running application's
OpenAPI schema, so it matches the code; `/docs` is always authoritative for exact request and
response shapes.

---

## Authentication

The API uses JWT bearer tokens. There are **two token audiences**:

| Audience | Obtained by | Used for |
|---|---|---|
| **User** | `POST /auth/login` | Dashboard and administrative endpoints |
| **Agent (device)** | `POST /agent/enroll` | The three `/agent/*` endpoints only |

A user token is rejected on agent endpoints and vice versa — a compromised workstation token cannot
be used to administer the system.

```bash
# Log in (OAuth2 password form — note the field is `username`)
curl -X POST http://localhost/api/v1/auth/login \
  -d "username=admin@dlpsystem.com&password=YourPassword"
# -> {"access_token":"...","refresh_token":"...","token_type":"bearer"}

# Use the token
curl http://localhost/api/v1/auth/me -H "Authorization: Bearer <access_token>"
```

Access tokens are short-lived (30 min default). Use `POST /auth/refresh` to rotate — the old
refresh token is revoked server-side, so a stolen refresh token stops working once the legitimate
client rotates.

### Roles

`admin` · `supervisor` · `accountant` · `staff` · `auditor`. Superusers bypass role checks.
Each endpoint below lists its minimum role.

---

## Endpoints

### Authentication — `auth`
| Method | Path | Purpose | Role |
|---|---|---|---|
| POST | `/auth/login` | Exchange credentials for a token pair | public |
| POST | `/auth/refresh` | Rotate tokens (revokes the old refresh token) | authenticated |
| POST | `/auth/logout` | Revoke the refresh token | authenticated |
| GET | `/auth/me` | Current user profile | authenticated |

### Endpoint agent — `agent`
| Method | Path | Purpose | Auth |
|---|---|---|---|
| POST | `/agent/enroll` | Exchange the enrollment secret for a device token | enrollment secret |
| POST | `/agent/heartbeat` | Report liveness and agent version | agent token |
| POST | `/agent/events` | Bulk-ingest behaviour events | agent token |

Ingestion is where the pipeline runs: each event is classified for sensitivity, scored for
behavioural risk, evaluated by the policy engine, recorded as a decision, and — for serious
responses — turned into an alert and incident.

The response echoes a per-event `decisions` array (index-aligned with the submitted batch):
`{index, action, file_name, response, risk_level, sensitivity, reason}`. The agent uses it for
local enforcement — quarantining the file(s) behind a `block` decision and showing a desktop
notification on `warn` / `alert` / `block`. Agents that predate the field simply ignore it.

```bash
curl -X POST http://localhost/api/v1/agent/events \
  -H "Authorization: Bearer <agent_token>" -H "Content-Type: application/json" \
  -d '{"events":[{"action":"file_copy","channel":"usb","file_count":40,
                  "total_size_bytes":280000,"sensitivity_score":0.9,
                  "recent_sensitive_count":40}]}'
```

`action` ∈ `file_access` · `clipboard` · `usb_insert` · `print` · `file_copy` · `cloud_upload` ·
`email_attachment`

### Machine learning — `ml`
| Method | Path | Purpose | Role |
|---|---|---|---|
| POST | `/predict/classify` | Text → document class, sensitivity, confidence, probabilities | authenticated |
| POST | `/predict/behaviour` | Event features → risk level, anomaly score | authenticated |

Both return `503` if the models have not been trained yet.

### Files and classification — `files`
| Method | Path | Purpose | Role |
|---|---|---|---|
| POST | `/files/scan` | Classify text, persist file metadata + classification | authenticated |
| GET | `/files` | Browse scanned file metadata | supervisor+ |

Only metadata and a SHA-256 hash are stored — never document content.

### Policies — `policies`
| Method | Path | Purpose | Role |
|---|---|---|---|
| GET | `/policies` | List policies in evaluation order | supervisor |
| POST | `/policies` | Create a policy | admin |
| PATCH | `/policies/{id}` | Update a policy | admin |
| DELETE | `/policies/{id}` | Delete a policy | admin |
| POST | `/policies/evaluate` | Dry-run a scenario without recording anything | supervisor |

Policy `conditions` is a JSON object of optional matchers (`sensitivity`, `risk_level`, `role`,
`action`, `destination`), each a list of allowed values; an omitted matcher matches anything.
Policies evaluate in ascending `priority` and the first match wins. `response` ∈ `allow` · `log` ·
`warn` · `alert` · `block`.

### Decisions — `decisions`
| Method | Path | Purpose | Role |
|---|---|---|---|
| GET | `/decisions` | Browse decisions (filter by `response`) | supervisor/auditor |
| GET | `/decisions/{id}` | One decision with its reason | supervisor/auditor |

### Alerts and incidents — `alerts`, `incidents`
| Method | Path | Purpose | Role |
|---|---|---|---|
| GET | `/alerts` | List alerts (filter by `status`) | supervisor/auditor |
| GET | `/alerts/{id}` | Alert detail | supervisor/auditor |
| PATCH | `/alerts/{id}` | Acknowledge / resolve / dismiss / assign | supervisor |
| GET | `/incidents` | List incidents | supervisor/auditor |
| GET | `/incidents/{id}` | Incident with its grouped alerts | supervisor/auditor |
| POST | `/incidents` | Open an incident manually | supervisor |
| PATCH | `/incidents/{id}` | Update status/assignee (closing stamps `closed_at`) | supervisor |

### Audit log — `audit`
| Method | Path | Purpose | Role |
|---|---|---|---|
| GET | `/audit-logs` | Filter by `action`, `entity_type`, `actor_user_id`, `since`, `until` | admin/auditor/supervisor |
| GET | `/audit-logs/{id}` | One entry | admin/auditor/supervisor |

Append-only: there are deliberately no create/update/delete routes (`PATCH`/`DELETE` return `405`).

### Reports and dashboard — `reports`
| Method | Path | Purpose | Role |
|---|---|---|---|
| GET | `/dashboard/stats` | Headline counts and breakdowns | supervisor+ |
| GET | `/dashboard/live-events` | Recent events joined to their decisions | supervisor+ |
| GET | `/reports/summary?days=N` | Events-per-day series + category breakdowns | supervisor+ |
| GET | `/reports/export?dataset=` | CSV export: `decisions` · `alerts` · `audit` | supervisor+ |

### Users, roles, models, health
| Method | Path | Purpose | Role |
|---|---|---|---|
| GET/POST | `/users` | List / create users | admin |
| GET/PATCH/DELETE | `/users/{id}` | Manage a user (cannot delete yourself) | admin |
| GET | `/roles` | List roles | supervisor |
| GET | `/models` | Model registry with metrics | supervisor |
| GET | `/models/{id}` | One model | supervisor |
| POST | `/models/sync` | Register trained artifacts and their metrics | admin |
| POST | `/models/{id}/activate` | Make a model active (exclusive per type) | admin |
| GET | `/health`, `/api/v1/health` | Liveness / readiness (DB reachable) | public |

### Settings — `settings`
| Method | Path | Purpose | Role |
|---|---|---|---|
| GET | `/settings` | Full settings catalogue (defaults merged with overrides) | supervisor / auditor |
| PUT | `/settings/{key}` | Update one setting (typed validation; unknown keys 404) | admin |
| DELETE | `/settings/{key}` | Remove the override, reverting the key to its default | admin |

Settings are a fixed catalogue (organisation, alerts, retention, agents) — the table stores only
overrides, so a fresh install shows a fully populated Settings page and a reset cleanly reverts to
the default. Every write is audit-logged with the old and new value.

### Authorizations — `authorizations`
| Method | Path | Purpose | Role |
|---|---|---|---|
| GET | `/authorizations` | List grants with computed status (`?status_filter=active\|scheduled\|expired\|revoked`) | supervisor / auditor |
| POST | `/authorizations` | Grant a time-boxed exemption for a user (by email) | supervisor |
| POST | `/authorizations/{id}/revoke` | Revoke a grant immediately (idempotent; history kept) | supervisor |

An active authorization downgrades a matching user's **warn / alert / block** decisions to
**log** — the action proceeds but the decision is still recorded, tagged with the authorization
ID and the reason ("authorization changes the response, never the visibility"). Rules enforced
server-side: the grantor can never be the beneficiary (two-person rule), `expires_at` is
mandatory and capped at 30 days, and revocation restores blocking on the next event. Null
`action`/`channel`/`device_id` in a grant match anything; set values must match exactly. Grants
and revocations are audit-logged.

---

## Conventions

**Pagination** — list endpoints take `limit` (1–200, default 50) and `offset`, and return
`{items, total, limit, offset}`.

**Errors** — a consistent `{"detail": "..."}` envelope.

| Code | Meaning |
|---|---|
| 401 | Missing/invalid token, or wrong token audience |
| 403 | Authenticated but insufficient role |
| 404 | Not found |
| 405 | Method not allowed (e.g. mutating an audit log) |
| 409 | Conflict (e.g. duplicate email) |
| 422 | Validation error |
| 429 | Rate limited — see `Retry-After` |
| 503 | ML model not trained yet |

**Rate limits** — login 10/min, refresh 30/min, agent enrollment 10/min, event ingestion 600/min,
per client IP (honouring `X-Forwarded-For` behind Nginx). Ordinary dashboard traffic is not limited.
