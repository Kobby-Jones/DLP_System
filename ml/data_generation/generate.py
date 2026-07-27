"""CLI to generate reproducible synthetic datasets for the DLP models.

Usage:
    python -m data_generation.generate --docs 1600 --events 6000 --seed 42

Outputs (into --out-dir, default ../ml/datasets):
    documents.csv          document text + metadata + sensitivity label
    behaviour_events.csv   user activity events + ground-truth anomaly label
    summary.json           counts and class distribution for the run
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

from data_generation.behaviour import generate_events
from data_generation.documents import DOC_CLASSES, generate_documents

DOC_COLUMNS = ["id", "doc_class", "sensitivity", "file_name", "extension", "size_bytes", "text"]
EVENT_COLUMNS = [
    "event_id", "user_id", "role", "device_id", "timestamp", "hour", "day_of_week",
    "action", "channel", "file_count", "total_size_bytes", "sensitivity_score",
    "recent_sensitive_count", "is_anomaly",
]


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    Faker.seed(seed)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Generate synthetic DLP datasets.")
    p.add_argument("--docs", type=int, default=1600, help="number of documents")
    p.add_argument("--events", type=int, default=6000, help="number of behaviour events")
    p.add_argument("--users", type=int, default=25, help="size of the synthetic staff roster")
    p.add_argument("--anomaly-rate", type=float, default=0.05, help="fraction of anomalous events")
    p.add_argument("--seed", type=int, default=42, help="RNG seed for reproducibility")
    p.add_argument(
        "--out-dir",
        type=str,
        default=str(Path(__file__).resolve().parent.parent / "datasets"),
        help="output directory",
    )
    return p


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    seed_everything(args.seed)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Documents
    docs = [
        {k: v for k, v in doc.__dict__.items()} for doc in generate_documents(args.docs)
    ]
    docs_df = pd.DataFrame(docs)[DOC_COLUMNS]
    docs_df.to_csv(out_dir / "documents.csv", index=False)

    # Behaviour events
    events = generate_events(args.events, n_users=args.users, anomaly_rate=args.anomaly_rate)
    events_df = pd.DataFrame(events)[EVENT_COLUMNS]
    events_df.to_csv(out_dir / "behaviour_events.csv", index=False)

    # Summary
    summary = {
        "seed": args.seed,
        "documents": {
            "total": int(len(docs_df)),
            "by_class": {c: int((docs_df["doc_class"] == c).sum()) for c in DOC_CLASSES},
            "sensitive": int((docs_df["sensitivity"] == "sensitive").sum()),
            "non_sensitive": int((docs_df["sensitivity"] == "non_sensitive").sum()),
        },
        "behaviour_events": {
            "total": int(len(events_df)),
            "anomalies": int(events_df["is_anomaly"].sum()),
            "normal": int((events_df["is_anomaly"] == 0).sum()),
            "users": int(args.users),
        },
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2))

    print(f"Wrote {len(docs_df)} documents and {len(events_df)} events to {out_dir}")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
