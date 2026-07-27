"""Model registry: sync trained artifacts (metrics JSON) into the models table."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml import loader
from app.models.enums import Algorithm, ModelType
from app.models.model_registry import MLModel


def _upsert(
    db: Session,
    *,
    name: str,
    model_type: ModelType,
    algorithm: Algorithm,
    artifact_path: str,
    metrics: dict,
    is_active: bool,
) -> MLModel:
    existing = db.scalar(
        select(MLModel).where(
            MLModel.model_type == model_type, MLModel.algorithm == algorithm
        )
    )
    now = dt.datetime.now(dt.timezone.utc)
    if existing is None:
        existing = MLModel(name=name, model_type=model_type, algorithm=algorithm, version="1")
        db.add(existing)
    else:
        existing.version = str(int(existing.version) + 1) if existing.version.isdigit() else "1"
    existing.name = name
    existing.artifact_path = artifact_path
    existing.metrics = metrics
    existing.is_active = is_active
    existing.trained_at = now
    return existing


def sync_from_artifacts(db: Session) -> list[MLModel]:
    """Read metrics JSON files from the artifacts dir and register/update models."""
    art = loader.artifacts_dir()
    synced: list[MLModel] = []

    clf_metrics = art / "classification_metrics.json"
    if clf_metrics.exists():
        data = json.loads(clf_metrics.read_text())
        active = data.get("active_model")
        for algo_name, m in data.get("models", {}).items():
            algo = Algorithm(algo_name)
            synced.append(
                _upsert(
                    db,
                    name=f"Document Classifier ({algo_name})",
                    model_type=ModelType.DOCUMENT_CLASSIFIER,
                    algorithm=algo,
                    artifact_path=str(art / f"document_classifier_{algo_name}.joblib"),
                    metrics=m,
                    is_active=(algo_name == active),
                )
            )

    beh_metrics = art / "behaviour_metrics.json"
    if beh_metrics.exists():
        data = json.loads(beh_metrics.read_text())
        synced.append(
            _upsert(
                db,
                name="Behaviour Anomaly Detector (isolation_forest)",
                model_type=ModelType.BEHAVIOUR_DETECTOR,
                algorithm=Algorithm.ISOLATION_FOREST,
                artifact_path=str(art / "behaviour_detector.joblib"),
                metrics=data.get("metrics", {}),
                is_active=True,
            )
        )

    db.flush()
    return synced


def activate(db: Session, model: MLModel) -> None:
    """Mark a model active and deactivate other models of the same type."""
    others = db.scalars(
        select(MLModel).where(MLModel.model_type == model.model_type)
    ).all()
    for m in others:
        m.is_active = m.id == model.id
        db.add(m)
