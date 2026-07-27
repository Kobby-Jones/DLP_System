"""Incident management: list, view (with alerts), open, update."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.alert import Alert, Incident
from app.models.enums import IncidentStatus, RoleName
from app.models.user import User
from app.schemas.alert import (
    IncidentCreate,
    IncidentRead,
    IncidentUpdate,
    IncidentWithAlerts,
)
from app.schemas.common import Page
from app.services import audit_service

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("", response_model=Page[IncidentRead])
def list_incidents(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> Page[IncidentRead]:
    total = db.scalar(select(func.count()).select_from(Incident)) or 0
    rows = db.scalars(select(Incident).order_by(Incident.id.desc()).limit(limit).offset(offset)).all()
    return Page[IncidentRead](
        items=[IncidentRead.model_validate(i) for i in rows], total=total, limit=limit, offset=offset
    )


@router.get("/{incident_id}", response_model=IncidentWithAlerts)
def get_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@router.post("", response_model=IncidentRead, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> Incident:
    incident = Incident(
        title=payload.title, description=payload.description,
        status=IncidentStatus.OPEN, opened_by=user.id,
    )
    db.add(incident)
    db.flush()
    audit_service.record(db, action="incident.create", actor_user_id=user.id, entity_type="incident", entity_id=incident.id)
    db.commit()
    db.refresh(incident)
    return incident


@router.patch("/{incident_id}", response_model=IncidentRead)
def update_incident(
    incident_id: int,
    payload: IncidentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> Incident:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    data = payload.model_dump(exclude_unset=True)
    if data.get("status") == IncidentStatus.CLOSED and incident.closed_at is None:
        incident.closed_at = dt.datetime.now(dt.timezone.utc)
    for field, value in data.items():
        setattr(incident, field, value)
    db.add(incident)
    audit_service.record(db, action="incident.update", actor_user_id=user.id, entity_type="incident", entity_id=incident.id)
    db.commit()
    db.refresh(incident)
    return incident
