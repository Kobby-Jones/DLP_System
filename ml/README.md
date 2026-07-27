# ML Pipeline

Machine-learning components of the DLP system. **Phase 4 delivers the synthetic dataset
generator**; document classification (Phase 5) and behaviour analytics (Phase 6) build on the
data it produces.

## Why synthetic data
Real accounting records cannot be used for privacy and ethical reasons, so training and testing
data is generated with Faker. Content is localised to a Ghanaian small-accounting-firm context
(GRA, SSNIT, TIN, GH cedis) to match the project setting.

## Generate datasets
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m data_generation.generate --docs 1600 --events 6000 --seed 42
```
Outputs to `datasets/`:
- `documents.csv` — `id, doc_class, sensitivity, file_name, extension, size_bytes, text`
- `behaviour_events.csv` — `event_id, user_id, role, device_id, timestamp, hour, day_of_week,
  action, channel, file_count, total_size_bytes, sensitivity_score, recent_sensitive_count,
  is_anomaly`
- `summary.json` — counts and class distribution

Options: `--docs`, `--events`, `--users`, `--anomaly-rate`, `--seed`, `--out-dir`.

## Reproducibility
Every source of randomness (`random`, `numpy`, Faker) is seeded, and dates are anchored to a
fixed reference date — so a given `--seed` produces byte-identical CSVs on every run.

## Design notes
- **Documents** are templated per class with class-distinctive vocabulary, but deliberately share
  letterheads, footers and occasional cross-class fragments, and sometimes drop their title line.
  This prevents trivial separability so the Phase 5 classifier shows a realistic confusion matrix
  rather than a perfect diagonal. Sensitivity: all accounting record types are `sensitive`;
  `administrative` and `unknown` are `non_sensitive`.
- **Behaviour events** follow each user's normal weekday/working-hours pattern; a configurable
  fraction are injected anomalies (off-hours bulk transfers of sensitive files to USB/cloud, mass
  printing). Each event carries a ground-truth `is_anomaly` label so the unsupervised Isolation
  Forest (Phase 6) can be evaluated for detection and false-positive rates.

## Tests
```bash
pytest tests/test_generation.py -q
```

---

## Document classification (Phase 5)

Train and compare two classifiers over `datasets/documents.csv`:

```bash
python -m classification.train --seed 42
```

- **TF-IDF + SVM** (`LinearSVC` calibrated for probabilities) and **TF-IDF + Random Forest**.
- Writes `artifacts/classification_metrics.json`, `artifacts/confusion_*.png`, and joblib models;
  the better model (macro-F1) becomes the active `artifacts/document_classifier.joblib`.
- Latest run (seed 42): SVM accuracy **0.9875**, RF **0.9719**; residual error concentrated in the
  ambiguous `unknown` class.

Inference:
```python
from classification.predict import get_classifier
get_classifier().classify("PAYROLL REGISTER net pay SSNIT PAYE GRA").to_dict()
# -> {'predicted_class': 'payroll', 'sensitivity_label': 'sensitive', 'confidence': ..., ...}
```

Run all ML tests (dataset + classification):
```bash
pytest -q      # 12 passed
```

---

## Behaviour analytics (Phase 6)

Train the Isolation Forest anomaly detector over `datasets/behaviour_events.csv`:

```bash
python -m behaviour.train --seed 42
```

- Unsupervised Isolation Forest over role/action/channel + time, file count, transfer size,
  sensitivity score and recent sensitive-file activity.
- Continuous anomaly scores are mapped to **normal / suspicious / high_risk**: the model's own
  contamination boundary (score < 0) is the "suspicious" cut-off; the deepest outliers escalate to
  "high_risk". Thresholds are derived unsupervised — labels are used only for evaluation.
- Writes `artifacts/behaviour_detector.joblib`, `artifacts/behaviour_metrics.json`, and
  `artifacts/behaviour_score_distribution.png`.
- Latest run (seed 42): detection rate **0.986**, precision **0.907**, F1 **0.944**, false-positive
  rate **0.005**.

Inference:
```python
from behaviour.predict import get_analyzer
get_analyzer().assess({"role":"staff","action":"usb_insert","channel":"usb",
  "file_count":180,"total_size_bytes":900_000_000,"hour":3,"day_of_week":6,
  "sensitivity_score":0.98,"recent_sensitive_count":35}).to_dict()
# -> {'risk_level': 'high_risk', 'anomaly_score': ..., 'is_anomaly': True}
```

All ML tests:
```bash
pytest -q      # 17 passed
```
