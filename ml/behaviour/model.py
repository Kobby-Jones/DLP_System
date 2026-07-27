"""Isolation Forest model + three-band risk mapping.

The Isolation Forest produces a continuous anomaly score (higher = more normal).
We map that score onto the three risk levels the proposal requires — normal,
suspicious, high_risk — using thresholds derived unsupervised from the training
score distribution (low percentiles), so the labels are never used to fit or band.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline

from behaviour.features import build_preprocessor

RISK_NORMAL = "normal"
RISK_SUSPICIOUS = "suspicious"
RISK_HIGH = "high_risk"
RISK_LEVELS = [RISK_NORMAL, RISK_SUSPICIOUS, RISK_HIGH]


@dataclass
class RiskThresholds:
    high: float   # score below this -> high_risk
    suspicious: float  # score below this (but >= high) -> suspicious

    def classify(self, score: float) -> str:
        if score < self.high:
            return RISK_HIGH
        if score < self.suspicious:
            return RISK_SUSPICIOUS
        return RISK_NORMAL


def build_pipeline(random_state: int = 42, contamination: float = 0.05) -> Pipeline:
    iso = IsolationForest(
        n_estimators=200,
        contamination=contamination,
        max_samples="auto",
        random_state=random_state,
        n_jobs=-1,
    )
    return Pipeline([("prep", build_preprocessor()), ("iso", iso)])


def thresholds_from_scores(
    scores: np.ndarray, boundary: float = 0.0, high_pct: float = 2.0
) -> RiskThresholds:
    """Derive risk-band cut-offs unsupervised.

    The Isolation Forest's own decision boundary (score < 0, set by the
    contamination parameter) separates flagged outliers from normal activity, so
    it is the natural "at least suspicious" cut-off — this ties the flag rate to
    the model's contamination estimate rather than an arbitrary percentile. The
    deepest outliers (bottom `high_pct`% of the score distribution) escalate to
    high_risk.
    """
    return RiskThresholds(
        high=float(np.percentile(scores, high_pct)),
        suspicious=float(boundary),
    )
