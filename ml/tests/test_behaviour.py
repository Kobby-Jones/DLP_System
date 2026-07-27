"""Tests for the behavioural anomaly detector: features, banding, detection, IO."""
from pathlib import Path

import joblib
import pytest

from behaviour.features import FEATURE_COLUMNS, to_frame
from behaviour.model import (
    RISK_LEVELS,
    RiskThresholds,
    build_pipeline,
    thresholds_from_scores,
)
from behaviour.predict import BehaviourAnalyzer
from data_generation.behaviour import generate_events
from data_generation.generate import seed_everything

CLEAR_ANOMALY = {
    "role": "staff", "action": "usb_insert", "channel": "usb",
    "file_count": 180, "total_size_bytes": 900_000_000, "hour": 3,
    "day_of_week": 6, "sensitivity_score": 0.98, "recent_sensitive_count": 35,
}
CLEAR_NORMAL = {
    "role": "accountant", "action": "file_access", "channel": "local",
    "file_count": 1, "total_size_bytes": 120_000, "hour": 10,
    "day_of_week": 2, "sensitivity_score": 0.1, "recent_sensitive_count": 1,
}


def _fit(seed=42, n=2000):
    seed_everything(seed)
    events = generate_events(n, n_users=25, anomaly_rate=0.05)
    y = [e["is_anomaly"] for e in events]
    X = to_frame(events)
    pipe = build_pipeline(random_state=seed)
    pipe.fit(X)
    thr = thresholds_from_scores(pipe.decision_function(X))
    return pipe, thr, X, y


def test_to_frame_fills_defaults():
    df = to_frame({"role": "auditor", "action": "print"})
    assert list(df.columns) == FEATURE_COLUMNS
    assert df.iloc[0]["file_count"] == 1  # default applied
    assert df.iloc[0]["channel"] == "local"


def test_thresholds_classify_bands():
    thr = RiskThresholds(high=-0.1, suspicious=0.0)
    assert thr.classify(-0.5) == "high_risk"
    assert thr.classify(-0.05) == "suspicious"
    assert thr.classify(0.2) == "normal"


def test_detection_quality():
    pipe, thr, X, y = _fit()
    scores = pipe.decision_function(X)
    pred = [thr.classify(s) != "normal" for s in scores]
    tp = sum(1 for p, t in zip(pred, y) if p and t)
    fn = sum(1 for p, t in zip(pred, y) if not p and t)
    fp = sum(1 for p, t in zip(pred, y) if p and not t)
    tn = sum(1 for p, t in zip(pred, y) if not p and not t)
    recall = tp / (tp + fn)
    fpr = fp / (fp + tn)
    assert recall > 0.85, f"detection rate too low: {recall}"
    assert fpr < 0.15, f"false positive rate too high: {fpr}"


def test_persistence_and_extreme_events(tmp_path: Path):
    pipe, thr, _, _ = _fit()
    bundle = {
        "pipeline": pipe,
        "thresholds": {"high": thr.high, "suspicious": thr.suspicious},
        "risk_levels": RISK_LEVELS,
    }
    path = tmp_path / "behaviour_detector.joblib"
    joblib.dump(bundle, path)

    analyzer = BehaviourAnalyzer(model_path=path)
    anom = analyzer.assess(CLEAR_ANOMALY)
    norm = analyzer.assess(CLEAR_NORMAL)

    assert anom.risk_level in RISK_LEVELS and norm.risk_level in RISK_LEVELS
    assert anom.is_anomaly is True
    assert norm.risk_level == "normal"
    # A clear anomaly must score lower (more anomalous) than a clear normal event.
    assert anom.anomaly_score < norm.anomaly_score


def test_missing_model_raises(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        BehaviourAnalyzer(model_path=tmp_path / "nope.joblib")
