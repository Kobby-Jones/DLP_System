# Architecture

A consolidated view of the built system. `PHASE1_DESIGN.md` holds the original design with the full
database and API specification; this describes what was actually implemented.

## Overview

A centralised monitoring-and-response system. Endpoint agents observe document handling and stream
event metadata to a FastAPI core, which classifies sensitivity, scores behavioural risk, applies
policy, and records the outcome. Administrators work through a React dashboard.

```
Staff workstation                Server                              Administrator
┌──────────────┐   REST/JWT   ┌──────────────────────────────┐    ┌──────────────┐
│ Endpoint     │─────────────▶│ Ingest → Classify (TF-IDF+   │    │ React        │
│ Agent        │              │          SVM/RF)             │◀──▶│ dashboard    │
│ file · USB · │              │        → Behaviour risk      │    │ (via Nginx)  │
│ clipboard ·  │              │          (Isolation Forest)  │    └──────────────┘
│ print · cloud│              │        → Policy engine       │
└──────────────┘              │        → Decision            │
                              │        → Alert / Incident    │
                              │        → Audit log           │
                              └────────────┬─────────────────┘
                                           ▼
                                    PostgreSQL (metadata only)
```

## The two-stage decision

The system's defining behaviour, from the proposal's Figure 3.4:

1. **Classify** the document. Non-sensitive → allow and log.
2. **Score behaviour** only if sensitive — role, action, channel, time, file count, transfer size,
   sensitivity, recent activity.
3. **Apply policy** over both signals plus role and destination → allow / log / warn / alert / block.

Generalising step 3 into a configurable policy engine (rather than hard-coding "anomalous ⇒ block")
means administrators can tune responses without code changes; the seeded defaults reproduce the
proposal's flowchart exactly.

## Components

| Component | Implementation |
|---|---|
| Endpoint agent | Python, stdlib-first collectors; Windows Service / tray / systemd / launchd |
| Document classification | TF-IDF → LinearSVC (calibrated) and Random Forest; SVM active at 98.75% accuracy |
| Behaviour analytics | Isolation Forest, unsupervised risk banding; 0.986 detection, 0.005 false-positive rate |
| Policy engine | Priority-ordered JSON condition matching, first match wins |
| Alert engine | Severity mapping, incident grouping per user |
| Audit | Append-only actor log + immutable decision records |
| Dashboard | React + TypeScript + TanStack Query + Recharts |
| Delivery | Docker Compose, Nginx, GitHub Actions |

## Key design decisions

**Metadata only.** The central store keeps event metadata, labels, risk scores, hashes, alerts and
audit records — never client document contents. Classification runs on transient text that is
discarded once a label is produced.

**Two token audiences.** User tokens and device tokens are distinct and non-interchangeable, so a
compromised workstation cannot administer the system.

**Models trained outside the image.** Artifacts are mounted read-only, so retraining needs a
container restart rather than an image rebuild — and the backend pins the same scikit-learn/numpy
versions used for training so unpickling is safe.

**Two immutable records.** `audit_logs` answers "who did what"; `decisions` answers "what did the
system decide, and why". Together they give the accountability trail the FTC Safeguards Rule
expects.

**Fail fast on insecure configuration.** In production, default secrets, a weak signing key or a
SQLite database prevent startup. A DLP system running on defaults protects nobody.

## Data model

14 tables: `roles`, `users`, `refresh_tokens`, `devices`, `files`, `classifications`,
`behaviour_events`, `decisions`, `policies`, `alerts`, `incidents`, `audit_logs`, `models`,
`settings`. Full column specification in `PHASE1_DESIGN.md` §4.

`decisions` is the spine: it links a behaviour event to the classification, the behaviour model, the
matched policy, and the resulting response with a human-readable reason.
