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

    # Resolved names, so no screen has to render a bare foreign key.
    incident_title: str | None = None
    user_id: int | None = None
    user_name: str | None = None
    device_id: int | None = None
    device_hostname: str | None = None
    assigned_to_name: str | None = None
    # The activity that triggered the alert, for context in the list view.
    action: str | None = None
    channel: str | None = None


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
    subject_user_id: int | None = None
    created_at: dt.datetime
    closed_at: dt.datetime | None

    # Resolved names + rollup, so the list is readable without drilling in.
    subject_user_name: str | None = None
    opened_by_name: str | None = None
    assigned_to_name: str | None = None
    alert_count: int = 0


class IncidentWithAlerts(IncidentRead):
    alerts: list[AlertRead] = []


class IncidentCreate(BaseModel):
    title: str
    description: str | None = None


class IncidentUpdate(BaseModel):
    status: IncidentStatus | None = None
    assigned_to: int | None = None
    description: str | None = None
