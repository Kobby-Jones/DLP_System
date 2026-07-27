"""Factory functions for the document-classification pipelines.

Two models are compared, both over the same TF-IDF representation:
  * SVM   — LinearSVC wrapped in CalibratedClassifierCV so it exposes predict_proba
  * Random Forest — native predict_proba

Both are wrapped in a scikit-learn Pipeline with a shared preprocessing step, so a
single fitted object handles raw text -> prediction (important for reuse by the API).
"""
from __future__ import annotations

from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer
from sklearn.svm import LinearSVC

from classification.preprocess import clean_text


def _clean_series(texts):
    return [clean_text(t) for t in texts]


def _tfidf() -> TfidfVectorizer:
    return TfidfVectorizer(
        ngram_range=(1, 2),
        min_df=2,
        max_df=0.9,
        sublinear_tf=True,
        stop_words="english",
        max_features=20000,
    )


def _base_steps():
    return [
        ("clean", FunctionTransformer(_clean_series)),
        ("tfidf", _tfidf()),
    ]


def build_svm_pipeline(random_state: int = 42) -> Pipeline:
    svm = CalibratedClassifierCV(
        LinearSVC(C=1.0, class_weight="balanced", random_state=random_state),
        method="sigmoid",
        cv=3,
    )
    return Pipeline(_base_steps() + [("clf", svm)])


def build_rf_pipeline(random_state: int = 42) -> Pipeline:
    rf = RandomForestClassifier(
        n_estimators=300,
        max_depth=None,
        class_weight="balanced",
        n_jobs=-1,
        random_state=random_state,
    )
    return Pipeline(_base_steps() + [("clf", rf)])


PIPELINES = {"tfidf_svm": build_svm_pipeline, "tfidf_rf": build_rf_pipeline}
