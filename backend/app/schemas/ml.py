"""Schemas for ML inference and the model registry."""
from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ActionType


class ClassifyRequest(BaseModel):
    text: str = Field(min_length=1)


class ClassifyResponse(BaseModel):
    predicted_class: str
    sensitivity_label: str
    confidence: float
    class_probabilities: dict[str, float]


class BehaviourRequest(BaseModel):
    role: str = "staff"
    action: ActionType = ActionType.FILE_ACCESS
    channel: str = "local"
    file_count: int = Field(default=1, ge=0)
    total_size_bytes: int = Field(default=0, ge=0)
    hour: int = Field(default=12, ge=0, le=23)
    day_of_week: int = Field(default=2, ge=0, le=6)
    sensitivity_score: float = Field(default=0.0, ge=0.0, le=1.0)
    recent_sensitive_count: int = Field(default=0, ge=0)


class BehaviourResponse(BaseModel):
    risk_level: str
    anomaly_score: float
    is_anomaly: bool


class ScanRequest(BaseModel):
    text: str = Field(min_length=1)
    file_name: str = "document.txt"
    source_path: str | None = None
    size_bytes: int | None = None


class ScanResponse(BaseModel):
    file_id: int
    classification_id: int
    predicted_class: str
    sensitivity_label: str
    confidence: float


class ModelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    id: int
    name: str
    model_type: str
    algorithm: str
    version: str
    is_active: bool
    metrics: dict | None = None
    trained_at: dt.datetime | None = None
    created_at: dt.datetime
