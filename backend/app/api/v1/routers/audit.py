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
from app.db.session import get_db
from app.models.audit import AuditLog
from app.models.enums import RoleName
from app.schemas.audit import AuditLogRead
from app.schemas.common import Page

router = APIRouter(prefix="/audit-logs", tags=["audit"])

_READERS = (RoleName.ADMIN, RoleName.AUDITOR, RoleName.SUPERVISOR)


@router.get("", response_model=Page[AuditLogRead])
def list_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    action: str | None = Query(None, description="Exact action, e.g. auth.login"),
    entity_type: str | None = Query(None),
    actor_user_id: int | None = Query(None),
    since: dt.datetime | None = Query(None, description="Only entries at/after this time"),
    until: dt.datetime | None = Query(None, description="Only entries before this time"),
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
    if since:
        stmt = stmt.where(AuditLog.created_at >= since)
    if until:
        stmt = stmt.where(AuditLog.created_at < until)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit).offset(offset)).all()
    return Page[AuditLogRead](
        items=[AuditLogRead.model_validate(r) for r in rows], total=total, limit=limit, offset=offset
    )


@router.get("/{log_id}", response_model=AuditLogRead)
def get_audit_log(
    log_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(*_READERS)),
) -> AuditLog:
    entry = db.get(AuditLog, log_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Audit log entry not found")
    return entry
