"""Feature engineering for behavioural anomaly detection.

Turns raw behaviour events into the numeric/categorical feature matrix the
Isolation Forest consumes. Features mirror the proposal's behavioural-analytics
inputs: role, action, channel, time-of-day, day-of-week, file count, transfer
size, sensitivity score and recent sensitive-file activity.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

CATEGORICAL = ["role", "action", "channel"]
# File count and transfer size are heavily right-skewed, so log-scale them.
NUMERIC_SKEWED = ["file_count", "total_size_bytes"]
NUMERIC_PLAIN = ["hour", "day_of_week", "sensitivity_score", "recent_sensitive_count"]
FEATURE_COLUMNS = CATEGORICAL + NUMERIC_SKEWED + NUMERIC_PLAIN

# Defaults used when an incoming event omits a field (robust inference).
_DEFAULTS = {
    "role": "staff",
    "action": "file_access",
    "channel": "local",
    "file_count": 1,
    "total_size_bytes": 0,
    "hour": 12,
    "day_of_week": 2,
    "sensitivity_score": 0.0,
    "recent_sensitive_count": 0,
}


def to_frame(events) -> pd.DataFrame:
    """Coerce a dict, list of dicts, or DataFrame into a feature DataFrame with
    exactly FEATURE_COLUMNS, filling any missing fields with sensible defaults."""
    if isinstance(events, dict):
        events = [events]
    df = pd.DataFrame(list(events)) if not isinstance(events, pd.DataFrame) else events.copy()
    for col, default in _DEFAULTS.items():
        if col not in df.columns:
            df[col] = default
        else:
            df[col] = df[col].fillna(default)
    return df[FEATURE_COLUMNS]


def build_preprocessor() -> ColumnTransformer:
    """One-hot encode categoricals; log+scale skewed numerics; scale the rest.
    Dense output so Isolation Forest is happy."""
    log_scale = Pipeline(
        [
            ("log", FunctionTransformer(np.log1p, feature_names_out="one-to-one")),
            ("scale", StandardScaler()),
        ]
    )
    return ColumnTransformer(
        [
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL),
            ("skewed", log_scale, NUMERIC_SKEWED),
            ("plain", StandardScaler(), NUMERIC_PLAIN),
        ]
    )
