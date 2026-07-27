"""Tests for the synthetic dataset generator."""
from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

from data_generation.config import HISTORY_DAYS  # noqa: F401 (import sanity)
from data_generation.documents import DOC_CLASSES, SENSITIVE_CLASSES
from data_generation.generate import main


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _run(out: Path, seed: int, docs: int = 200, events: int = 500) -> None:
    main(
        [
            "--docs", str(docs),
            "--events", str(events),
            "--seed", str(seed),
            "--out-dir", str(out),
        ]
    )


def test_same_seed_is_byte_identical(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    _run(a, seed=123)
    _run(b, seed=123)
    assert _md5(a / "documents.csv") == _md5(b / "documents.csv")
    assert _md5(a / "behaviour_events.csv") == _md5(b / "behaviour_events.csv")


def test_different_seed_differs(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    _run(a, seed=1)
    _run(b, seed=2)
    assert _md5(a / "documents.csv") != _md5(b / "documents.csv")


def test_document_schema_and_class_coverage(tmp_path):
    _run(tmp_path, seed=42, docs=len(DOC_CLASSES) * 20)
    df = pd.read_csv(tmp_path / "documents.csv")
    assert set(df.columns) == {
        "id", "doc_class", "sensitivity", "file_name", "extension", "size_bytes", "text"
    }
    # Every class is represented.
    assert set(df["doc_class"]) == set(DOC_CLASSES)
    # No empty text.
    assert df["text"].str.len().min() > 0


def test_sensitivity_mapping_is_correct(tmp_path):
    _run(tmp_path, seed=42, docs=len(DOC_CLASSES) * 20)
    df = pd.read_csv(tmp_path / "documents.csv")
    for _, row in df.iterrows():
        expected = "sensitive" if row["doc_class"] in SENSITIVE_CLASSES else "non_sensitive"
        assert row["sensitivity"] == expected


def test_behaviour_schema_and_labels(tmp_path):
    _run(tmp_path, seed=42, events=1000)
    df = pd.read_csv(tmp_path / "behaviour_events.csv")
    expected_cols = {
        "event_id", "user_id", "role", "device_id", "timestamp", "hour",
        "day_of_week", "action", "channel", "file_count", "total_size_bytes",
        "sensitivity_score", "recent_sensitive_count", "is_anomaly",
    }
    assert set(df.columns) == expected_cols
    assert set(df["is_anomaly"].unique()).issubset({0, 1})
    assert df["hour"].between(0, 23).all()
    assert df["day_of_week"].between(0, 6).all()
    # Both classes present.
    assert df["is_anomaly"].sum() > 0
    assert (df["is_anomaly"] == 0).sum() > 0


def test_anomalies_are_more_extreme(tmp_path):
    _run(tmp_path, seed=42, events=2000)
    df = pd.read_csv(tmp_path / "behaviour_events.csv")
    anom = df[df["is_anomaly"] == 1]
    norm = df[df["is_anomaly"] == 0]
    # Anomalous events involve more files, larger transfers and higher sensitivity.
    assert anom["file_count"].mean() > norm["file_count"].mean()
    assert anom["sensitivity_score"].mean() > norm["sensitivity_score"].mean()
    assert anom["total_size_bytes"].mean() > norm["total_size_bytes"].mean()


def test_summary_written(tmp_path):
    import json
    _run(tmp_path, seed=42)
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["seed"] == 42
    assert summary["documents"]["total"] == 200
    assert summary["behaviour_events"]["total"] == 500
