# Phase 7 — Backend ML Integration (Inference + Model Registry)

The trained Phase 5/6 models are now served through FastAPI: live classification and behaviour
scoring, a file-scan endpoint that classifies and persists, and a model registry backed by the
`models` table. Verified with a 5-test integration suite that loads the real artifacts (no mocks).

## What was built

**Model loading (`app/ml/loader.py`)** — puts the `ml` package on the path (so the joblib
pipelines, which reference `ml` modules, unpickle) and exposes cached loaders for the document
classifier and behaviour analyzer. Missing artifacts raise `FileNotFoundError`, which the API turns
into a clear `503`. A decoupling fix moved the label constants into a Faker-free module, so
inference pulls in only scikit-learn/numpy/pandas — not the data-generation dependencies.

**Inference service (`app/services/ml_service.py`)** — thin wrapper: `classify_text`,
`assess_behaviour`.

**Endpoints**
- `POST /predict/classify` — text → predicted class, derived sensitivity, confidence, probabilities.
- `POST /predict/behaviour` — event features → `risk_level` (normal/suspicious/high_risk),
  anomaly score, `is_anomaly`.
- `POST /files/scan` — classifies text, then persists a `File` (metadata + SHA-256 hash, no raw
  content) and a `Classification` linked to the active classifier, and writes an audit record.
- `GET /files` — browse scanned file metadata (supervisor/admin/auditor).
- `GET /models`, `GET /models/{id}` — the model registry.
- `POST /models/sync` — reads the artifacts' metrics JSON and registers/updates model rows
  (accuracy, F1, confusion matrix, etc.), marking the active model per type.
- `POST /models/{id}/activate` — makes a model active (exclusive within its type) and clears the
  loader cache.

**Registry service (`app/services/model_registry_service.py`)** — upserts model rows from the
training artifacts and enforces one active model per type.

## How model loading works (worth understanding for the demo)

The joblib pipelines were fitted in the `ml` package and reference its modules by import path. The
backend adds the `ml` directory to `sys.path` (configurable via `ML_PACKAGE_DIR`) and loads the
active artifact from `ML_ARTIFACTS_DIR`. In Docker Compose the `ml/` directory is mounted read-only
at `/ml`, so models trained on the host are immediately available to the container without
rebuilding the image. The backend and `ml/` pin identical scikit-learn/numpy versions so
unpickling is safe.

## Run it

```bash
# 1) Train the models (once), so artifacts exist:
cd ml && source .venv/bin/activate && pip install -r requirements.txt
python -m classification.train --seed 42
python -m behaviour.train --seed 42

# 2) Run the stack (compose mounts ml/ into the backend):
cd .. && docker compose up --build

# 3) Register the trained models, then classify:
#   POST /api/v1/models/sync         (admin)
#   POST /api/v1/predict/classify    {"text": "..."}
#   POST /api/v1/predict/behaviour   {"role":"staff","action":"usb_insert", ...}
#   POST /api/v1/files/scan          {"text":"...","file_name":"invoice.pdf"}
```

If the models aren't trained yet, the predict/scan endpoints return `503` with a clear message
rather than crashing.

## Testing steps

```bash
cd backend
source ../.venv/bin/activate
pip install -r requirements.txt        # now includes scikit-learn/numpy/pandas/joblib
# ensure ml artifacts exist (train as above), then:
pytest -q                              # expect 19 passed
```

## Verification checklist

- [x] Backend loads the joblib models built by the `ml` package (cross-package unpickle works).
- [x] Inference needs no Faker/data-generation deps (label constants decoupled).
- [x] `POST /predict/classify` returns a live class + sensitivity + probabilities.
- [x] `POST /predict/behaviour` returns a live risk level; a clear anomaly scores below a normal event.
- [x] `POST /files/scan` classifies and persists File + Classification (+ audit log).
- [x] `POST /models/sync` registers models with their metrics; one active model per type.
- [x] `POST /models/{id}/activate` enforces exclusivity and refreshes the loader.
- [x] Untrained model → 503; unauthenticated request → 401.
- [x] Full backend suite passes (19/19).
