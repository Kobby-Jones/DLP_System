"""File and Classification models. File stores metadata only (no raw content)."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import BigInteger, DateTime, Float, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base, IntPKMixin, str_enum
from app.models.enums import DocumentClass, SensitivityLabel


class File(Base, IntPKMixin):
    __tablename__ = "files"

    file_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    file_name: Mapped[str] = mapped_column(String(512), nullable=False)
    file_extension: Mapped[str | None] = mapped_column(String(32), nullable=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    source_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id"), nullable=True)
    owner_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    first_seen_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_seen_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    classifications: Mapped[list["Classification"]] = relationship(back_populates="file")


class Classification(Base, IntPKMixin):
    __tablename__ = "classifications"

    file_id: Mapped[int] = mapped_column(ForeignKey("files.id"), nullable=False, index=True)
    model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id"), nullable=True)
    predicted_class: Mapped[DocumentClass] = mapped_column(
        str_enum(DocumentClass), nullable=False
    )
    sensitivity_label: Mapped[SensitivityLabel] = mapped_column(
        str_enum(SensitivityLabel), nullable=False
    )
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    class_probabilities: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    classified_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    file: Mapped["File"] = relationship(back_populates="classifications")
