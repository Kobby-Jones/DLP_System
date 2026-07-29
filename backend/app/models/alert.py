"""Alert and Incident models."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base, IntPKMixin, TimestampMixin, str_enum
from app.models.enums import AlertSeverity, AlertStatus, IncidentStatus


class Incident(Base, IntPKMixin, TimestampMixin):
    __tablename__ = "incidents"

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    severity: Mapped[AlertSeverity] = mapped_column(
        str_enum(AlertSeverity), default=AlertSeverity.MEDIUM, nullable=False
    )
    status: Mapped[IncidentStatus] = mapped_column(
        str_enum(IncidentStatus), default=IncidentStatus.OPEN, nullable=False
    )
    opened_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    # Who the incident is *about*. Auto-opened incidents group by this, which is
    # what lets the title carry the person's actual name: grouping used to key
    # off the title string itself, so the title had to stay machine-stable and
    # ended up reading "Data-loss risk for user #2".
    subject_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), nullable=True, index=True
    )
    closed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    alerts: Mapped[list["Alert"]] = relationship(back_populates="incident")


class Alert(Base, IntPKMixin, TimestampMixin):
    __tablename__ = "alerts"

    decision_id: Mapped[int | None] = mapped_column(
        ForeignKey("decisions.id"), nullable=True
    )
    incident_id: Mapped[int | None] = mapped_column(
        ForeignKey("incidents.id"), nullable=True
    )
    severity: Mapped[AlertSeverity] = mapped_column(
        str_enum(AlertSeverity), default=AlertSeverity.MEDIUM, nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[AlertStatus] = mapped_column(
        str_enum(AlertStatus), default=AlertStatus.OPEN, nullable=False, index=True
    )
    assigned_to: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    decision: Mapped["Decision | None"] = relationship(back_populates="alerts")  # noqa: F821
    incident: Mapped["Incident | None"] = relationship(back_populates="alerts")
