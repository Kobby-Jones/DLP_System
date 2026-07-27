#!/usr/bin/env bash
# Back up the DLP PostgreSQL database from the running compose stack.
#
#   ./scripts/backup_db.sh [output_dir]
#
# Keeps the last 14 dumps. Schedule with cron for daily backups:
#   0 2 * * *  /opt/dlp-system/scripts/backup_db.sh /var/backups/dlp
set -euo pipefail

OUT_DIR="${1:-./backups}"
KEEP=14
SERVICE="${POSTGRES_SERVICE:-postgres}"
DB_USER="${POSTGRES_USER:-dlp}"
DB_NAME="${POSTGRES_DB:-dlp}"

mkdir -p "$OUT_DIR"
STAMP="$(date +%Y%m%d_%H%M%S)"
FILE="$OUT_DIR/dlp_${STAMP}.sql.gz"

echo "[backup] Dumping database '${DB_NAME}' from service '${SERVICE}'..."
docker compose exec -T "$SERVICE" pg_dump -U "$DB_USER" "$DB_NAME" | gzip > "$FILE"

if [ ! -s "$FILE" ]; then
    echo "[backup] ERROR: dump is empty - removing $FILE" >&2
    rm -f "$FILE"
    exit 1
fi

echo "[backup] Wrote $FILE ($(du -h "$FILE" | cut -f1))"

# Retention
COUNT=$(ls -1 "$OUT_DIR"/dlp_*.sql.gz 2>/dev/null | wc -l)
if [ "$COUNT" -gt "$KEEP" ]; then
    ls -1t "$OUT_DIR"/dlp_*.sql.gz | tail -n +$((KEEP + 1)) | xargs -r rm --
    echo "[backup] Pruned old backups (keeping $KEEP)"
fi

echo "[backup] Done. Restore with:"
echo "  gunzip -c $FILE | docker compose exec -T $SERVICE psql -U $DB_USER -d $DB_NAME"
