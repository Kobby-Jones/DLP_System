# Phase 6 — Behaviour Analytics (Isolation Forest → Normal / Suspicious / High-Risk)

An unsupervised Isolation Forest that scores user-behaviour events and maps them onto the three
risk levels the proposal requires. Built from scratch this phase, verified by training on the
Phase 4 behaviour data and running the test suite.

## What was built

`ml/behaviour/`:
- **`features.py`** — turns raw events into the model's feature matrix: one-hot encodes
  role/action/channel, log-scales the skewed `file_count` and `total_size_bytes`, and standardises
  `hour`, `day_of_week`, `sensitivity_score`, `recent_sensitive_count`. Missing fields are filled
  with safe defaults so inference is robust to partial events.
- **`model.py`** — the Isolation Forest pipeline (200 trees, contamination 0.05) plus the
  three-band `RiskThresholds`. Score-to-band mapping is derived **unsupervised**: the model's own
  decision boundary (score < 0, set by contamination) is the "suspicious" cut-off, and the deepest
  outliers (bottom 2% of scores) escalate to "high_risk". Ground-truth labels are never used to fit
  or to set thresholds — only to evaluate.
- **`train.py`** — fits the model on a training split, derives thresholds from the training score
  distribution, evaluates detection on a held-out split, and persists the model bundle, a metrics
  JSON, and a score-distribution plot.
- **`predict.py`** — `BehaviourAnalyzer.assess(event)` returns `risk_level`, `anomaly_score`, and an
  `is_anomaly` flag. Cached singleton via `get_analyzer()`; reused by the policy engine (Phase 9)
  and backend ML service (Phase 7).

## Results (test set, seed 42, held-out 25%)

| Metric | Value |
|---|---|
| Detection rate (recall) | **0.9855** |
| Precision | **0.9067** |
| F1 | **0.9444** |
| False-positive rate | **0.0049** |

Confusion: 68 true positives, 1 missed anomaly, 7 false positives, 1,424 true negatives. Risk-band
assignment on the test set: 1,425 normal, 56 suspicious, 19 high-risk. The low false-positive rate
matters — a core proposal goal is *reducing* false alerts, so a detector that flags nearly every
real anomaly while raising false alarms on only ~0.5% of normal activity is exactly the target
behaviour.

Why anchor "suspicious" to the model's boundary rather than a fixed percentile: an early version
flagged the bottom 10% of scores, which over-flagged (precision ~0.39) because the true anomaly
rate is ~5%. Tying the cut-off to the Isolation Forest's contamination boundary aligns the flag
rate with the model's own outlier estimate and lifts precision to ~0.91 with no loss of recall.

## Run it

```bash
cd ml && source .venv/bin/activate && pip install -r requirements.txt
python -m behaviour.train --seed 42
```
If `datasets/behaviour_events.csv` is missing, training generates it first automatically.

Inference check:
```bash
python -c "from behaviour.predict import get_analyzer; \
print(get_analyzer().assess({'role':'staff','action':'usb_insert','channel':'usb', \
'file_count':180,'total_size_bytes':900000000,'hour':3,'day_of_week':6, \
'sensitivity_score':0.98,'recent_sensitive_count':35}).to_dict())"
```

## Testing steps

```bash
cd ml && source .venv/bin/activate && pytest -q      # expect 17 passed
```
The behaviour tests assert defaults fill correctly, the risk bands classify as intended, detection
recall exceeds 85% with FPR under 15% on a fresh split, the model round-trips through
`BehaviourAnalyzer`, a clear anomaly scores lower than a clear normal event, and a missing model
raises clearly.

## Verification checklist

- [x] Isolation Forest trains unsupervised on the Phase 4 behaviour features.
- [x] Continuous scores map to normal / suspicious / high_risk via unsupervised thresholds.
- [x] Detection rate, precision, F1, false-positive rate and confusion matrix are reported.
- [x] A clear anomaly is scored more anomalous than a clear normal event.
- [x] Model bundle (pipeline + thresholds) persists and reloads for inference.
- [x] Strong detection with a very low false-positive rate (not over-flagging).
- [x] Full ML test suite passes (17/17).
