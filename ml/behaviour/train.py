"""Train and evaluate the behavioural anomaly detector.

Fits an Isolation Forest (unsupervised) on behaviour-event features, derives the
normal/suspicious/high_risk thresholds from the training score distribution, and
evaluates detection on a held-out split using the ground-truth `is_anomaly` label
(detection rate, false-positive rate, precision/recall/F1, confusion matrix, and
the distribution of assigned risk levels). Persists the model bundle with joblib.

Usage:
    python -m behaviour.train --seed 42
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import (  # noqa: E402
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split  # noqa: E402

from behaviour.features import to_frame  # noqa: E402
from behaviour.model import RISK_LEVELS, build_pipeline, thresholds_from_scores  # noqa: E402

ML_DIR = Path(__file__).resolve().parent.parent
DATASETS = ML_DIR / "datasets"
ARTIFACTS = ML_DIR / "artifacts"


def ensure_dataset(seed: int) -> Path:
    path = DATASETS / "behaviour_events.csv"
    if not path.exists():
        print("[train] behaviour_events.csv not found - generating a default dataset...")
        from data_generation.generate import main as gen_main

        gen_main(["--docs", "1600", "--events", "6000", "--seed", str(seed)])
    return path


def save_score_plot(scores, labels, thresholds, path: Path) -> None:
    scores = np.asarray(scores)
    labels = np.asarray(labels)
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.hist(scores[labels == 0], bins=40, alpha=0.6, label="normal (true)", color="#2563eb")
    ax.hist(scores[labels == 1], bins=40, alpha=0.6, label="anomaly (true)", color="#dc2626")
    ax.axvline(thresholds.suspicious, color="#f59e0b", linestyle="--", label="suspicious cut-off")
    ax.axvline(thresholds.high, color="#7f1d1d", linestyle="--", label="high-risk cut-off")
    ax.set_xlabel("Isolation Forest decision score (higher = more normal)")
    ax.set_ylabel("Event count")
    ax.set_title("Behaviour anomaly score distribution")
    ax.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description="Train the behaviour anomaly detector.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--test-size", type=float, default=0.25)
    parser.add_argument("--contamination", type=float, default=0.05)
    parser.add_argument("--dataset", type=str, default=None)
    args = parser.parse_args(argv)

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    dataset_path = Path(args.dataset) if args.dataset else ensure_dataset(args.seed)
    df = pd.read_csv(dataset_path)
    y = df["is_anomaly"].to_numpy()
    X = to_frame(df)

    # Stratify so both classes appear in the test split (labels are for evaluation only).
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=args.test_size, random_state=args.seed, stratify=y
    )

    pipeline = build_pipeline(random_state=args.seed, contamination=args.contamination)
    pipeline.fit(X_train)  # unsupervised: labels are NOT used to fit

    train_scores = pipeline.decision_function(X_train)
    thresholds = thresholds_from_scores(train_scores)

    test_scores = pipeline.decision_function(X_test)
    risk = np.array([thresholds.classify(s) for s in test_scores])
    y_pred = (risk != "normal").astype(int)  # suspicious or high_risk => predicted anomaly

    tn, fp, fn, tp = confusion_matrix(y_test, y_pred, labels=[0, 1]).ravel()
    detection_rate = float(recall_score(y_test, y_pred, zero_division=0))
    fpr = float(fp / (fp + tn)) if (fp + tn) else 0.0
    metrics = {
        "detection_rate_recall": round(detection_rate, 4),
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "false_positive_rate": round(fpr, 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "risk_distribution": {lvl: int((risk == lvl).sum()) for lvl in RISK_LEVELS},
        "thresholds": {"high": round(thresholds.high, 5), "suspicious": round(thresholds.suspicious, 5)},
    }

    bundle = {
        "pipeline": pipeline,
        "thresholds": {"high": thresholds.high, "suspicious": thresholds.suspicious},
        "risk_levels": RISK_LEVELS,
    }
    joblib.dump(bundle, ARTIFACTS / "behaviour_detector.joblib")
    save_score_plot(test_scores, y_test, thresholds, ARTIFACTS / "behaviour_score_distribution.png")

    metadata = {
        "task": "behaviour_anomaly_detection",
        "algorithm": "isolation_forest",
        "seed": args.seed,
        "contamination": args.contamination,
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "metrics": metrics,
    }
    (ARTIFACTS / "behaviour_metrics.json").write_text(json.dumps(metadata, indent=2))

    print("=== Behaviour anomaly detection (test set) ===")
    print(f"detection rate (recall): {metrics['detection_rate_recall']}")
    print(f"precision:               {metrics['precision']}")
    print(f"F1:                      {metrics['f1']}")
    print(f"false positive rate:     {metrics['false_positive_rate']}")
    print(f"risk distribution:       {metrics['risk_distribution']}")
    return metadata


if __name__ == "__main__":
    main()
