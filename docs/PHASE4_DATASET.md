# Phase 4 — ML Dataset Generator (Synthetic Documents + Behaviour Data)

A reproducible Faker-based generator that produces the labelled data the ML models train and
evaluate on. Real accounting records can't be used (privacy/ethics), so this synthesises
realistic documents and user-behaviour events instead. Verified by a 7-test suite, including a
byte-for-byte reproducibility check.

## What was built

`ml/data_generation/`:
- **`config.py`** — fixed reference dates (`2026-01-31`, 90-day behaviour window) so generation
  never depends on wall-clock time, which is what makes runs reproducible.
- **`documents.py`** — per-class document templates with class-distinctive, Ghana-localised
  vocabulary (GRA, SSNIT, TIN, GH cedis). Classes: payroll, tax, invoice, financial_statement,
  bank_statement, client_records, administrative, unknown. To avoid trivially separable classes,
  documents share letterheads/footers, sometimes drop their title line, and ~⅓ include a short
  fragment of another class — producing realistic overlap. Sensitivity is mapped by business
  context (accounting records = sensitive; administrative/unknown = non-sensitive).
- **`behaviour.py`** — a role-weighted staff roster and activity events. Normal events follow
  weekday working-hours patterns; injected anomalies are off-hours bulk transfers of sensitive
  files to USB/cloud, mass printing, etc. Every event has a ground-truth `is_anomaly` label.
  Features match the proposal's behavioural inputs: user, role, time, action, channel, device,
  file count, total size, sensitivity score, recent sensitive-file activity.
- **`generate.py`** — CLI orchestrator that seeds all RNGs and writes the datasets + a summary.

## Outputs (`ml/datasets/`)

| File | Contents |
|---|---|
| `documents.csv` | `id, doc_class, sensitivity, file_name, extension, size_bytes, text` |
| `behaviour_events.csv` | `event_id, user_id, role, device_id, timestamp, hour, day_of_week, action, channel, file_count, total_size_bytes, sensitivity_score, recent_sensitive_count, is_anomaly` |
| `summary.json` | seed, totals, per-class and sensitivity distribution, anomaly count |

A ready-made dataset generated with `--seed 42` (1,600 documents, 6,000 events) ships in
`ml/datasets/` so you can inspect it without running anything.

## Run it

```bash
cd ml
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python -m data_generation.generate --docs 1600 --events 6000 --seed 42
```

Options: `--docs`, `--events`, `--users`, `--anomaly-rate`, `--seed`, `--out-dir`.

## Testing steps

```bash
cd ml
source .venv/bin/activate
pip install -r requirements.txt
pytest tests/test_generation.py -q      # expect 7 passed
```

Reproducibility can also be checked by hand:
```bash
python -m data_generation.generate --seed 42 --out-dir /tmp/a
python -m data_generation.generate --seed 42 --out-dir /tmp/b
md5sum /tmp/a/documents.csv /tmp/b/documents.csv   # hashes match
```

## Verification checklist

- [x] Same `--seed` produces byte-identical `documents.csv` and `behaviour_events.csv`.
- [x] Different seeds produce different data.
- [x] All eight document classes are represented; text is never empty.
- [x] Sensitivity labels follow the business-context mapping exactly.
- [x] Behaviour events carry valid hours (0–23), weekdays (0–6) and `is_anomaly ∈ {0,1}`.
- [x] Anomalous events are measurably more extreme (file count, size, sensitivity) than normal.
- [x] `summary.json` records the seed and correct totals.
- [x] Test suite passes (7/7).
