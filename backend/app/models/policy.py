"""Policy model (configurable rules for the policy engine)."""
from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base, IntPKMixin, TimestampMixin, str_enum
from app.models.enums import ResponseAction


class Policy(Base, IntPKMixin, TimestampMixin):
    __tablename__ = "policies"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # Matchers over {sensitivity, risk_level, role, action, destination}
    conditions: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    response: Mapped[ResponseAction] = mapped_column(str_enum(ResponseAction), nullable=False)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
