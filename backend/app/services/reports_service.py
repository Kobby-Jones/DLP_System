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


GRANULARITIES = ("day", "week", "month")


def _bucket(day: dt.date, granularity: str) -> tuple[str, str]:
    """Map a calendar date to its (bucket key, human label)."""
    if granularity == "month":
        return day.strftime("%Y-%m"), day.strftime("%b %Y")
    if granularity == "week":
        monday = day - dt.timedelta(days=day.weekday())
        return monday.isoformat(), f"w/c {monday.strftime('%d %b')}"
    return day.isoformat(), day.strftime("%d %b")


def _parse_day(value) -> dt.date | None:
    """func.date() returns a date on PostgreSQL and a string on SQLite."""
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _event_series(
    db: Session,
    since: dt.datetime | None,
    until: dt.datetime | None,
    granularity: str,
) -> list[dict]:
    """Event counts bucketed by day, week or month.

    Grouping is done by calendar day in SQL (portable across SQLite and
    PostgreSQL) and rolled up into weeks or months in Python, which avoids
    depending on dialect-specific date functions like strftime or date_trunc.
    """
    day_expr = func.date(BehaviourEvent.occurred_at)
    stmt = select(day_expr, func.count())
    if since is not None:
        stmt = stmt.where(BehaviourEvent.occurred_at >= since)
    if until is not None:
        stmt = stmt.where(BehaviourEvent.occurred_at < until)
    rows = db.execute(stmt.group_by(day_expr).order_by(day_expr)).all()

    buckets: dict[str, dict] = {}
    for raw_day, count in rows:
        day = _parse_day(raw_day)
        if day is None:
            continue
        key, label = _bucket(day, granularity)
        entry = buckets.setdefault(key, {"date": key, "label": label, "count": 0})
        entry["count"] += int(count)
    return [buckets[k] for k in sorted(buckets)]


def _filtered_count_by(db: Session, column, date_column, since, until) -> dict[str, int]:
    stmt = select(column, func.count())
    if since is not None:
        stmt = stmt.where(date_column >= since)
    if until is not None:
        stmt = stmt.where(date_column < until)
    rows = db.execute(stmt.group_by(column)).all()
    return {_enum_val(k): int(n) for k, n in rows}


def report_summary(
    db: Session,
    days: int | None = 7,
    since: dt.datetime | None = None,
    until: dt.datetime | None = None,
    granularity: str = "day",
) -> dict:
    """Analytics over a date range, bucketed by day, week or month.

    `days` is kept for the original callers; passing `since`/`until` overrides
    it, which is how the date filter drives this endpoint.
    """
    granularity = granularity if granularity in GRANULARITIES else "day"
    if since is None and until is None and days:
        since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)

    range_days = days
    if since is not None:
        end = until or dt.datetime.now(dt.timezone.utc)
        range_days = max(1, (end - since).days)

    return {
        "range_days": range_days,
        "granularity": granularity,
        "since": since.isoformat() if since else None,
        "until": until.isoformat() if until else None,
        "events_per_day": _event_series(db, since, until, granularity),
        "decisions_by_response": _filtered_count_by(
            db, Decision.final_response, Decision.decided_at, since, until
        ),
        "alerts_by_severity": _filtered_count_by(
            db, Alert.severity, Alert.created_at, since, until
        ),
        "risk_by_level": _filtered_count_by(
            db, Decision.risk_level, Decision.decided_at, since, until
        ),
        "classification_by_class": _filtered_count_by(
            db, Classification.predicted_class, Classification.classified_at, since, until
        ),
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
