"""Loads the trained ML models built by the `ml` package into the backend.

The joblib pipelines reference modules from the `ml` package (e.g. the
classification text-cleaning function), so that package must be importable in the
backend process. This module puts it on `sys.path` and exposes cached loaders for
the document classifier and behaviour analyzer. Missing artifacts raise
`FileNotFoundError`, which the API turns into a clear 503.
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

from app.core.config import settings


def ml_dir() -> Path:
    if settings.ML_PACKAGE_DIR:
        return Path(settings.ML_PACKAGE_DIR)
    # backend/app/ml/loader.py -> parents[3] == repo root
    return Path(__file__).resolve().parents[3] / "ml"


def artifacts_dir() -> Path:
    if settings.ML_ARTIFACTS_DIR and Path(settings.ML_ARTIFACTS_DIR).exists():
        return Path(settings.ML_ARTIFACTS_DIR)
    return ml_dir() / "artifacts"


def _ensure_importable() -> None:
    d = str(ml_dir())
    if d not in sys.path:
        sys.path.insert(0, d)


@lru_cache(maxsize=1)
def get_document_classifier():
    _ensure_importable()
    from classification.predict import DocumentClassifier

    return DocumentClassifier(model_path=artifacts_dir() / "document_classifier.joblib")


@lru_cache(maxsize=1)
def get_behaviour_analyzer():
    _ensure_importable()
    from behaviour.predict import BehaviourAnalyzer

    return BehaviourAnalyzer(model_path=artifacts_dir() / "behaviour_detector.joblib")


def reset_caches() -> None:
    """Clear cached models (e.g. after retraining/activation)."""
    get_document_classifier.cache_clear()
    get_behaviour_analyzer.cache_clear()
