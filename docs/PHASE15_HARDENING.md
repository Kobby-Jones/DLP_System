# Phase 15 — Production Hardening (+ Detection Fidelity Fix)

Two things in this phase: hardening the system for real deployment, and fixing the reason a live
file-drop test produced only `normal` results.

---

## Part 1 — Why the test files all came back "normal"

Dropping the 8 sample files produced `log` for the sensitive ones and `allow` for the rest, and no
alerts. **That was the system behaving correctly** — copying a few small files into a local folder
during working hours is not anomalous, and a DLP tool that alerted on it would be exactly the
false-alarm generator the proposal argues against.

But investigating it surfaced a real defect.

### The bug: train/serve skew on the volume features

The behaviour model treats `file_count` and `total_size_bytes` as volume signals. In the training
data those separate normal from anomalous activity sharply:

| | mean `file_count` | median | max |
|---|---|---|---|
| Normal events | 3.0 | 3 | 5 |
| Anomalous events | 116.9 | 124 | 200 |

81% of training events have `file_count > 1`. But the agent emitted **one event per file**, so
`file_count` was pinned at `1` forever — the model's strongest discriminator could never fire in
production. Copying 60 payroll files looked identical to opening one.

### The fix: burst aggregation (`agent/src/agent.py`)

Events collected in the same poll cycle are now grouped by `(action, channel)` and reported as a
single burst carrying the true aggregate: `file_count`, summed `total_size_bytes`, and the highest
sensitivity in the group ("a burst is as sensitive as its most sensitive file").

This also models reality better: one deliberate human action moving 40 files is one event, not 40.

Verified end to end — the agent now reports `file_count=40, size=280000` for a 40-file drop instead
of forty separate `file_count=1` events.

**Being straight about the impact:** restoring this feature does not, on its own, make a
working-hours local copy alert — that activity is legitimately normal, and the model correctly says
so. What it fixes is that volume is now a *usable* signal rather than a dead one, which is required
for the bulk-exfiltration scenario the proposal describes (§2.5) to be detectable at all.

### Demonstrating detection reliably (`scripts/demo_scenario.py`)

To show the full response range you have to perform activity that is genuinely anomalous. Measured
against the trained model:

| Activity | Risk |
|---|---|
| 8 files, local folder, Wed 14:00 *(the original test)* | normal |
| 8 files → USB, Wed 14:00 | suspicious |
| 40 files → USB, Sat 22:00 | high_risk |
| 120 files → cloud, Sun 02:00 | high_risk |

**Channel is the strongest lever** — routing a drop through a USB or cloud-sync folder shifts it to
suspicious immediately, without waiting for off-hours.

The script drives the real API through four scenarios and prints what the system decided. Verified
output against a live stack:

```
risk=normal      response=allow   Allow non-sensitive activity
risk=normal      response=log     Log sensitive normal activity
risk=suspicious  response=alert   Alert on sensitive exfiltration channels
risk=high_risk   response=block   Block sensitive high-risk activity

Alerts raised: 2
   [critical] Block: cloud_upload via cloud
   [high    ] Alert: file_copy via usb
```

```bash
python scripts/demo_scenario.py --url http://localhost --secret <AGENT_ENROLLMENT_SECRET>
```

For a **live agent** demo, point `cloud_folders` in `agent.ini` at the folder you drop files into —
drops there become `cloud_upload` events and score suspicious.

---

## Part 2 — Production hardening

### Rate limiting (`app/core/security_middleware.py`)
Fixed-window limits on the endpoints that accept a secret and are the natural brute-force targets:
login (10/min), refresh (30/min), agent enrollment (10/min), and event ingestion (600/min — a busy
workstation legitimately posts often). Exceeding a limit returns `429` with a `Retry-After` header.
Client identity honours `X-Forwarded-For`, since the backend sits behind Nginx. In-process counters
suit a single-backend deployment of this size; a multi-instance deployment would move this to Redis.

### Security headers
`X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store` on
API responses, and HSTS in production. Nginx already sets these for the SPA; the API sets its own so
they apply when the backend is reached directly.

### Fail-fast on insecure production configuration
`validate_production_settings()` rejects default/placeholder secrets (`change_me`,
`ChangeMe123!`, …), a `JWT_SECRET_KEY` under 32 characters, and a SQLite `DATABASE_URL`. In
production these **refuse startup**; elsewhere they log warnings. A DLP system running with its
default signing key and enrollment secret offers no real protection, so this is an error rather than
a warning someone scrolls past.

### Container hardening
The backend image now creates an unprivileged user (`uid 10001`) and runs as it — a container
compromise should not equal root.

### Database backups (`scripts/backup_db.sh`)
Timestamped `pg_dump` into a gzip archive, verifies the dump is non-empty, prunes to the last 14,
and prints the restore command. Schedule via cron for daily backups.

---

## Testing steps

```bash
cd backend && source ../.venv/bin/activate && pytest -q   # 61 passed
cd ../agent && source .venv/bin/activate && pytest -q     # 21 passed
```

New backend tests cover default-secret rejection, short-key rejection, production startup refusal,
security headers, login and enrollment rate limiting (including `Retry-After`), and that ordinary
dashboard traffic is *not* throttled. New agent tests cover burst aggregation, channel separation,
and single-event pass-through.

A test-isolation fix was needed: the limiter keeps in-process state, so an autouse fixture clears it
between tests — otherwise a test that deliberately trips the limit throttles unrelated logins.

## Verification checklist

- [x] Volume features restored: agent reports true `file_count`/`total_size_bytes` per burst.
- [x] Bursts group by action+channel; single events pass through unchanged.
- [x] Demo script produces allow → log → alert → block against a live stack (verified output above).
- [x] Login, refresh and enrollment are rate limited; `429` includes `Retry-After`.
- [x] Normal dashboard traffic is not rate limited.
- [x] Security headers present on API responses; HSTS in production.
- [x] Default secrets / short key / SQLite refuse to start in production, warn elsewhere.
- [x] Backend container runs as a non-root user.
- [x] Backup script validated (syntax, non-empty dump check, retention, restore instructions).
- [x] Backend suite 61 passed; agent suite 21 passed.
