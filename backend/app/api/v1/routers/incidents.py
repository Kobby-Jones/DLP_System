"""Incident management: list, view (with alerts), open, update."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.filters import DateRange, date_range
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
from app.services import audit_service, labels

router = APIRouter(prefix="/incidents", tags=["incidents"])


def _enrich(db: Session, rows: list[Incident]) -> list[IncidentRead]:
    """Resolve the people on each incident and count its alerts, page at a time."""
    if not rows:
        return []
    names = labels.user_names(
        db,
        [i.subject_user_id for i in rows]
        + [i.opened_by for i in rows]
        + [i.assigned_to for i in rows],
    )
    counts = {
        incident_id: int(count)
        for incident_id, count in db.execute(
            select(Alert.incident_id, func.count())
            .where(Alert.incident_id.in_([i.id for i in rows] or [-1]))
            .group_by(Alert.incident_id)
        ).all()
    }
    out: list[IncidentRead] = []
    for incident in rows:
        read = IncidentRead.model_validate(incident)
        read.subject_user_name = (
            names.get(incident.subject_user_id) if incident.subject_user_id else None
        )
        read.opened_by_name = names.get(incident.opened_by) if incident.opened_by else None
        read.assigned_to_name = names.get(incident.assigned_to) if incident.assigned_to else None
        read.alert_count = counts.get(incident.id, 0)
        out.append(read)
    return out


@router.get("", response_model=Page[IncidentRead])
def list_incidents(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: IncidentStatus | None = Query(None),
    range_: DateRange = Depends(date_range),
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> Page[IncidentRead]:
    stmt = select(Incident)
    if status:
        stmt = stmt.where(Incident.status == status)
    stmt = range_.apply(stmt, Incident.created_at)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Incident.id.desc()).limit(limit).offset(offset)).all()
    return Page[IncidentRead](
        items=_enrich(db, list(rows)), total=total, limit=limit, offset=offset
    )


@router.get("/{incident_id}", response_model=IncidentWithAlerts)
def get_incident(
    incident_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> IncidentWithAlerts:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    # Reuse the alert router's enrichment so the nested alerts carry the same
    # resolved names as the Alerts page, rather than bare foreign keys.
    from app.api.v1.routers.alerts import _enrich as enrich_alerts

    base = _enrich(db, [incident])[0]
    alerts = db.scalars(
        select(Alert).where(Alert.incident_id == incident.id).order_by(Alert.id.desc())
    ).all()
    return IncidentWithAlerts(**base.model_dump(), alerts=enrich_alerts(db, list(alerts)))


@router.post("", response_model=IncidentRead, status_code=status.HTTP_201_CREATED)
def create_incident(
    payload: IncidentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> IncidentRead:
    incident = Incident(
        title=payload.title, description=payload.description,
        status=IncidentStatus.OPEN, opened_by=user.id,
    )
    db.add(incident)
    db.flush()
    audit_service.record(db, action="incident.create", actor_user_id=user.id, entity_type="incident", entity_id=incident.id)
    db.commit()
    db.refresh(incident)
    return _enrich(db, [incident])[0]


@router.patch("/{incident_id}", response_model=IncidentRead)
def update_incident(
    incident_id: int,
    payload: IncidentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> IncidentRead:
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
    return _enrich(db, [incident])[0]
