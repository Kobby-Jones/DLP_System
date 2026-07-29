"""Schema for reading audit-log entries."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field


class AuditLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    actor_user_id: int | None
    actor_type: str
    action: str
    entity_type: str | None
    entity_id: int | None
    ip_address: str | None
    user_agent: str | None
    # Stored on the model as `audit_metadata` (DB column "metadata"); exposed as "metadata".
    audit_metadata: dict | None = Field(default=None, serialization_alias="metadata")
    created_at: dt.datetime

    # Resolved names. `actor_label` is who did it (a person's name, or "Agent"
    # / "System" for non-human actors); `entity_label` is what it was done to,
    # e.g. the device's hostname rather than "device #1".
    actor_name: str | None = None
    actor_label: str = "System"
    entity_label: str | None = None
