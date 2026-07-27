# Phase 11 — Audit Logs

Queryable, read-only access to the append-only audit trail. Every actor action across the system —
authentication, user/policy/model management, alert/incident handling, and agent ingestion — is
recorded and now searchable, giving the accountability trail the proposal and the FTC Safeguards
Rule call for. Verified with query, RBAC and immutability tests.

## What was built

**`GET /audit-logs`** — paginated, filterable by `action`, `entity_type`, `actor_user_id`, and a
`since`/`until` time range. **`GET /audit-logs/{id}`** — single entry. Readable by admin, auditor
and supervisor roles; other roles are rejected (403).

**Immutability** — there are deliberately no create/update/delete routes for audit logs. The trail
is append-only at the application layer: services write entries via the audit service, and nothing
can modify or remove them through the API (`DELETE`/`PATCH` return 405).

**Agent ingestion is now audited** — each batch of agent events writes a system/`agent` audit entry
recording how many events were accepted, so automated activity is traceable alongside human actions.

**Two complementary immutable records** — actor actions live in `audit_logs`; automated policy
*decisions* live in the `decisions` table (event → policy → response). Together they give a complete,
tamper-resistant history of both who did what and what the system decided.

**Metadata** — each entry can carry a JSON `metadata` object (e.g. the predicted class on a scan,
the accepted count on ingestion, the new status on an alert update), exposed under the `metadata`
key.

## What gets logged (examples already emitted by earlier phases)

`auth.login`, `auth.logout`, `user.create/update/delete`, `policy.create/update/delete`,
`model.sync/activate`, `file.scan`, `alert.update`, `incident.create/update`, `agent.enroll`,
`agent.events`.

## Run it

```bash
# recent activity
curl -H "Authorization: Bearer <admin>" "http://localhost:8000/api/v1/audit-logs?limit=20"
# filter: who created users
curl -H "Authorization: Bearer <admin>" \
  "http://localhost:8000/api/v1/audit-logs?action=user.create&entity_type=user"
# filter: agent activity since a time
curl -H "Authorization: Bearer <admin>" \
  "http://localhost:8000/api/v1/audit-logs?action=agent.events&since=2026-01-01T00:00:00Z"
```

## Testing steps

```bash
cd backend && source ../.venv/bin/activate && pytest -q      # expect 39 passed
```

## Verification checklist

- [x] Actor actions are recorded and queryable; filtering by action/entity/actor/time works.
- [x] Agent event ingestion writes a system audit entry (actor_type = agent).
- [x] `metadata` is exposed on entries.
- [x] The trail is append-only: no create/update/delete routes (DELETE/PATCH → 405).
- [x] Admin/auditor/supervisor can read the trail; other roles get 403.
- [x] Automated decisions remain immutably recorded in the `decisions` table.
- [x] Full backend suite passes (39/39).
