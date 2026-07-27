"""Schemas for application settings."""
from __future__ import annotations

import datetime as dt
from typing import Any

from pydantic import BaseModel


class SettingRead(BaseModel):
    key: str
    value: Any
    default: Any
    is_default: bool
    category: str
    description: str
    value_type: str
    updated_at: dt.datetime | None = None


class SettingUpdate(BaseModel):
    value: Any
