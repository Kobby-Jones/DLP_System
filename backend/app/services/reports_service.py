"""Aggregations for dashboard statistics and reports."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.alert import Alert, Incident
from app.models.behaviour import BehaviourEvent, Decision
from app.models.device import Device
from app.models.enums import AlertStatus, DeviceStatus, IncidentStatus
from app.models.file import Classification, File
from app.models.user import User


def _enum_val(v):
    return v.value if hasattr(v, "value") else v


def _count_by(db: Session, column) -> dict[str, int]:
    rows = db.execute(select(column, func.count()).group_by(column)).all()
    return {_enum_val(k): int(n) for k, n in rows}


def _count(db: Session, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def dashboard_stats(db: Session) -> dict:
    return {
        "events_total": _count(db, BehaviourEvent),
        "decisions_total": _count(db, Decision),
        "decisions_by_response": _count_by(db, Decision.final_response),
        "risk_by_level": _count_by(db, Decision.risk_level),
        "alerts_total": _count(db, Alert),
        "alerts_open": int(
            db.scalar(select(func.count()).select_from(Alert).where(Alert.status == AlertStatus.OPEN)) or 0
        ),
        "alerts_by_severity": _count_by(db, Alert.severity),
        "incidents_total": _count(db, Incident),
        "incidents_open": int(
            db.scalar(
                select(func.count()).select_from(Incident).where(
                    Incident.status.in_([IncidentStatus.OPEN, IncidentStatus.INVESTIGATING])
                )
            ) or 0
        ),
        "files_scanned": _count(db, File),
        "classifications_total": _count(db, Classification),
        "classification_by_sensitivity": _count_by(db, Classification.sensitivity_label),
        "devices_enrolled": int(
            db.scalar(select(func.count()).select_from(Device).where(Device.status == DeviceStatus.ENROLLED)) or 0
        ),
        "users_total": _count(db, User),
    }


def report_summary(db: Session, days: int = 7) -> dict:
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    # Events per day (grouped by calendar date of occurrence).
    day = func.date(BehaviourEvent.occurred_at)
    series_rows = db.execute(
        select(day, func.count())
        .where(BehaviourEvent.occurred_at >= since)
        .group_by(day)
        .order_by(day)
    ).all()
    events_per_day = [{"date": str(d), "count": int(n)} for d, n in series_rows]

    return {
        "range_days": days,
        "events_per_day": events_per_day,
        "decisions_by_response": _count_by(db, Decision.final_response),
        "alerts_by_severity": _count_by(db, Alert.severity),
        "risk_by_level": _count_by(db, Decision.risk_level),
        "classification_by_class": _count_by(db, Classification.predicted_class),
    }


def live_events(db: Session, limit: int = 20) -> list[dict]:
    rows = db.scalars(
        select(BehaviourEvent).order_by(BehaviourEvent.id.desc()).limit(limit)
    ).all()
    out = []
    for ev in rows:
        decision = db.scalar(select(Decision).where(Decision.behaviour_event_id == ev.id))
        out.append(
            {
                "id": ev.id,
                "user_id": ev.user_id,
                "device_id": ev.device_id,
                "action": _enum_val(ev.action),
                "channel": ev.channel,
                "sensitivity_score": ev.sensitivity_score,
                "occurred_at": ev.occurred_at.isoformat() if ev.occurred_at else None,
                "response": _enum_val(decision.final_response) if decision else None,
                "risk_level": _enum_val(decision.risk_level) if decision else None,
            }
        )
    return out
