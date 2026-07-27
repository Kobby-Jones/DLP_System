"""Inference wrapper for the trained document classifier.

Loads the active joblib pipeline and classifies raw document text into a document
class, deriving the sensitivity label from that class. Reused by the backend ML
service in Phase 7.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from functools import lru_cache
from pathlib import Path

import joblib

from data_generation.labels import SENSITIVE_CLASSES

ML_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = ML_DIR / "artifacts" / "document_classifier.joblib"


@dataclass
class ClassificationResult:
    predicted_class: str
    sensitivity_label: str
    confidence: float
    class_probabilities: dict[str, float]

    def to_dict(self) -> dict:
        return asdict(self)


class DocumentClassifier:
    def __init__(self, model_path: str | Path = DEFAULT_MODEL):
        self.model_path = Path(model_path)
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"No trained model at {self.model_path}. Run: python -m classification.train"
            )
        self.model = joblib.load(self.model_path)
        self.classes_ = list(self.model.classes_)

    def classify(self, text: str) -> ClassificationResult:
        proba = self.model.predict_proba([text])[0]
        probabilities = {cls: round(float(p), 4) for cls, p in zip(self.classes_, proba)}
        top_idx = int(proba.argmax())
        predicted = self.classes_[top_idx]
        sensitivity = "sensitive" if predicted in SENSITIVE_CLASSES else "non_sensitive"
        return ClassificationResult(
            predicted_class=predicted,
            sensitivity_label=sensitivity,
            confidence=round(float(proba[top_idx]), 4),
            class_probabilities=probabilities,
        )


@lru_cache(maxsize=1)
def get_classifier() -> DocumentClassifier:
    """Cached singleton so the model loads once per process."""
    return DocumentClassifier()
