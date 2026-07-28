"""Schemas for administrator-defined access windows."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ResponseAction


class AccessWindowCreate(BaseModel):
    user_id: int
    label: str = Field(min_length=1, max_length=255)
    days: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    start_minute: int = Field(ge=0, le=1440)
    end_minute: int = Field(ge=0, le=1440)
    outside_response: ResponseAction = ResponseAction.BLOCK
    sensitive_only: bool = True
    note: str | None = None


class AccessWindowRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    user_email: str | None = None
    label: str
    days: list[int] = []
    start_minute: int
    end_minute: int
    outside_response: ResponseAction
    sensitive_only: bool
    is_active: bool
    note: str | None
    summary: str = ""              # e.g. "Mon-Fri 08:00-17:00"
    currently_inside: bool = False  # is right now within this window?
    created_at: dt.datetime


class AccessWindowUpdate(BaseModel):
    is_active: bool | None = None


class AccessCheckResult(BaseModel):
    """Answer to 'is this person allowed to handle sensitive data right now?'"""

    user_id: int
    allowed_now: bool
    local_time: str
    timezone: str
    outside_response: ResponseAction | None = None
    reason: str | None = None
    windows: list[AccessWindowRead] = []
