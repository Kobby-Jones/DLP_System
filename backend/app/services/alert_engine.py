"""Alert engine: turn serious policy decisions into alerts and incidents.

A decision whose response is warn / alert / block raises an Alert (log and allow
are silent). High-severity alerts (alert/block) are grouped into an open Incident
per offending user, so a burst of risky activity becomes one investigable case.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.alert import Alert, Incident
from app.models.behaviour import BehaviourEvent, Decision
from app.models.enums import (
    AlertSeverity,
    AlertStatus,
    IncidentStatus,
    ResponseAction,
)

# Which responses raise alerts, and at what severity.
_SEVERITY: dict[ResponseAction, AlertSeverity] = {
    ResponseAction.WARN: AlertSeverity.MEDIUM,
    ResponseAction.ALERT: AlertSeverity.HIGH,
    ResponseAction.BLOCK: AlertSeverity.CRITICAL,
}
_GROUPED_SEVERITIES = {AlertSeverity.HIGH, AlertSeverity.CRITICAL}


def severity_for(response: ResponseAction) -> AlertSeverity | None:
    return _SEVERITY.get(response)


def _subject_name(db: Session, user_id: int) -> str:
    """The offending user's name, for the incident title people actually read."""
    from app.models.user import User

    user = db.get(User, user_id)
    if user is None:
        return f"User #{user_id}"
    return user.full_name or user.email or f"User #{user_id}"


def _find_or_create_incident(db: Session, user_id: int, severity: AlertSeverity) -> Incident:
    """Find the open incident for this user, or open one.

    Grouping keys off `subject_user_id`, not the title. Matching on the title
    string is what forced titles to be machine-stable ("Data-loss risk for user
    #2") and made every incident reference in the UI unreadable; with a real
    column to group on, the title is free to name the person.
    """
    incident = db.scalar(
        select(Incident).where(
            Incident.subject_user_id == user_id,
            Incident.status.in_([IncidentStatus.OPEN, IncidentStatus.INVESTIGATING]),
        )
    )
    if incident is None:
        incident = Incident(
            title=f"Data-loss risk: {_subject_name(db, user_id)}",
            description="Automatically opened from high-severity DLP alerts.",
            severity=severity,
            status=IncidentStatus.OPEN,
            subject_user_id=user_id,
        )
        db.add(incident)
        db.flush()
    return incident


def raise_for_decision(db: Session, decision: Decision) -> Alert | None:
    """Create an Alert (and maybe an Incident) for a decision. Returns the alert,
    or None if the decision's response doesn't warrant one. Caller commits."""
    severity = severity_for(decision.final_response)
    if severity is None:
        return None

    event = db.get(BehaviourEvent, decision.behaviour_event_id)
    action = event.action.value if event else "unknown"
    destination = (event.channel if event else None) or "local"
    user_id = event.user_id if event else None

    alert = Alert(
        decision_id=decision.id,
        severity=severity,
        title=f"{decision.final_response.value.title()}: {action} via {destination}",
        message=decision.reason,
        status=AlertStatus.OPEN,
    )

    if severity in _GROUPED_SEVERITIES and user_id is not None:
        incident = _find_or_create_incident(db, user_id, severity)
        alert.incident_id = incident.id
        # Escalate incident severity if this alert is worse.
        if severity == AlertSeverity.CRITICAL:
            incident.severity = AlertSeverity.CRITICAL
            db.add(incident)

    db.add(alert)
    db.flush()
    return alert
