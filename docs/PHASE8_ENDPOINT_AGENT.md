# Phase 8 — Endpoint Agent

A lightweight desktop agent plus the backend endpoints it talks to. The agent monitors endpoint
activity and streams events to the backend, which enrolls devices and ingests events into the
`behaviour_events` table. Verified with unit tests and a real cross-process end-to-end run.

## What was built

### Backend agent API (`app/api/v1/routers/agent.py`)
- **`POST /agent/enroll`** — a device presents the enrollment secret + the user account it belongs
  to; the backend creates a `Device` (status `enrolled`) and returns a long-lived **agent token**
  (a JWT of type `agent`, scoped to the device). Wrong secret → 401; unknown user → 404.
- **`POST /agent/heartbeat`** — updates `last_seen_at` / `agent_version` (agent-token auth).
- **`POST /agent/events`** — bulk ingest; each event becomes a `BehaviourEvent` attributed to the
  device and its assigned user, with `recent_sensitive_count` and file metadata stored in the event
  `features` JSON. Agent-token auth (a normal user token is rejected).

A dedicated `get_current_device` dependency validates the agent token.

### The agent (`agent/`)
- **Collectors** (`agent/src/collectors/`):
  - **Filesystem** (stdlib) — polls monitored folders, emitting `file_copy` for new files,
    `file_access` for modified files, and `cloud_upload` for writes into configured cloud-sync
    folders. This covers the proposal's local-file-access, file-copy and cloud-upload channels with
    zero external dependencies.
  - **USB** — diffs removable mounts (optional `psutil`).
  - **Clipboard** — detects clipboard changes, reporting size only, never content (optional
    `pyperclip`).
  - **Print / Email** — watch optional drop-folders as the realistic alternative to OS-specific
    print-spooler and mail-client interception (documented limitation, as the proposal allows).
  - Any collector whose dependency or configuration is missing disables itself; the agent keeps
    running with the rest.
- **Transport** (`transport.py`) — enroll, heartbeat, batched event delivery; a session can be
  injected for testing.
- **Orchestrator** (`agent.py`) — builds collectors, enriches each event with a filename-based
  sensitivity estimate and a rolling `recent_sensitive_count`, buffers on delivery failure and
  retries, and sends periodic heartbeats.
- **Entrypoint** (`main.py`) — configured entirely via environment variables.

## OS limitations (stated honestly)

Print-job and email-attachment capture cannot be done generically across operating systems without
OS-specific hooks. The agent implements drop-folder approximations instead, which a real deployment
would feed with a print-to-folder driver or a mail-client save-attachments rule. USB and clipboard
depend on optional libraries and disable cleanly when those are absent. The agent never transmits
document contents — only event metadata and a filename-derived sensitivity estimate.

## End-to-end verification (run this session)

With the real backend running on SQLite, the real agent (using live HTTP) was pointed at a monitored
folder:
- it enrolled and received a device token (device 1, status `enrolled`);
- two files were created — `payroll_march_2026.xlsx` and `meeting_notes.txt`;
- the agent detected both, scored the payroll file 0.8 sensitivity (0.0 for the notes) and tracked
  `recent_sensitive_count`, and delivered them over REST;
- both landed in `behaviour_events`, attributed to the device and its assigned user.

## Run it

Backend (with the agent enrollment secret set), then the agent:
```bash
# backend
docker compose up --build          # or run uvicorn locally

# agent
cd agent && python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
export DLP_BACKEND_URL="http://localhost:8000"
export DLP_ENROLLMENT_SECRET="change_me"
export DLP_USER_EMAIL="admin@dlpsystem.com"
export DLP_MONITORED_FOLDERS="$HOME/Documents"
python -m src.main
```

## Testing steps

```bash
# backend agent endpoints
cd backend && source ../.venv/bin/activate && pytest tests/test_agent.py -q   # 4 passed
# agent unit tests
cd ../agent && source .venv/bin/activate && pytest -q                          # 7 passed
```

## Verification checklist

- [x] Enrollment exchanges the secret for a device-scoped agent token; bad secret → 401.
- [x] Heartbeat and event ingestion require the agent token (a user token is rejected).
- [x] Ingested events persist as `behaviour_events` tied to the device and assigned user.
- [x] Filesystem collector detects new/modified files and cloud-folder uploads (stdlib only).
- [x] USB/clipboard collectors work when their optional deps are present and disable cleanly if not.
- [x] Print/email limitations documented with a working drop-folder alternative.
- [x] Delivery failures buffer and retry; the agent never crashes on a collector error.
- [x] Real agent → real backend end-to-end run streamed events into the database.
- [x] Backend agent tests (4) and agent unit tests (7) pass.
