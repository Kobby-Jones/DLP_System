"""Inference wrapper for the behavioural anomaly detector.

Loads the trained Isolation Forest bundle and assesses a single behaviour event,
returning the risk level (normal / suspicious / high_risk) and anomaly score.
Reused by the backend ML service (Phase 7) and the policy engine (Phase 9).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from functools import lru_cache
from pathlib import Path

import joblib

from behaviour.features import to_frame
from behaviour.model import RiskThresholds

ML_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = ML_DIR / "artifacts" / "behaviour_detector.joblib"


@dataclass
class BehaviourResult:
    risk_level: str
    anomaly_score: float
    is_anomaly: bool

    def to_dict(self) -> dict:
        return asdict(self)


class BehaviourAnalyzer:
    def __init__(self, model_path: str | Path = DEFAULT_MODEL):
        self.model_path = Path(model_path)
        if not self.model_path.exists():
            raise FileNotFoundError(
                f"No trained model at {self.model_path}. Run: python -m behaviour.train"
            )
        bundle = joblib.load(self.model_path)
        self.pipeline = bundle["pipeline"]
        self.thresholds = RiskThresholds(
            high=bundle["thresholds"]["high"], suspicious=bundle["thresholds"]["suspicious"]
        )

    def assess(self, event: dict) -> BehaviourResult:
        X = to_frame(event)
        score = float(self.pipeline.decision_function(X)[0])
        risk = self.thresholds.classify(score)
        return BehaviourResult(
            risk_level=risk,
            anomaly_score=round(score, 5),
            is_anomaly=risk != "normal",
        )


@lru_cache(maxsize=1)
def get_analyzer() -> BehaviourAnalyzer:
    return BehaviourAnalyzer()
