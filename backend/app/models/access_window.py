"""Access windows: when a person is permitted to handle sensitive data.

The behaviour model infers whether a time *looks* unusual. An access window is
the opposite: the administrator states outright when someone is allowed to work
with sensitive files, and anything outside that statement is acted on
immediately — no inference, no waiting for a model to agree.

Each row is one permitted period for one user, e.g. "Mon-Fri 08:00-17:00".
A user with no active windows is unrestricted (the behaviour model still
applies). A user WITH windows is restricted to them: sensitive activity at any
other time gets `outside_response` (block, alert or warn), chosen per rule by
the administrator.

Times are wall-clock times in the organisation's timezone (the
`organisation.timezone` setting), because "eight in the morning" means the
firm's morning, not UTC.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base, IntPKMixin, TimestampMixin, str_enum
from app.models.enums import ResponseAction

# Monday=0 … Sunday=6, matching datetime.weekday() and the behaviour features.
ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]
WEEKDAYS = [0, 1, 2, 3, 4]
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class AccessWindow(Base, IntPKMixin, TimestampMixin):
    __tablename__ = "access_windows"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    # Days this window covers, as a JSON-ish comma string ("0,1,2,3,4").
    days: Mapped[str] = mapped_column(String(32), nullable=False, default="0,1,2,3,4")
    # Minutes from midnight, so comparisons are plain integers and there is no
    # timezone ambiguity stored in the row itself.
    start_minute: Mapped[int] = mapped_column(Integer, nullable=False, default=8 * 60)
    end_minute: Mapped[int] = mapped_column(Integer, nullable=False, default=17 * 60)
    # What happens to sensitive activity OUTSIDE this window.
    outside_response: Mapped[ResponseAction] = mapped_column(
        str_enum(ResponseAction), nullable=False, default=ResponseAction.BLOCK
    )
    # If True (default) the window only governs sensitive documents; if False it
    # governs every action by that user.
    sensitive_only: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    user: Mapped["User"] = relationship(foreign_keys=[user_id])  # noqa: F821

    # ---------------------------------------------------------------- logic --
    def day_list(self) -> list[int]:
        out: list[int] = []
        for part in (self.days or "").split(","):
            part = part.strip()
            if part.isdigit() and 0 <= int(part) <= 6:
                out.append(int(part))
        return sorted(set(out))

    def covers(self, moment: dt.datetime) -> bool:
        """True if `moment` (already in the organisation's timezone) is inside
        this permitted window.

        A window whose end is at or before its start is treated as crossing
        midnight (e.g. 22:00-06:00), with the days naming the day it STARTS.
        """
        minute = moment.hour * 60 + moment.minute
        days = self.day_list()
        if not days:
            return False
        if self.start_minute < self.end_minute:
            return moment.weekday() in days and self.start_minute <= minute < self.end_minute
        # Overnight window: evening portion on the listed day, morning portion
        # on the following day.
        if moment.weekday() in days and minute >= self.start_minute:
            return True
        previous_day = (moment.weekday() - 1) % 7
        return previous_day in days and minute < self.end_minute

    def describe(self) -> str:
        days = self.day_list()
        if days == ALL_DAYS:
            day_text = "every day"
        elif days == WEEKDAYS:
            day_text = "Mon-Fri"
        else:
            day_text = ",".join(DAY_NAMES[d] for d in days) or "no days"
        return f"{day_text} {_hhmm(self.start_minute)}-{_hhmm(self.end_minute)}"


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"
