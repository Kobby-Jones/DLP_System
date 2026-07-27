# Installation Guide

How to get the DLP system running from a clean machine. For production deployment on a server see
`DEPLOYMENT.md`; for working on the code see `DEVELOPER_GUIDE.md`.

---

## What you need

| | Requirement |
|---|---|
| **Docker install** (recommended) | Docker 24+ with Docker Compose v2, plus Python 3.12 to train the models once |
| **Manual install** | Python 3.12, Node.js 22, PostgreSQL 16 (or SQLite for a trial) |
| Hardware | 4 GB RAM, 5 GB disk. Model training is the heaviest step and takes 1–3 minutes |
| Ports | 80 (production) or 8000 + 5173 (development) |

---

## Option A — Docker (recommended)

### 1. Get the code and configure secrets

```bash
git clone <repository-url> dlp-system
cd dlp-system
cp .env.example .env
```

Edit `.env` and set these three — **the system refuses to start in production with the defaults**:

```ini
JWT_SECRET_KEY=<paste a long random string, 32+ characters>
FIRST_ADMIN_PASSWORD=<a strong password for the first admin account>
AGENT_ENROLLMENT_SECRET=<a shared secret the agents will use>
```

Generate a good key with:
```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 2. Train the machine-learning models

The models are trained once on the host and mounted into the backend container. Skipping this
leaves classification and risk scoring unavailable (endpoints return `503`).

```bash
cd ml
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m classification.train --seed 42
python -m behaviour.train --seed 42
deactivate && cd ..
```

Expect roughly 98% accuracy for the document classifier and ~0.99 detection rate for the behaviour
detector. Both write to `ml/artifacts/`.

### 3. Start the stack

```bash
docker compose -f docker-compose.prod.yml up --build -d
```

This starts PostgreSQL, the backend (which automatically applies migrations and seeds roles, the
admin user and the default policies), and Nginx serving the dashboard.

### 4. First login and model registration

1. Open **http://localhost/** (or your server address).
2. Sign in as `admin@dlpsystem.com` with the `FIRST_ADMIN_PASSWORD` you set.
3. Register the trained models once: open **http://localhost/docs**, authorise, and call
   `POST /api/v1/models/sync`.

### 5. Verify

```bash
curl http://localhost/health                 # {"status":"ok"}
docker compose -f docker-compose.prod.yml ps # all services healthy
```

Then run the demonstration to confirm the full pipeline works:
```bash
python scripts/demo_scenario.py --url http://localhost --secret <AGENT_ENROLLMENT_SECRET>
```
You should see `allow → log → alert → block` and two alerts raised.

---

## Option B — Manual install (no Docker)

Run each component in its own terminal.

### 1. Models
```bash
cd ml && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m classification.train --seed 42
python -m behaviour.train --seed 42
```

### 2. Backend
```bash
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export DATABASE_URL="sqlite:///./dlp.db"     # or postgresql+psycopg://user:pw@localhost/dlp
export JWT_SECRET_KEY="dev-secret"
export AGENT_ENROLLMENT_SECRET="change_me"

alembic upgrade head       # create the schema
python -m app.db.seed      # roles, admin user, default policies
uvicorn app.main:app --reload
```
API on http://127.0.0.1:8000, docs at `/docs`.

### 3. Frontend
```bash
cd frontend && npm install && npm run dev
```
Dashboard on http://localhost:5173 (it proxies `/api` to the backend, so no CORS setup).

### 4. Endpoint agent
See "Installing the agent on staff workstations" below, or for a quick local test:
```bash
cd agent && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DLP_BACKEND_URL="http://localhost:8000"
export DLP_ENROLLMENT_SECRET="change_me"
export DLP_USER_EMAIL="admin@dlpsystem.com"
export DLP_MONITORED_FOLDERS="$HOME/Documents"
python -m src.main
```

---

## Installing the agent on staff workstations

Staff should never need a terminal. Build once, then install per machine.

**Build (once, on a Windows machine with Python 3.12+):**
```bat
cd agent
packaging\build.bat
```
Produces `dist\dlp-agent.exe`, `dist\dlp-agent-tray.exe`, `agent.ini` and the installers.

**Install (per workstation):**
1. Copy the `dist` folder to the machine.
2. Edit `agent.ini` — set `backend_url`, `enrollment_secret` (must match the server's
   `AGENT_ENROLLMENT_SECRET`), `user_email` (an account that already exists in the dashboard), and
   the folders to watch.
3. Right-click `install-agent.bat` → **Run as administrator**.

The agent installs as a Windows Service: it starts at boot before anyone logs in, has no window,
and standard users cannot stop it. It enrols itself and appears under **Devices**.

For Linux or macOS workstations use `agent/deployment/dlp-agent.service` (systemd) or
`com.dlpsystem.agent.plist` (launchd).

---

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Backend container restarts repeatedly | A configuration error — read the traceback; the entrypoint names the offending variable. Most often a missing or malformed `.env` value. |
| `502` / `504` from the dashboard | The backend isn't running. `docker compose -f docker-compose.prod.yml logs backend`. |
| Prediction endpoints return `503` | Models not trained, or not mounted. Re-run the training step and confirm `ml/artifacts/*.joblib` exists. |
| "Refusing to start with an insecure production configuration" | Working as intended — set real values for `JWT_SECRET_KEY`, `FIRST_ADMIN_PASSWORD` and `AGENT_ENROLLMENT_SECRET`, and use PostgreSQL rather than SQLite. |
| Agent: "Connection refused" on `localhost:8000` | In production the backend is internal-only; point the agent at `http://<server>` (port 80), not `:8000`. |
| Agent enrollment returns `401` | `enrollment_secret` doesn't match the server's `AGENT_ENROLLMENT_SECRET`. |
| Agent enrollment returns `404` | `user_email` doesn't exist yet — create the user in the dashboard first. |
| Agent log shows collectors disabled | Expected. USB and clipboard need `pip install psutil pyperclip`; print/email need their folders configured. |
| `429 Too Many Requests` | Rate limiting on login/enrollment. Wait for the `Retry-After` period. |
| Models registry empty | Run `POST /api/v1/models/sync` as admin after training. |

Logs: `docker compose logs -f backend` for the server, `C:\ProgramData\DLPAgent\agent.log` for a
workstation agent.
