"""Audit logging service (append-only writes)."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.enums import ActorType


def record(
    db: Session,
    *,
    action: str,
    actor_user_id: int | None = None,
    actor_type: ActorType = ActorType.USER,
    entity_type: str | None = None,
    entity_id: int | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    metadata: dict | None = None,
) -> AuditLog:
    """Append an immutable audit record. Caller commits."""
    entry = AuditLog(
        action=action,
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        entity_type=entity_type,
        entity_id=entity_id,
        ip_address=ip_address,
        user_agent=user_agent,
        audit_metadata=metadata,
    )
    db.add(entry)
    return entry
