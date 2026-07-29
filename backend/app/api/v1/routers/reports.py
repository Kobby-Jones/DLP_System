"""Dashboard statistics, analytics summary, live-event feed, and CSV export."""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.filters import DateRange, date_range
from app.db.session import get_db
from app.models.alert import Alert
from app.models.audit import AuditLog
from app.models.behaviour import Decision
from app.models.enums import RoleName
from app.services import labels, reports_service

router = APIRouter(tags=["reports"])

_VIEW = (RoleName.ADMIN, RoleName.SUPERVISOR, RoleName.AUDITOR)


@router.get("/dashboard/stats")
def dashboard_stats(db: Session = Depends(get_db), _=Depends(require_roles(*_VIEW))) -> dict:
    return reports_service.dashboard_stats(db)


@router.get("/dashboard/live-events")
def live_events(
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _=Depends(require_roles(*_VIEW)),
) -> list[dict]:
    return reports_service.live_events(db, limit=limit)


@router.get("/reports/summary")
def report_summary(
    days: int = Query(7, ge=1, le=3650, description="Fallback window when no period is given"),
    granularity: str = Query(
        "day", pattern="^(day|week|month)$",
        description="Bucket size for the events series",
    ),
    range_: DateRange = Depends(date_range),
    db: Session = Depends(get_db),
    _=Depends(require_roles(*_VIEW)),
) -> dict:
    """Analytics for a date range. `period` (or since/until) sets the range;
    `granularity` sets whether the series is bucketed by day, week or month."""
    summary = reports_service.report_summary(
        db,
        days=None if not range_.is_open else days,
        since=range_.since,
        until=range_.until,
        granularity=granularity,
    )
    summary["period"] = range_.period
    summary["range_label"] = range_.describe()
    return summary


def _stream_csv(header: list[str], rows) -> StreamingResponse:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(header)
    for r in rows:
        writer.writerow(r)
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=report.csv"},
    )


@router.get("/reports/export")
def export_report(
    dataset: str = Query("decisions", pattern="^(decisions|alerts|audit)$"),
    range_: DateRange = Depends(date_range),
    db: Session = Depends(get_db),
    _=Depends(require_roles(*_VIEW)),
) -> StreamingResponse:
    """CSV export honouring the same date filter as the on-screen views, so a
    downloaded report matches what the person was looking at.

    Names are resolved into the export as well: a spreadsheet of "user #2" rows
    is no more useful than a screen of them.
    """
    if dataset == "decisions":
        stmt = range_.apply(select(Decision), Decision.decided_at)
        rows = db.scalars(stmt.order_by(Decision.id)).all()
        header = ["id", "behaviour_event_id", "risk_level", "final_response",
                  "matched_policy_id", "decided_at"]
        data = [
            [d.id, d.behaviour_event_id, d.risk_level.value, d.final_response.value,
             d.matched_policy_id, d.decided_at.isoformat() if d.decided_at else ""]
            for d in rows
        ]
    elif dataset == "alerts":
        stmt = range_.apply(select(Alert), Alert.created_at)
        rows = list(db.scalars(stmt.order_by(Alert.id)).all())
        incident_names = labels.incident_titles(db, [a.incident_id for a in rows])
        assignee_names = labels.user_names(db, [a.assigned_to for a in rows])
        header = ["id", "severity", "status", "title", "incident", "assigned_to", "created_at"]
        data = [
            [a.id, a.severity.value, a.status.value, a.title,
             incident_names.get(a.incident_id, "") if a.incident_id else "",
             assignee_names.get(a.assigned_to, "") if a.assigned_to else "",
             a.created_at.isoformat()]
            for a in rows
        ]
    else:  # audit
        stmt = range_.apply(select(AuditLog), AuditLog.created_at)
        rows = list(db.scalars(stmt.order_by(AuditLog.id)).all())
        actor_names = labels.user_names(db, [a.actor_user_id for a in rows])
        entity_names = labels.entity_labels(db, [(a.entity_type, a.entity_id) for a in rows])
        header = ["id", "actor_type", "actor", "action", "entity_type", "entity", "created_at"]
        data = [
            [a.id,
             a.actor_type.value if hasattr(a.actor_type, "value") else a.actor_type,
             actor_names.get(a.actor_user_id, ""),
             a.action,
             a.entity_type,
             entity_names.get((a.entity_type, a.entity_id), ""),
             a.created_at.isoformat()]
            for a in rows
        ]
    return _stream_csv(header, data)
