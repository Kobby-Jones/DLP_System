"""Schemas for time-boxed activity authorizations."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class AuthorizationCreate(BaseModel):
    # Email rather than id, so a supervisor can grant without needing the
    # admin-only users listing.
    user_email: EmailStr
    reason: str = Field(min_length=5, max_length=2000)
    expires_at: dt.datetime
    starts_at: dt.datetime | None = None
    action: str | None = None    # null = any action
    channel: str | None = None   # null = any channel
    device_id: int | None = None


class AuthorizationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    user_email: str | None = None
    device_id: int | None
    action: str | None
    channel: str | None
    granted_by: int
    granted_by_email: str | None = None
    reason: str
    starts_at: dt.datetime
    expires_at: dt.datetime
    revoked_at: dt.datetime | None
    revoked_by: int | None
    status: str = "active"  # active | scheduled | expired | revoked
    created_at: dt.datetime
