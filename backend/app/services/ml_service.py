"""Thin service exposing ML inference to the API layer."""
from __future__ import annotations

from app.ml import loader


def classify_text(text: str) -> dict:
    """Classify document text. Raises FileNotFoundError if the model is untrained."""
    return loader.get_document_classifier().classify(text).to_dict()


def assess_behaviour(features: dict) -> dict:
    """Score a behaviour event. Raises FileNotFoundError if the model is untrained."""
    return loader.get_behaviour_analyzer().assess(features).to_dict()
