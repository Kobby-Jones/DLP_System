"""Access-window service: does this event fall outside the user's allowed hours?

`evaluate` is the hook the decision service calls. It answers one question —
"is this person permitted to be doing this right now?" — using only rules an
administrator typed into the dashboard, so the outcome is instant, explainable
and completely independent of the behaviour model.
"""
from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.access_window import AccessWindow
from app.models.enums import ResponseAction

logger = logging.getLogger(__name__)

# Response severity, so a window can only ever escalate a decision.
SEVERITY = {
    ResponseAction.ALLOW: 0,
    ResponseAction.LOG: 1,
    ResponseAction.WARN: 2,
    ResponseAction.ALERT: 3,
    ResponseAction.BLOCK: 4,
}


class AccessWindowError(ValueError):
    pass


@dataclass
class WindowOutcome:
    """Result of checking an event against a user's access windows."""
    outside: bool
    response: ResponseAction | None       # what to escalate to, if outside
    window_id: int | None                 # the rule that decided it
    reason: str | None


def org_timezone(db: Session) -> dt.tzinfo:
    """The firm's timezone from Settings, falling back to UTC if unset/invalid."""
    from app.services import settings_service

    name = "UTC"
    try:
        for setting in settings_service.get_all(db):
            if setting["key"] == "organisation.timezone":
                name = str(setting["value"])
                break
    except Exception:  # pragma: no cover - settings unavailable
        return dt.timezone.utc
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(name)
    except Exception:
        logger.warning("Unknown organisation.timezone '%s'; using UTC", name)
        return dt.timezone.utc


def for_user(db: Session, user_id: int, active_only: bool = True) -> list[AccessWindow]:
    stmt = select(AccessWindow).where(AccessWindow.user_id == user_id)
    if active_only:
        stmt = stmt.where(AccessWindow.is_active.is_(True))
    return list(db.scalars(stmt.order_by(AccessWindow.id)).all())


def evaluate(
    db: Session,
    *,
    user_id: int | None,
    is_sensitive: bool,
    occurred_at: dt.datetime | None = None,
) -> WindowOutcome:
    """Check an event against the user's access windows.

    Returns `outside=False` when the user is unrestricted (no active windows),
    when the moment falls inside one of them, or when the windows only govern
    sensitive data and this event is not sensitive.
    """
    if user_id is None:
        return WindowOutcome(False, None, None, None)
    windows = for_user(db, user_id)
    if not windows:
        return WindowOutcome(False, None, None, None)

    relevant = [w for w in windows if is_sensitive or not w.sensitive_only]
    if not relevant:
        return WindowOutcome(False, None, None, None)

    moment = occurred_at or dt.datetime.now(dt.timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    local = moment.astimezone(org_timezone(db))

    if any(w.covers(local) for w in relevant):
        return WindowOutcome(False, None, None, None)

    # Outside every permitted window: the strictest rule decides.
    strictest = max(relevant, key=lambda w: SEVERITY.get(w.outside_response, 0))
    allowed = "; ".join(w.describe() for w in relevant)
    reason = (
        f"Outside the hours set for this user ({allowed}); "
        f"activity at {local.strftime('%a %H:%M')} is not permitted"
    )
    return WindowOutcome(True, strictest.outside_response, strictest.id, reason)


# ------------------------------------------------------------------- CRUD ----
def _parse_days(days: list[int]) -> str:
    cleaned = sorted({int(d) for d in days})
    if not cleaned or any(d < 0 or d > 6 for d in cleaned):
        raise AccessWindowError("Select at least one day (Monday=0 … Sunday=6)")
    return ",".join(str(d) for d in cleaned)


def create(
    db: Session,
    *,
    user_id: int,
    label: str,
    days: list[int],
    start_minute: int,
    end_minute: int,
    outside_response: ResponseAction,
    sensitive_only: bool = True,
    note: str | None = None,
    created_by: int | None = None,
) -> AccessWindow:
    """Validate and store a permitted window. Caller commits."""
    if not label.strip():
        raise AccessWindowError("A label is required")
    for value, name in ((start_minute, "start"), (end_minute, "end")):
        if not 0 <= value <= 24 * 60:
            raise AccessWindowError(f"The {name} time must be a valid time of day")
    if start_minute == end_minute:
        raise AccessWindowError("Start and end times cannot be identical")
    if outside_response not in SEVERITY or outside_response == ResponseAction.ALLOW:
        raise AccessWindowError("Outside-hours response must be warn, alert or block")

    window = AccessWindow(
        user_id=user_id,
        label=label.strip(),
        days=_parse_days(days),
        start_minute=start_minute,
        end_minute=end_minute,
        outside_response=outside_response,
        sensitive_only=sensitive_only,
        note=note,
        created_by=created_by,
    )
    db.add(window)
    db.flush()
    return window


def set_active(db: Session, window: AccessWindow, active: bool) -> AccessWindow:
    window.is_active = active
    db.add(window)
    db.flush()
    return window


def delete(db: Session, window: AccessWindow) -> None:
    """Access windows carry no history of their own, so removal is a real
    delete (the decisions they produced keep their recorded reason)."""
    db.delete(window)
    db.flush()
