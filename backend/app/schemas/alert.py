"""Schemas for alerts and incidents."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict

from app.models.enums import AlertStatus, IncidentStatus


class AlertRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    decision_id: int | None
    incident_id: int | None
    severity: str
    title: str
    message: str | None
    status: str
    assigned_to: int | None
    created_at: dt.datetime
    updated_at: dt.datetime


class AlertUpdate(BaseModel):
    status: AlertStatus | None = None
    assigned_to: int | None = None


class IncidentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    severity: str
    status: str
    opened_by: int | None
    assigned_to: int | None
    created_at: dt.datetime
    closed_at: dt.datetime | None


class IncidentWithAlerts(IncidentRead):
    alerts: list[AlertRead] = []


class IncidentCreate(BaseModel):
    title: str
    description: str | None = None


class IncidentUpdate(BaseModel):
    status: IncidentStatus | None = None
    assigned_to: int | None = None
    description: str | None = None
