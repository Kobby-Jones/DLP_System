"""Backfill the file inventory from behaviour events already in the database.

The dashboard's "Files scanned" tile counts rows in `files`. Agents only began
reporting file metadata in 0.9.0, so on a system that has been running for a
while the tile starts from zero even though the history is sitting right there
in `behaviour_events.features["file_name"]`.

This one-off script walks that history and creates the missing inventory rows,
so the tile reflects everything the system has seen rather than only what has
arrived since the upgrade. Safe to re-run: files are keyed on (hash, device) and
existing rows are left alone.

    python scripts/backfill_file_inventory.py            # apply
    python scripts/backfill_file_inventory.py --dry-run  # report only
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from sqlalchemy import select  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.models.behaviour import BehaviourEvent  # noqa: E402
from app.models.file import File  # noqa: E402
from app.services.file_inventory import _FILE_BEARING_ACTIONS, synthetic_hash  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="report what would be created without writing")
    args = parser.parse_args()

    created = skipped = 0
    with SessionLocal() as db:
        existing = {
            (row.file_hash, row.device_id)
            for row in db.scalars(select(File)).all()
        }
        events = db.scalars(
            select(BehaviourEvent).order_by(BehaviourEvent.id)
        ).all()

        for event in events:
            action = getattr(event.action, "value", event.action)
            name = ((event.features or {}).get("file_name") or "").strip()
            # Same rules as live ingestion: real documents only, and never a
            # burst summary name like "payroll_0.xlsx (+59 more)".
            if not name or action not in _FILE_BEARING_ACTIONS or (event.file_count or 1) > 1:
                skipped += 1
                continue

            file_hash = ((event.features or {}).get("file_hash") or "").strip() \
                or synthetic_hash(event.device_id, name)
            key = (file_hash, event.device_id)
            if key in existing:
                skipped += 1
                continue
            existing.add(key)
            created += 1
            if args.dry_run:
                continue

            _, extension = os.path.splitext(name)
            db.add(File(
                file_hash=file_hash,
                file_name=name[:512],
                file_extension=(extension[:32] or None),
                size_bytes=event.total_size_bytes or None,
                device_id=event.device_id,
                owner_user_id=event.user_id,
                first_seen_at=event.occurred_at,
                last_seen_at=event.occurred_at,
            ))

        if not args.dry_run:
            db.commit()

    verb = "would create" if args.dry_run else "created"
    print(f"{verb} {created} file inventory row(s); skipped {skipped} event(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
