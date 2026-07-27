# Phase 10 — Alert Engine

Serious policy decisions now become actionable alerts, high-severity alerts roll up into incidents,
and supervisors can acknowledge, assign, resolve or dismiss them. This closes the detection-to-response
loop: an endpoint action that violates policy surfaces as an alert a person can work. Verified with
unit and API tests driven by real streamed events.

## What was built

**Alert engine (`app/services/alert_engine.py`)** — `raise_for_decision(decision)` creates an alert
for decisions whose response is warn / alert / block (log and allow stay silent), with severity
mapped from the response: warn → medium, alert → high, block → critical. High-severity alerts
(alert/block) are grouped into an open **Incident** per offending user, so a burst of risky activity
becomes a single investigable case; a critical alert escalates the incident's severity.

**Wired into ingestion** — after each agent event produces a decision (Phase 9), the alert engine
runs, so alerts and incidents are created automatically as events arrive.

**Alert endpoints (`/alerts`)**
- `GET /alerts` (filter by status), `GET /alerts/{id}`.
- `PATCH /alerts/{id}` — acknowledge / resolve / dismiss and (re)assign. Acknowledging auto-assigns
  the alert to the acting supervisor. Writes an audit record.

**Incident endpoints (`/incidents`)**
- `GET /incidents`, `GET /incidents/{id}` (returns the incident with its grouped alerts).
- `POST /incidents` — open a manual incident.
- `PATCH /incidents/{id}` — update status/assignee; closing stamps `closed_at`.

## The full loop now runs

```
endpoint action → agent event → classify + behaviour score → policy decision
      → (warn/alert/block) → Alert → (high/critical) → Incident → supervisor acknowledges
```

Everything is recorded: the behaviour event, the decision (event→policy→response), the alert, the
incident, and the audit log — the complete trail the proposal calls for.

## Run it

```bash
# after an agent streams a risky event, as a supervisor/admin:
curl -H "Authorization: Bearer <admin>" "http://localhost:8000/api/v1/alerts?status=open"
curl -X PATCH http://localhost:8000/api/v1/alerts/1 \
  -H "Authorization: Bearer <admin>" -H "Content-Type: application/json" \
  -d '{"status":"acknowledged"}'
curl -H "Authorization: Bearer <admin>" http://localhost:8000/api/v1/incidents/1
```

## Testing steps

```bash
cd backend && source ../.venv/bin/activate && pytest -q      # expect 34 passed
```

## Verification checklist

- [x] Severity mapping: block→critical, alert→high, warn→medium; allow/log raise nothing.
- [x] A streamed extreme sensitive event raises exactly one alert; a benign event raises none.
- [x] High/critical alerts group into an open incident per user; the incident lists its alerts.
- [x] `PATCH /alerts/{id}` acknowledges and auto-assigns to the acting supervisor.
- [x] Alerts are filterable by status; incidents can be opened and closed (closing stamps a time).
- [x] Alert/incident actions are audit-logged.
- [x] Full backend suite passes (34/34).
