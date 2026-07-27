"""BehaviourEvent and Decision models."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base, IntPKMixin, str_enum
from app.models.enums import ActionType, ResponseAction, RiskLevel


class BehaviourEvent(Base, IntPKMixin):
    __tablename__ = "behaviour_events"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id"), nullable=True)
    file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"), nullable=True)
    action: Mapped[ActionType] = mapped_column(str_enum(ActionType), nullable=False)
    channel: Mapped[str | None] = mapped_column(String(64), nullable=True)
    file_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    total_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sensitivity_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    features: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    occurred_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    received_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    decision: Mapped["Decision | None"] = relationship(
        back_populates="behaviour_event", uselist=False
    )


class Decision(Base, IntPKMixin):
    """Policy-engine output: the audit spine linking event -> classification ->
    policy -> response."""

    __tablename__ = "decisions"

    behaviour_event_id: Mapped[int] = mapped_column(
        ForeignKey("behaviour_events.id"), nullable=False, index=True
    )
    classification_id: Mapped[int | None] = mapped_column(
        ForeignKey("classifications.id"), nullable=True
    )
    behaviour_model_id: Mapped[int | None] = mapped_column(
        ForeignKey("models.id"), nullable=True
    )
    matched_policy_id: Mapped[int | None] = mapped_column(
        ForeignKey("policies.id"), nullable=True
    )
    # Set when an active authorization downgraded the policy response to LOG —
    # the audit trail shows not just what happened but under whose grant.
    authorization_id: Mapped[int | None] = mapped_column(
        ForeignKey("authorizations.id"), nullable=True, index=True
    )
    risk_level: Mapped[RiskLevel] = mapped_column(str_enum(RiskLevel), nullable=False)
    final_response: Mapped[ResponseAction] = mapped_column(
        str_enum(ResponseAction), nullable=False
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )

    behaviour_event: Mapped["BehaviourEvent"] = relationship(back_populates="decision")
    alerts: Mapped[list["Alert"]] = relationship(back_populates="decision")  # noqa: F821
