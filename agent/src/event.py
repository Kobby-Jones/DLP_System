"""The event object the agent produces and ships to the backend."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field, asdict


@dataclass
class Event:
    action: str                       # file_access | file_copy | usb_insert | print | clipboard | cloud_upload | email_attachment
    channel: str = "local"            # local | usb | cloud | printer | email
    file_count: int = 1
    total_size_bytes: int = 0
    sensitivity_score: float = 0.0
    recent_sensitive_count: int = 0
    file_name: str | None = None
    file_hash: str | None = None
    occurred_at: str = field(default_factory=lambda: dt.datetime.now(dt.timezone.utc).isoformat())
    # Metadata for each file behind this event: {"name", "hash", "size"}.
    # Shipped to the backend so the server can maintain a file inventory - this
    # is what the dashboard's "Files scanned" tile counts. Metadata only: never
    # contents, and never absolute paths.
    files: list[dict] = field(default_factory=list)
    # Local-only: absolute paths of the files behind this event, kept so the
    # enforcement layer can quarantine them if the backend decides BLOCK.
    # Never shipped to the backend (the agent deliberately avoids sending paths).
    paths: list[str] = field(default_factory=list)
    # Local-only: handles for operations that can still be vetoed after the
    # event has been reported. Currently {"jobs": [{"printer", "job_id",
    # "held"}]} for spooled print jobs, which enforcement cancels or releases.
    meta: dict = field(default_factory=dict)

    _LOCAL_ONLY = ("paths", "meta")

    def to_payload(self) -> dict:
        return {
            k: v
            for k, v in asdict(self).items()
            if v is not None and k not in self._LOCAL_ONLY
        }
