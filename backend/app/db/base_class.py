"""Declarative base and shared mixins for ORM models."""
from __future__ import annotations

import datetime as dt
import enum
from typing import Type

from sqlalchemy import DateTime, Enum as SAEnum, Integer, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def str_enum(enum_cls: Type[enum.Enum]) -> SAEnum:
    """Build a portable, non-native Enum column that stores the enum *values*
    (lowercase strings). Non-native means it renders as VARCHAR + CHECK, which
    works identically on PostgreSQL and SQLite."""
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=40,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


class Base(DeclarativeBase):
    """Base class for all ORM models."""


class IntPKMixin:
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)


class TimestampMixin:
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
