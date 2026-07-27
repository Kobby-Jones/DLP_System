# Phase 9 — Policy Engine

The configurable decision layer that ties everything together: it combines document sensitivity,
behavioural risk, user role, action and destination into one of five responses — allow / log /
warn / alert / block — and records a `Decision` for every evaluated event. This realises the
proposal's two-stage decision flow (classify → assess behaviour → decide) as a data-driven engine
rather than hard-coded rules. Verified with unit and API tests, including agent events flowing all
the way to decisions.

## What was built

**Policy engine (`app/services/policy_engine.py`)** — evaluates an event context against active
policies. Each policy's `conditions` is a set of optional matchers (`sensitivity`, `risk_level`,
`role`, `action`, `destination`), each a list of allowed values; an omitted matcher is a wildcard,
and a policy matches when every matcher it specifies contains the event's value. Active policies are
evaluated in ascending `priority` and the first match wins; with no match the safe default is LOG.

**Decision service (`app/services/decision_service.py`)** — the two-stage flow for a real event:
derive sensitivity from the event's sensitivity score, score behavioural risk with the Isolation
Forest (degrading to `normal` if the model is unavailable, so ingestion never breaks), evaluate the
policy engine, and persist a `Decision` linking behaviour_event → policy → response with a
human-readable reason and the behaviour model used.

**Wired into ingestion** — every event the endpoint agent delivers (`POST /agent/events`) now
produces a decision automatically, so the pipeline runs end to end: agent → event → classify/score
→ policy → decision.

**Default policy set** (seeded, reproduces the proposal's flowchart; priority ascending):

| Priority | Conditions | Response |
|---|---|---|
| 10 | sensitive + high_risk | **block** |
| 20 | sensitive + suspicious + destination ∈ {usb, cloud, email} | **alert** |
| 30 | sensitive + suspicious | **warn** |
| 40 | sensitive + normal | **log** |
| 50 | non_sensitive | **allow** |
| — | (no match) | log (engine default) |

**Endpoints**
- `GET/POST /policies`, `PATCH/DELETE /policies/{id}` — manage policies (admin writes, supervisor
  reads).
- `POST /policies/evaluate` — dry-run: given a context, returns the response and matched policy
  without touching the database (useful for the dashboard and for testing rules).
- `GET /decisions`, `GET /decisions/{id}` — browse the decision audit spine (filterable by response).

## Run it

```bash
# with the stack running and models trained + registered:
# manage policies
curl -H "Authorization: Bearer <admin>" http://localhost:8000/api/v1/policies
# dry-run an evaluation
curl -X POST http://localhost:8000/api/v1/policies/evaluate \
  -H "Authorization: Bearer <admin>" -H "Content-Type: application/json" \
  -d '{"sensitivity":"sensitive","risk_level":"high_risk","destination":"usb"}'
# -> {"response":"block", ...}
```

When the agent streams a real event, the resulting decision appears under `GET /decisions`.

## Testing steps

```bash
cd backend && source ../.venv/bin/activate && pytest -q      # expect 30 passed
```

## Verification checklist

- [x] Matching honours wildcards (omitted conditions) and value lists.
- [x] Policies evaluate in priority order; first match wins; no-match defaults to LOG.
- [x] Default policy set seeds and reproduces the proposal's flow (all five responses reachable).
- [x] `POST /policies/evaluate` returns the expected response for each context in the flow.
- [x] Custom high-priority policies take precedence.
- [x] Agent event ingestion creates a `Decision` per event (benign → allow; extreme sensitive →
      block/alert).
- [x] Decisions are browsable via the API and link event → policy → response with a reason.
- [x] Missing behaviour model degrades risk to normal instead of breaking ingestion.
- [x] Full backend suite passes (30/30).
