"""Dashboard statistics, analytics summary, live-event feed, and CSV export."""
from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.alert import Alert
from app.models.audit import AuditLog
from app.models.behaviour import Decision
from app.models.enums import RoleName
from app.services import reports_service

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
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db),
    _=Depends(require_roles(*_VIEW)),
) -> dict:
    return reports_service.report_summary(db, days=days)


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
    db: Session = Depends(get_db),
    _=Depends(require_roles(*_VIEW)),
) -> StreamingResponse:
    if dataset == "decisions":
        rows = db.scalars(select(Decision).order_by(Decision.id)).all()
        header = ["id", "behaviour_event_id", "risk_level", "final_response", "matched_policy_id", "decided_at"]
        data = [
            [d.id, d.behaviour_event_id, d.risk_level.value, d.final_response.value,
             d.matched_policy_id, d.decided_at.isoformat() if d.decided_at else ""]
            for d in rows
        ]
    elif dataset == "alerts":
        rows = db.scalars(select(Alert).order_by(Alert.id)).all()
        header = ["id", "severity", "status", "title", "incident_id", "assigned_to", "created_at"]
        data = [
            [a.id, a.severity.value, a.status.value, a.title, a.incident_id, a.assigned_to,
             a.created_at.isoformat()]
            for a in rows
        ]
    else:  # audit
        rows = db.scalars(select(AuditLog).order_by(AuditLog.id)).all()
        header = ["id", "actor_type", "actor_user_id", "action", "entity_type", "entity_id", "created_at"]
        data = [
            [a.id, a.actor_type.value, a.actor_user_id, a.action, a.entity_type, a.entity_id,
             a.created_at.isoformat()]
            for a in rows
        ]
    return _stream_csv(header, data)
