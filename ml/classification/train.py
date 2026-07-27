"""Train and compare document-classification models.

Trains a TF-IDF + SVM and a TF-IDF + Random Forest classifier over the eight
accounting document classes, evaluates both on a held-out test set (accuracy,
precision, recall, F1, per-class report, confusion matrix), persists both models
with joblib, marks the better one (by macro-F1) as active, and writes a metrics
JSON plus confusion-matrix images.

Sensitivity (sensitive / non_sensitive) is derived deterministically from the
predicted class, matching how the dataset is labelled and the backend schema.

Usage:
    python -m classification.train --seed 42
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
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split  # noqa: E402

from classification.pipeline_factory import PIPELINES  # noqa: E402
from data_generation.documents import DOC_CLASSES, SENSITIVE_CLASSES  # noqa: E402

ML_DIR = Path(__file__).resolve().parent.parent
DATASETS = ML_DIR / "datasets"
ARTIFACTS = ML_DIR / "artifacts"


def ensure_dataset(seed: int) -> Path:
    """Return the documents.csv path, generating the dataset if it is missing."""
    path = DATASETS / "documents.csv"
    if not path.exists():
        print("[train] documents.csv not found - generating a default dataset...")
        from data_generation.generate import main as gen_main

        gen_main(["--docs", "1600", "--events", "6000", "--seed", str(seed)])
    return path


def evaluate(model, X_test, y_test) -> dict:
    y_pred = model.predict(X_test)
    labels = DOC_CLASSES
    cm = confusion_matrix(y_test, y_pred, labels=labels)
    return {
        "accuracy": round(float(accuracy_score(y_test, y_pred)), 4),
        "precision_macro": round(float(precision_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "recall_macro": round(float(recall_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "f1_macro": round(float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4),
        "f1_weighted": round(float(f1_score(y_test, y_pred, average="weighted", zero_division=0)), 4),
        "confusion_matrix": {"labels": labels, "matrix": cm.tolist()},
        "per_class": classification_report(
            y_test, y_pred, labels=labels, output_dict=True, zero_division=0
        ),
    }


def save_confusion_png(cm: np.ndarray, labels: list[str], title: str, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(cm, cmap="Blues")
    ax.set_xticks(range(len(labels)))
    ax.set_yticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=8)
    ax.set_yticklabels(labels, fontsize=8)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title(title)
    thresh = cm.max() / 2 if cm.max() else 0
    for i in range(cm.shape[0]):
        for j in range(cm.shape[1]):
            ax.text(
                j, i, int(cm[i, j]), ha="center", va="center", fontsize=7,
                color="white" if cm[i, j] > thresh else "black",
            )
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description="Train document classifiers.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--dataset", type=str, default=None)
    args = parser.parse_args(argv)

    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    dataset_path = Path(args.dataset) if args.dataset else ensure_dataset(args.seed)
    df = pd.read_csv(dataset_path).dropna(subset=["text"])
    X = df["text"].tolist()
    y = df["doc_class"].tolist()

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=args.test_size, random_state=args.seed, stratify=y
    )

    results: dict[str, dict] = {}
    for name, factory in PIPELINES.items():
        print(f"[train] fitting {name} ...")
        model = factory(random_state=args.seed)
        model.fit(X_train, y_train)
        metrics = evaluate(model, X_test, y_test)
        results[name] = metrics
        joblib.dump(model, ARTIFACTS / f"document_classifier_{name}.joblib")
        cm = np.array(metrics["confusion_matrix"]["matrix"])
        save_confusion_png(cm, DOC_CLASSES, f"Confusion Matrix - {name}", ARTIFACTS / f"confusion_{name}.png")
        print(f"       accuracy={metrics['accuracy']}  f1_macro={metrics['f1_macro']}")

    # Choose the better model by macro-F1 and mark it active.
    best_name = max(results, key=lambda n: results[n]["f1_macro"])
    active_src = ARTIFACTS / f"document_classifier_{best_name}.joblib"
    joblib.dump(joblib.load(active_src), ARTIFACTS / "document_classifier.joblib")

    metadata = {
        "task": "document_classification",
        "classes": DOC_CLASSES,
        "sensitive_classes": sorted(SENSITIVE_CLASSES),
        "seed": args.seed,
        "test_size": args.test_size,
        "n_train": len(X_train),
        "n_test": len(X_test),
        "active_model": best_name,
        "models": results,
    }
    (ARTIFACTS / "classification_metrics.json").write_text(json.dumps(metadata, indent=2))

    print("\n=== Model comparison (test set) ===")
    print(f"{'model':<12}{'accuracy':>10}{'precision':>11}{'recall':>9}{'f1_macro':>10}")
    for name, m in results.items():
        marker = "  <- active" if name == best_name else ""
        print(f"{name:<12}{m['accuracy']:>10}{m['precision_macro']:>11}{m['recall_macro']:>9}{m['f1_macro']:>10}{marker}")
    return metadata


if __name__ == "__main__":
    main()
