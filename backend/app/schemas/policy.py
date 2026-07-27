"""Schemas for policies, policy evaluation, and decisions."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ResponseAction


class PolicyConditions(BaseModel):
    sensitivity: list[str] | None = None
    risk_level: list[str] | None = None
    role: list[str] | None = None
    action: list[str] | None = None
    destination: list[str] | None = None


class PolicyBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    priority: int = 100
    is_active: bool = True
    conditions: dict = Field(default_factory=dict)
    response: ResponseAction


class PolicyCreate(PolicyBase):
    pass


class PolicyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    priority: int | None = None
    is_active: bool | None = None
    conditions: dict | None = None
    response: ResponseAction | None = None


class PolicyRead(PolicyBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: dt.datetime


class EvaluateRequest(BaseModel):
    sensitivity: str = "sensitive"
    risk_level: str = "normal"
    role: str = "staff"
    action: str = "file_access"
    destination: str = "local"


class EvaluateResponse(BaseModel):
    response: str
    matched_policy_id: int | None
    matched_policy_name: str | None
    reason: str


class DecisionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    behaviour_event_id: int
    matched_policy_id: int | None
    risk_level: str
    final_response: str
    reason: str | None
    decided_at: dt.datetime | None
