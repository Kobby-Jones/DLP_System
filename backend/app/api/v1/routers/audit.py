"""Read-only access to the append-only audit trail.

The audit log is immutable: there are no create/update/delete routes. Entries are
written by services throughout the system (auth, user/policy/model management,
alert/incident actions, agent ingestion). Automated policy *decisions* have their
own immutable store (the `decisions` table); this endpoint covers actor actions.
"""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.filters import DateRange, date_range
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.enums import RoleName
from app.schemas.audit import AuditLogRead
from app.schemas.common import Page
from app.services import labels

router = APIRouter(prefix="/audit-logs", tags=["audit"])

_READERS = (RoleName.ADMIN, RoleName.AUDITOR, RoleName.SUPERVISOR)


# Non-human actors have no user row; name them by what they are.
_ACTOR_FALLBACK = {"agent": "DLP Agent", "system": "System"}


def _enrich(db: Session, rows: list[AuditLog]) -> list[AuditLogRead]:
    """Resolve actor and entity into names, batched across the page.

    Both columns used to reach the UI as raw ids, so the Entity column rendered
    "device #1" and "user #2". Resolving here rather than in the client keeps
    every consumer (web UI, CSV export, future clients) consistent.
    """
    if not rows:
        return []
    names = labels.user_names(db, [r.actor_user_id for r in rows])
    entity_names = labels.entity_labels(
        db, [(r.entity_type, r.entity_id) for r in rows]
    )

    out: list[AuditLogRead] = []
    for row in rows:
        read = AuditLogRead.model_validate(row)
        actor_type = row.actor_type.value if hasattr(row.actor_type, "value") else row.actor_type
        read.actor_name = names.get(row.actor_user_id) if row.actor_user_id else None
        read.actor_label = read.actor_name or _ACTOR_FALLBACK.get(actor_type, "System")
        read.entity_label = entity_names.get((row.entity_type, row.entity_id))
        out.append(read)
    return out


@router.get("", response_model=Page[AuditLogRead])
def list_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    action: str | None = Query(None, description="Exact action, e.g. auth.login"),
    entity_type: str | None = Query(None),
    actor_user_id: int | None = Query(None),
    range_: DateRange = Depends(date_range),
    db: Session = Depends(get_db),
    _=Depends(require_roles(*_READERS)),
) -> Page[AuditLogRead]:
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if actor_user_id is not None:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    stmt = range_.apply(stmt, AuditLog.created_at)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    return Page[AuditLogRead](
        items=_enrich(db, list(rows)), total=total, limit=limit, offset=offset
    )


@router.get("/{log_id}", response_model=AuditLogRead)
def get_audit_log(
    log_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(*_READERS)),
) -> AuditLogRead:
    entry = db.get(AuditLog, log_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Audit log entry not found")
    return _enrich(db, [entry])[0]
