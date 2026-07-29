"""A single date-range filter shared by every list endpoint.

Alerts, incidents, audit logs, devices and reports all needed the same thing —
"show me today / this week / this month" — so they all use this one dependency
rather than each router inventing its own parameters. One vocabulary means the
front end can ship one filter control and point it at any of them.

Calendar periods are resolved against the *viewer's* clock, not the server's.
`today` has to mean today where the person is sitting, so the browser sends its
UTC offset in minutes (`tz_offset`, exactly what `-new Date().getTimezoneOffset()`
returns) and the boundaries are computed in that local frame before being
converted back to UTC for the query. Without this, a user in UTC+13 sees "today"
start halfway through their afternoon.
"""
from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass

from fastapi import Query

# Rolling windows: value -> number of days back from now.
_ROLLING_DAYS = {
    "24h": 1,
    "7d": 7,
    "30d": 30,
    "90d": 90,
    "365d": 365,
}

# Calendar-aligned periods, resolved in the viewer's local time.
_CALENDAR = ("today", "yesterday", "this_week", "this_month", "this_year")

PERIODS = ("all", *_CALENDAR, *_ROLLING_DAYS)

PERIOD_DESCRIPTION = (
    "Date range to return. Calendar periods (today, yesterday, this_week, "
    "this_month, this_year) are resolved in the viewer's local time; rolling "
    "windows (24h, 7d, 30d, 90d, 365d) count back from now. Use 'all' for no "
    "limit, or pass since/until directly for a custom range."
)


@dataclass(frozen=True)
class DateRange:
    """Resolved [since, until) bounds in UTC. Either end may be open."""

    since: dt.datetime | None
    until: dt.datetime | None
    period: str
    tz_offset: int

    @property
    def is_open(self) -> bool:
        return self.since is None and self.until is None

    def apply(self, stmt, column):
        """Add the range to a SQLAlchemy select over `column`."""
        if self.since is not None:
            stmt = stmt.where(column >= self.since)
        if self.until is not None:
            stmt = stmt.where(column < self.until)
        return stmt

    def describe(self) -> str:
        if self.is_open:
            return "all time"
        local_since = _to_local(self.since, self.tz_offset)
        local_until = _to_local(self.until, self.tz_offset)
        if local_since and local_until:
            return f"{local_since:%d %b %Y} to {local_until:%d %b %Y}"
        if local_since:
            return f"since {local_since:%d %b %Y}"
        return f"before {local_until:%d %b %Y}"


def _to_local(moment: dt.datetime | None, tz_offset: int) -> dt.datetime | None:
    if moment is None:
        return None
    return moment + dt.timedelta(minutes=tz_offset)


def _to_utc(local: dt.datetime, tz_offset: int) -> dt.datetime:
    return (local - dt.timedelta(minutes=tz_offset)).replace(tzinfo=dt.timezone.utc)


def resolve(
    period: str = "all",
    since: dt.datetime | None = None,
    until: dt.datetime | None = None,
    tz_offset: int = 0,
    now: dt.datetime | None = None,
) -> DateRange:
    """Turn a period name (plus optional explicit bounds) into UTC boundaries.

    Explicit `since`/`until` always win over the period, so a custom range needs
    no special period value. An unrecognised period is treated as 'all' rather
    than rejected: a stale bookmark should show data, not an error page.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    tz_offset = max(-840, min(840, int(tz_offset or 0)))  # UTC-14 .. UTC+14
    period = (period or "all").lower()

    resolved_since: dt.datetime | None = None
    resolved_until: dt.datetime | None = None

    if period in _ROLLING_DAYS:
        resolved_since = now - dt.timedelta(days=_ROLLING_DAYS[period])
    elif period in _CALENDAR:
        local_now = _to_local(now, tz_offset)
        assert local_now is not None
        midnight = local_now.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)

        if period == "today":
            start, end = midnight, midnight + dt.timedelta(days=1)
        elif period == "yesterday":
            start, end = midnight - dt.timedelta(days=1), midnight
        elif period == "this_week":
            start = midnight - dt.timedelta(days=midnight.weekday())  # Monday
            end = start + dt.timedelta(days=7)
        elif period == "this_month":
            start = midnight.replace(day=1)
            last_day = calendar.monthrange(start.year, start.month)[1]
            end = start.replace(day=last_day) + dt.timedelta(days=1)
        else:  # this_year
            start = midnight.replace(month=1, day=1)
            end = start.replace(year=start.year + 1)

        resolved_since = _to_utc(start, tz_offset)
        resolved_until = _to_utc(end, tz_offset)

    if since is not None:
        resolved_since = _ensure_utc(since)
    if until is not None:
        resolved_until = _ensure_utc(until)

    return DateRange(
        since=resolved_since,
        until=resolved_until,
        period=period,
        tz_offset=tz_offset,
    )


def _ensure_utc(moment: dt.datetime) -> dt.datetime:
    """Treat a naive datetime from the query string as UTC."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc)


def date_range(
    period: str = Query("all", description=PERIOD_DESCRIPTION),
    since: dt.datetime | None = Query(None, description="Custom range start (inclusive)"),
    until: dt.datetime | None = Query(None, description="Custom range end (exclusive)"),
    tz_offset: int = Query(
        0, ge=-840, le=840,
        description="Viewer's UTC offset in minutes, as -new Date().getTimezoneOffset()",
    ),
) -> DateRange:
    """FastAPI dependency: `range_: DateRange = Depends(date_range)`."""
    return resolve(period=period, since=since, until=until, tz_offset=tz_offset)
