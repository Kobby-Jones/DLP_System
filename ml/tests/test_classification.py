"""Tests for the document classifier: training quality, persistence, inference."""
from pathlib import Path

import joblib
from sklearn.metrics import accuracy_score
from sklearn.model_selection import train_test_split

from classification.pipeline_factory import build_svm_pipeline, build_rf_pipeline
from classification.predict import DocumentClassifier
from classification.preprocess import clean_text
from data_generation.documents import SENSITIVE_CLASSES, generate_documents
from data_generation.generate import seed_everything


def _dataset(n=480, seed=42):
    seed_everything(seed)
    docs = generate_documents(n)
    X = [d.text for d in docs]
    y = [d.doc_class for d in docs]
    return train_test_split(X, y, test_size=0.25, random_state=seed, stratify=y)


def test_clean_text_normalises():
    out = clean_text("PAYROLL Register account 4119978181143 balance")
    assert out == out.lower()
    assert "num" in out  # standalone long numbers collapse to a token
    assert "payroll" in out


def test_svm_pipeline_trains_and_scores_well():
    X_train, X_test, y_train, y_test = _dataset()
    model = build_svm_pipeline()
    model.fit(X_train, y_train)
    acc = accuracy_score(y_test, model.predict(X_test))
    assert acc > 0.85, f"accuracy too low: {acc}"


def test_rf_pipeline_trains_and_scores_well():
    X_train, X_test, y_train, y_test = _dataset()
    model = build_rf_pipeline()
    model.fit(X_train, y_train)
    acc = accuracy_score(y_test, model.predict(X_test))
    assert acc > 0.85, f"accuracy too low: {acc}"


def test_persistence_and_inference_roundtrip(tmp_path: Path):
    X_train, X_test, y_train, y_test = _dataset()
    model = build_svm_pipeline()
    model.fit(X_train, y_train)
    path = tmp_path / "document_classifier.joblib"
    joblib.dump(model, path)

    clf = DocumentClassifier(model_path=path)
    # Classify a known payroll example and check the derived sensitivity.
    payroll_text = next(x for x, y in zip(X_test, y_test) if y == "payroll")
    result = clf.classify(payroll_text)
    assert result.predicted_class in clf.classes_
    expected = "sensitive" if result.predicted_class in SENSITIVE_CLASSES else "non_sensitive"
    assert result.sensitivity_label == expected
    # Probabilities form a valid distribution and confidence is the max.
    assert abs(sum(result.class_probabilities.values()) - 1.0) < 1e-2  # rounded to 4dp
    assert result.confidence == max(result.class_probabilities.values())


def test_missing_model_raises(tmp_path: Path):
    import pytest

    with pytest.raises(FileNotFoundError):
        DocumentClassifier(model_path=tmp_path / "nope.joblib")
