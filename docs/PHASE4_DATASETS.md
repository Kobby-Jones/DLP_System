# Phase 4 — ML Dataset Generator (Synthetic Data)

A reproducible, seedable generator that produces the labelled synthetic datasets the Phase 5–6
models train and are evaluated on. Real accounting records can't be used for privacy/ethical
reasons (a requirement from the proposal), so everything is generated with Faker in a Ghanaian
small-accounting-firm context (GRA, SSNIT, TIN, GH cedis). Verified by an 8-test suite and
byte-for-byte reproducibility checks.

## What was built (`ml/data_generation/`)

**`documents.py`** — per-class text templates for all eight document classes (payroll, tax,
invoice, financial_statement, bank_statement, client_records, administrative, unknown). Each
template weaves class-distinctive vocabulary and realistic figures (salaries with SSNIT/PAYE
deductions, tax returns with taxable income, invoices with VAT, balance sheets, bank statements,
confidential client records) so a TF-IDF + SVM/Random Forest classifier has strong signal.
Sensitivity is assigned by business context: the six financial/PII classes are `sensitive`;
administrative and unknown are `non_sensitive`.

**`behaviour.py`** — builds a synthetic staff roster (weighted toward accountants/staff) and emits
activity events. Most follow normal working patterns (work hours, weekdays, small file counts,
low sensitivity); a configurable fraction (~5%) are injected anomalies (off-hours bulk transfers
of many sensitive files to USB/cloud, mass printing). Each event carries the proposal's
behavioural features — user, role, time, action, channel, device, file count, size, sensitivity
score, recent sensitive-file activity — plus a ground-truth `is_anomaly` label so Phase 6 can
report detection rate and false-positive rate even though Isolation Forest trains unsupervised.

**`generate.py`** — CLI that seeds every RNG (Python `random`, NumPy, Faker), generates both
datasets, and writes `documents.csv`, `behaviour_events.csv`, and `summary.json`.

**`config.py`** — fixed reference date so no generation call depends on wall-clock time (the key
to true reproducibility).

## Run it

```bash
cd ml
pip install -r requirements.txt
python -m data_generation.generate --docs 1600 --events 6000 --seed 42
```

Options: `--docs`, `--events`, `--users`, `--anomaly-rate`, `--seed`, `--out-dir`.

Example run summary (seed 42): 1600 documents (200 per class → 1200 sensitive / 400 non-sensitive)
and 6000 behaviour events (~268 anomalies).

## Testing steps

```bash
cd ml
python -m pytest tests -q      # 8 passed
```

Reproducibility check (same seed → identical files):

```bash
python -m data_generation.generate --docs 1600 --events 6000 --seed 42 --out-dir ./a
python -m data_generation.generate --docs 1600 --events 6000 --seed 42 --out-dir ./b
md5sum a/*.csv b/*.csv        # matching checksums
```

## Verification checklist

- [x] Generates all eight document classes, balanced, with correct sensitivity labels.
- [x] Document text is class-distinctive (real accounting vocabulary and figures).
- [x] Behaviour events include every required feature plus a ground-truth anomaly label.
- [x] Anomalous events differ meaningfully from normal (higher sensitivity, volume, off-hours).
- [x] Same seed produces byte-identical `documents.csv`, `behaviour_events.csv`, `summary.json`.
- [x] Different seeds produce different data.
- [x] Test suite passes (8/8), including a CLI end-to-end reproducibility test.
- [x] `datasets/` is git-ignored (regenerated from seed, never committed).
