# Phase 12 — Reports & Dashboard Build-out

Analytics and export on the backend, plus the remaining frontend pages so the dashboard now
reflects the entire system. Backend verified with tests; frontend verified with a clean type-check
and production build.

## Backend — reporting

**`app/services/reports_service.py`** aggregates across the schema, exposed via:
- **`GET /dashboard/stats`** — headline counts: events, decisions (and a breakdown by response),
  risk-level distribution, alerts (total/open/by severity), incidents, files scanned, classification
  sensitivity split, enrolled devices, users.
- **`GET /dashboard/live-events`** — the most recent behaviour events joined to their decision
  (action, channel, risk level, response) for the live feed.
- **`GET /reports/summary?days=N`** — events-per-day time series plus breakdowns by response,
  alert severity, risk level, and document class.
- **`GET /reports/export?dataset=decisions|alerts|audit`** — streams a CSV download.

All reporting endpoints are restricted to admin/supervisor/auditor.

## Frontend — full dashboard

The remaining pages are built and activated in the sidebar, all wired to real endpoints:
- **Dashboard** — live stat cards, a "decisions by response" bar chart (Recharts), and a
  live-events table that auto-refreshes.
- **Alerts** — filter by status; acknowledge/resolve inline.
- **Incidents** — grouped high-severity cases with severity/status.
- **Policies** — the full policy list plus an interactive **scenario evaluator** that calls
  `POST /policies/evaluate` and shows the resulting response and matched policy.
- **Reports** — events-per-day line chart, decisions and document-class bar charts, and CSV export
  buttons (decisions/alerts/audit).
- **Audit Logs** — the immutable action trail.

Severity/status/response values render as colour-coded badges throughout.

## Run it

```bash
# backend + agent producing data, then open the dashboard:
docker compose up --build           # backend
cd frontend && npm install && npm run dev   # http://localhost:5173
```
Sign in as admin, and (with the agent streaming events) watch the dashboard, alerts, and reports
populate live.

## Testing steps

```bash
# backend
cd backend && source ../.venv/bin/activate && pytest -q        # 44 passed
# frontend (type-check + production build)
cd ../frontend && npm run build                                # builds clean
```

## Verification checklist

- [x] `GET /dashboard/stats` returns headline counts and breakdowns; reflects ingested activity.
- [x] `GET /reports/summary` returns an events-per-day series and category breakdowns.
- [x] `GET /dashboard/live-events` returns recent events joined to their decisions.
- [x] `GET /reports/export` streams valid CSV (header + rows) for decisions/alerts/audit.
- [x] Reporting endpoints are role-restricted (staff → 403).
- [x] Frontend Alerts/Incidents/Policies/Reports/Audit pages build and are wired to the API.
- [x] Dashboard shows live stats, a chart, and an auto-refreshing event feed.
- [x] Policies page evaluates scenarios live against the backend.
- [x] Backend suite passes (44/44); frontend type-checks and builds.
