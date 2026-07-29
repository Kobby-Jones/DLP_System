"""Alert management: list, view, acknowledge/resolve/dismiss, assign."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.filters import DateRange, date_range
from app.db.session import get_db
from app.models.alert import Alert
from app.models.behaviour import BehaviourEvent, Decision
from app.models.enums import AlertSeverity, AlertStatus, RoleName
from app.models.user import User
from app.schemas.alert import AlertRead, AlertUpdate
from app.schemas.common import Page
from app.services import audit_service, labels

router = APIRouter(prefix="/alerts", tags=["alerts"])


def _enrich(db: Session, rows: list[Alert]) -> list[AlertRead]:
    """Attach readable names to a page of alerts, in a fixed number of queries.

    An alert points at a decision, which points at the behaviour event that
    carries the user and device. Walking that chain per row would be four
    queries per alert; here each hop is resolved once for the whole page.
    """
    if not rows:
        return []

    decision_ids = [a.decision_id for a in rows if a.decision_id is not None]
    decisions = {
        d.id: d
        for d in db.scalars(select(Decision).where(Decision.id.in_(decision_ids or [-1]))).all()
    }
    event_ids = [d.behaviour_event_id for d in decisions.values() if d.behaviour_event_id]
    events = {
        e.id: e
        for e in db.scalars(
            select(BehaviourEvent).where(BehaviourEvent.id.in_(event_ids or [-1]))
        ).all()
    }

    def event_for(alert: Alert) -> BehaviourEvent | None:
        decision = decisions.get(alert.decision_id) if alert.decision_id else None
        if decision is None or decision.behaviour_event_id is None:
            return None
        return events.get(decision.behaviour_event_id)

    user_ids = [e.user_id for e in events.values()] + [a.assigned_to for a in rows]
    names = labels.user_names(db, user_ids)
    hostnames = labels.device_names(db, [e.device_id for e in events.values()])
    incident_names = labels.incident_titles(db, [a.incident_id for a in rows])

    out: list[AlertRead] = []
    for alert in rows:
        event = event_for(alert)
        read = AlertRead.model_validate(alert)
        read.incident_title = (
            incident_names.get(alert.incident_id) if alert.incident_id else None
        )
        read.assigned_to_name = names.get(alert.assigned_to) if alert.assigned_to else None
        if event is not None:
            read.user_id = event.user_id
            read.user_name = names.get(event.user_id) if event.user_id else None
            read.device_id = event.device_id
            read.device_hostname = (
                hostnames.get(event.device_id) if event.device_id else None
            )
            read.action = event.action.value if hasattr(event.action, "value") else event.action
            read.channel = event.channel
        out.append(read)
    return out


@router.get("", response_model=Page[AlertRead])
def list_alerts(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: AlertStatus | None = Query(None),
    severity: AlertSeverity | None = Query(None),
    range_: DateRange = Depends(date_range),
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> Page[AlertRead]:
    stmt = select(Alert)
    if status:
        stmt = stmt.where(Alert.status == status)
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    stmt = range_.apply(stmt, Alert.created_at)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Alert.id.desc()).limit(limit).offset(offset)).all()
    return Page[AlertRead](
        items=_enrich(db, list(rows)), total=total, limit=limit, offset=offset
    )


@router.get("/{alert_id}", response_model=AlertRead)
def get_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    _=Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)),
) -> AlertRead:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    return _enrich(db, [alert])[0]


@router.patch("/{alert_id}", response_model=AlertRead)
def update_alert(
    alert_id: int,
    payload: AlertUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(RoleName.ADMIN, RoleName.SUPERVISOR)),
) -> AlertRead:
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
    return _enrich(db, [alert])[0]
