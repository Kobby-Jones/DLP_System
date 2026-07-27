#!/usr/bin/env bash
set -euo pipefail

echo "[entrypoint] Waiting for database to become reachable..."
python - << 'PY'
import os, time
from sqlalchemy import create_engine, text

url = os.environ["DATABASE_URL"]
last_err = None
for attempt in range(1, 31):
    try:
        with create_engine(url).connect() as conn:
            conn.execute(text("SELECT 1"))
        print(f"[entrypoint] Database reachable (attempt {attempt}).")
        break
    except Exception as exc:  # noqa: BLE001
        last_err = exc
        print(f"[entrypoint] DB not ready (attempt {attempt}): {exc}")
        time.sleep(2)
else:
    raise SystemExit(f"[entrypoint] Database unreachable: {last_err}")
PY

echo "[entrypoint] Applying database migrations..."
if ! alembic upgrade head; then
    echo "[entrypoint] ERROR: migrations failed. This is usually a configuration"
    echo "[entrypoint]        problem (check the traceback above for the offending"
    echo "[entrypoint]        environment variable), not a database problem."
    exit 1
fi

echo "[entrypoint] Seeding baseline roles and admin user..."
python -m app.db.seed

echo "[entrypoint] Starting API server..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
