"""File inventory: the set of distinct files the agents have observed.

This is what the dashboard's "Files scanned" tile counts. Before this service
existed, `files` rows were only ever created by the manual `POST /files/scan`
endpoint, so on a live deployment the table stayed empty and the tile stayed at
zero no matter how much the agents reported - the agent ingestion path recorded
behaviour events and decisions but nothing about the files themselves.

Each agent event now arrives with metadata for the files behind it, and this
module folds that into the `files` table. Identity is the content hash where the
agent could compute one, so the same document seen twice is one scanned file and
not two; where it could not (a file too large to hash, or a print job, which has
no bytes on disk at all) identity falls back to a stable digest of the device
and file name, which keeps the count honest for that device.

Never raises: a file-inventory problem must not fail the ingestion of the
behaviour event, which is the security-relevant part of the request.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import logging
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.file import File

logger = logging.getLogger(__name__)

# Actions whose file_name is a real document rather than a device or a burst
# summary, used when an older agent sends no `files` list.
_FILE_BEARING_ACTIONS = {
    "file_access", "file_copy", "cloud_upload", "print", "email_attachment",
}


def synthetic_hash(device_id: int | None, name: str) -> str:
    """Stable identity for a file whose contents could not be hashed."""
    return hashlib.sha256(f"device:{device_id}|name:{name}".encode("utf-8")).hexdigest()


def _upsert(
    db: Session,
    *,
    file_hash: str,
    name: str,
    size: int | None,
    device_id: int | None,
    user_id: int | None,
    seen_at: dt.datetime,
) -> bool:
    """Insert or refresh one file. Returns True if it was newly inventoried."""
    existing = db.scalar(
        select(File).where(File.file_hash == file_hash, File.device_id == device_id)
    )
    if existing is not None:
        existing.last_seen_at = seen_at
        if size is not None:
            existing.size_bytes = size
        db.add(existing)
        return False

    _, extension = os.path.splitext(name)
    db.add(
        File(
            file_hash=file_hash,
            file_name=name[:512],
            file_extension=(extension[:32] or None),
            size_bytes=size,
            device_id=device_id,
            owner_user_id=user_id,
            first_seen_at=seen_at,
            last_seen_at=seen_at,
        )
    )
    return True


def record_event_files(
    db: Session,
    *,
    event_in,
    device_id: int | None,
    user_id: int | None,
    seen_at: dt.datetime | None = None,
) -> int:
    """Fold one ingested agent event's files into the inventory.

    Returns the number of files seen for the first time. Caller commits.
    """
    seen_at = seen_at or dt.datetime.now(dt.timezone.utc)
    new_files = 0
    try:
        reported = list(getattr(event_in, "files", None) or [])

        if reported:
            for item in reported:
                name = (item.name or "").strip()
                if not name:
                    continue
                file_hash = (item.hash or "").strip() or synthetic_hash(device_id, name)
                new_files += _upsert(
                    db, file_hash=file_hash, name=name, size=item.size,
                    device_id=device_id, user_id=user_id, seen_at=seen_at,
                )
            db.flush()
            return new_files

        # Fallback for agents older than 0.9.0, which report a file name but no
        # file list. A burst event (file_count > 1) is skipped deliberately: its
        # file_name is a summary like "payroll_0.xlsx (+59 more)", and counting
        # that as one scanned file would be worse than counting nothing.
        action = getattr(event_in.action, "value", event_in.action)
        name = (event_in.file_name or "").strip()
        if not name or action not in _FILE_BEARING_ACTIONS or (event_in.file_count or 1) > 1:
            return 0
        file_hash = (event_in.file_hash or "").strip() or synthetic_hash(device_id, name)
        new_files += _upsert(
            db, file_hash=file_hash, name=name, size=event_in.total_size_bytes or None,
            device_id=device_id, user_id=user_id, seen_at=seen_at,
        )
        db.flush()
    except Exception:  # noqa: BLE001 - inventory must never fail event ingestion
        logger.exception("Failed to record file inventory for an agent event")
        return 0
    return new_files
