"""Authorization model: a time-boxed exemption for a sensitive action.

An authorization lets a specific user perform activity that policy would
otherwise stop — WITHOUT hiding it. When a matching authorization is active,
the decision engine downgrades warn/alert/block to LOG: the action proceeds,
but the event, decision and audit trail still record it, tagged with which
authorization permitted it and who granted it.

Deliberate constraints (the two-person rule, and no permanent holes):
- granted_by must be a different user from the beneficiary
- expires_at is mandatory — every exemption ends by itself
- revocation is a timestamp, not a delete, so history is preserved
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base, IntPKMixin, TimestampMixin


class Authorization(Base, IntPKMixin, TimestampMixin):
    __tablename__ = "authorizations"

    # Who the exemption is for (required — exemptions are per person, never global).
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    # Optional scoping: null = any. Narrower grants are safer, so the UI
    # encourages setting these, but a fully scoped grant isn't always practical.
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id"), nullable=True)
    action: Mapped[str | None] = mapped_column(String(50), nullable=True)
    channel: Mapped[str | None] = mapped_column(String(50), nullable=True)

    granted_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)

    starts_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    revoked_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    user: Mapped["User"] = relationship(foreign_keys=[user_id])  # noqa: F821
    grantor: Mapped["User"] = relationship(foreign_keys=[granted_by])  # noqa: F821

    def is_active(self, at: dt.datetime) -> bool:
        starts = _aware(self.starts_at)
        expires = _aware(self.expires_at)
        return self.revoked_at is None and starts <= at < expires


def _aware(value: dt.datetime) -> dt.datetime:
    """SQLite returns naive datetimes even for timezone=True columns; treat
    naive values as UTC so comparisons never raise."""
    return value if value.tzinfo is not None else value.replace(tzinfo=dt.timezone.utc)
