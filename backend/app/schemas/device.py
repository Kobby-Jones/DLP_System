"""Schemas for the enrolled-device inventory."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict


class DeviceRead(BaseModel):
    """One workstation running the agent, as the Devices page shows it."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    hostname: str
    os: str | None
    os_version: str | None
    agent_version: str | None
    mac_address: str | None
    status: str

    assigned_user_id: int | None
    # Resolved so the UI never has to render "user #2".
    assigned_user_name: str | None = None
    assigned_user_email: str | None = None

    # When the agent enrolled — the "joining time" for this device.
    enrolled_at: dt.datetime
    last_seen_at: dt.datetime | None = None
    # Derived: the agent has checked in recently enough to be considered live.
    is_online: bool = False
    # Human phrasing for the last check-in ("4 minutes ago"), so every client
    # renders it identically.
    last_seen_label: str = "never"
    events_reported: int = 0


class DeviceUpdate(BaseModel):
    """Administrative changes to a device."""

    status: str | None = None
    assigned_user_id: int | None = None
