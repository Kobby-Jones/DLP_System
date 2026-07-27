# Deployment Guide

Deploying the DLP system to a production server for a small accounting firm. Assumes Ubuntu 22.04+
with Docker; adapt paths for other distributions.

---

## Architecture in production

```
        Internet / LAN
              │
              ▼  :80 (:443 with TLS)
      ┌───────────────┐
      │     Nginx     │  serves the dashboard, reverse-proxies /api
      └───────┬───────┘
              │ internal network only
      ┌───────▼───────┐        ┌──────────────┐
      │  FastAPI      │───────▶│  PostgreSQL  │  named volume
      │  backend      │        └──────────────┘
      └───────┬───────┘
              │ read-only mount
        ┌─────▼─────┐
        │ ml/       │  trained models (joblib)
        └───────────┘
              ▲
              │ HTTPS, agent tokens
      ┌───────┴────────────────────┐
      │  Staff workstations        │
      │  (agent as a service)      │
      └────────────────────────────┘
```

Only Nginx publishes a host port. The backend and database are unreachable from outside the Docker
network.

---

## 1. Prepare the server

```bash
sudo apt update && sudo apt install -y docker.io docker-compose-v2 git python3.12-venv
sudo usermod -aG docker $USER    # log out and back in

sudo mkdir -p /opt/dlp-system && sudo chown $USER:$USER /opt/dlp-system
git clone <repository-url> /opt/dlp-system
cd /opt/dlp-system
```

## 2. Configure

```bash
cp .env.example .env
chmod 600 .env        # secrets — restrict access
```

Set real values. The backend **refuses to start in production** with defaults, a `JWT_SECRET_KEY`
under 32 characters, or a SQLite database:

```ini
POSTGRES_PASSWORD=<strong database password>
JWT_SECRET_KEY=<48+ random characters>
FIRST_ADMIN_PASSWORD=<strong admin password>
AGENT_ENROLLMENT_SECRET=<shared secret for workstation agents>
ENVIRONMENT=production
HTTP_PORT=80
```

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # generate keys
```

## 3. Train and stage the models

```bash
cd ml
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m classification.train --seed 42
python -m behaviour.train --seed 42
deactivate && cd ..
```

`ml/` is mounted read-only into the backend, so retraining later only requires restarting the
backend container — no image rebuild.

## 4. Launch

```bash
docker compose -f docker-compose.prod.yml up --build -d
docker compose -f docker-compose.prod.yml ps
curl http://localhost/health
```

Migrations, roles, the admin user and the default policy set are applied automatically on first
boot.

## 5. Post-deployment steps

1. Sign in at `http://<server>/` and **change the admin password**.
2. Register the models: `POST /api/v1/models/sync` (admin).
3. Create user accounts for staff — each workstation agent enrols against an existing user.
4. Review the default policies under **Policies** and adjust thresholds to the firm's tolerance.
5. Roll out agents (see `INSTALLATION.md`).

---

## TLS (strongly recommended)

The system handles payroll, tax and client financial data; deploy behind HTTPS.

**With a public domain — Let's Encrypt:**
```bash
sudo apt install -y certbot
sudo certbot certonly --standalone -d dlp.yourfirm.com
```
Mount the certificates into the frontend container and add a TLS server block to
`infrastructure/nginx/nginx.conf`:

```nginx
server {
    listen 443 ssl http2;
    server_name dlp.yourfirm.com;
    ssl_certificate     /etc/letsencrypt/live/dlp.yourfirm.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/dlp.yourfirm.com/privkey.pem;
    # ... same location blocks as the :80 server ...
}
server {
    listen 80;
    server_name dlp.yourfirm.com;
    return 301 https://$host$request_uri;
}
```

**Internal-only firm (no public domain):** issue an internal certificate and distribute it to
workstations, or restrict access to the LAN with a firewall. Then update agents to
`backend_url = https://dlp.yourfirm.com`.

HSTS is sent automatically when `ENVIRONMENT=production`.

---

## Backups

Client financial records make backups a professional obligation, not an optional extra.

```bash
./scripts/backup_db.sh /var/backups/dlp
```

Timestamped `pg_dump` + gzip, verifies the dump is non-empty, keeps the last 14. Schedule daily:

```bash
sudo crontab -e
# 02:00 daily
0 2 * * * cd /opt/dlp-system && ./scripts/backup_db.sh /var/backups/dlp >> /var/log/dlp-backup.log 2>&1
```

Restore:
```bash
gunzip -c /var/backups/dlp/dlp_20260718_020000.sql.gz | \
  docker compose exec -T postgres psql -U dlp -d dlp
```

Copy backups off the server — a backup on the same machine does not survive that machine failing.

---

## Operations

| Task | Command |
|---|---|
| Logs | `docker compose -f docker-compose.prod.yml logs -f backend` |
| Restart a service | `docker compose -f docker-compose.prod.yml restart backend` |
| Stop everything | `docker compose -f docker-compose.prod.yml down` (add `-v` to drop data) |
| Update to a new version | `git pull && docker compose -f docker-compose.prod.yml up --build -d` |
| Retrain models | retrain in `ml/`, then `docker compose restart backend` and `POST /models/sync` |
| Health | `curl http://localhost/health` |

Containers use `restart: unless-stopped`, so the stack returns automatically after a server reboot.

---

## Security checklist before going live

- [ ] `.env` contains no default values and is `chmod 600`
- [ ] `ENVIRONMENT=production` (enables fail-fast checks and HSTS)
- [ ] Admin password changed after first login
- [ ] TLS configured, or access restricted to the LAN
- [ ] Firewall allows only 80/443 (and SSH); PostgreSQL is **not** exposed
- [ ] Daily backups scheduled and a restore tested at least once
- [ ] Each staff member has their own account (agents enrol per user)
- [ ] Staff informed that endpoint activity is monitored — a legal and ethical requirement in most
      jurisdictions, and a condition of most acceptable-use policies

---

## Scaling notes

Sized for a 10–50 person firm on a single host. If it grows:

- **Rate limiting** keeps counters in-process; multiple backend replicas need a shared store (Redis).
- **PostgreSQL** should move to a managed instance or a dedicated host with its own backups.
- **Model inference** loads models per process; several workers each hold a copy, so size memory
  accordingly (each model is a few MB).
- **Event volume** — ingestion writes one row per event plus a decision; archive or partition
  `behaviour_events` if retention grows beyond a year.
