"""Schemas for endpoint-agent enrollment, heartbeat and event ingestion."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import ActionType


class EnrollRequest(BaseModel):
    enrollment_secret: str
    hostname: str
    user_email: EmailStr
    os: str | None = None
    os_version: str | None = None
    agent_version: str | None = None
    mac_address: str | None = None


class EnrollResponse(BaseModel):
    device_id: int
    agent_token: str
    assigned_user_id: int


class HeartbeatRequest(BaseModel):
    agent_version: str | None = None


class AgentFileIn(BaseModel):
    """Metadata for one file behind an event. Never contents, never a path."""

    name: str = Field(max_length=512)
    hash: str | None = Field(default=None, max_length=64)
    size: int | None = Field(default=None, ge=0)


class AgentEventIn(BaseModel):
    action: ActionType
    channel: str = "local"
    occurred_at: dt.datetime | None = None
    file_count: int = Field(default=1, ge=0)
    total_size_bytes: int = Field(default=0, ge=0)
    sensitivity_score: float = Field(default=0.0, ge=0.0, le=1.0)
    recent_sensitive_count: int = Field(default=0, ge=0)
    file_name: str | None = None
    file_hash: str | None = None
    # Additive: agents older than 0.9.0 omit this and simply contribute no file
    # inventory. Capped so a malformed or hostile agent cannot flood ingestion.
    files: list[AgentFileIn] = Field(default_factory=list, max_length=500)


class EventsBatch(BaseModel):
    events: list[AgentEventIn] = Field(default_factory=list)


class EventDecisionOut(BaseModel):
    """Outcome of one ingested event, echoed to the agent for local enforcement.

    ``index`` is the event's position in the submitted batch, so the agent can
    pair each decision with the exact event (and file paths) it collected.
    ``action`` and ``file_name`` are echoed as a defensive cross-check.
    """

    index: int
    action: str
    file_name: str | None = None
    response: str          # allow | log | warn | alert | block
    risk_level: str        # normal | suspicious | high_risk
    sensitivity: str       # sensitive | non_sensitive
    reason: str | None = None


class EventsAccepted(BaseModel):
    accepted: int
    # Additive: older agents ignore this field; newer agents use it to block
    # and notify on the workstation.
    decisions: list[EventDecisionOut] = Field(default_factory=list)
