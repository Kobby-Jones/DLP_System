"""Alert management: list, view, acknowledge/resolve/dismiss, assign."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.alert import Alert
from app.models.enums import AlertStatus, RoleName
from app.models.user import User
from app.schemas.alert import AlertRead, AlertUpdate
from app.schemas.common import Page
from app.services import audit_service

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=Page[AlertRead])
def list_alerts(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: AlertStatus | None = Query(None),
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> Page[AlertRead]:
    stmt = select(Alert)
    if status:
        stmt = stmt.where(Alert.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Alert.id.desc()).limit(limit).offset(offset)).all()
    return Page[AlertRead](
        items=[AlertRead.model_validate(a) for a in rows], total=total, limit=limit, offset=offset
    )


@router.get("/{alert_id}", response_model=AlertRead)
def get_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return alert


@router.patch("/{alert_id}", response_model=AlertRead)
def update_alert(
    alert_id: int,
    payload: AlertUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> Alert:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    data = payload.model_dump(exclude_unset=True)
    if "status" in data and data["status"] is not None:
        alert.status = data["status"]
        # Default assignee to the acting supervisor when acknowledging.
        if data["status"] == AlertStatus.ACKNOWLEDGED and alert.assigned_to is None:
            alert.assigned_to = user.id
    if "assigned_to" in data:
        alert.assigned_to = data["assigned_to"]
    db.add(alert)
    audit_service.record(
        db, action="alert.update", actor_user_id=user.id, entity_type="alert",
        entity_id=alert.id, metadata={"status": alert.status.value},
    )
    db.commit()
    db.refresh(alert)
    return alert
