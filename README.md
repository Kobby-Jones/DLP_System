# ML-Based Data Loss Prevention System for Small Accounting Firms

A centralised, machine-learning-driven Data Loss Prevention (DLP) system that protects
sensitive accounting documents using two-stage decision logic: **classify document
sensitivity**, then **assess user behaviour**, then **apply a policy response**
(allow / log / warn / alert / block).

## Modules
Authentication · Role Management · Dashboard · Endpoint Agent · Document Scanner ·
Document Classification · Behaviour Analytics · Policy Engine · Alert Engine ·
Audit Logs · Incident Management · Reporting · ML Pipeline · Settings ·
Model Management · Administration

## Stack
- **Frontend:** React, TypeScript, Vite, TailwindCSS, React Router, React Query, Axios, Recharts
- **Backend:** Python, FastAPI, SQLAlchemy, PostgreSQL, Alembic, JWT
- **ML:** scikit-learn (TF-IDF + SVM + Random Forest; Isolation Forest), pandas, numpy, spaCy, Faker, joblib
- **Deploy:** Docker, Docker Compose, Nginx, GitHub Actions, Ubuntu

## Build order
This project is built in 16 phases (see `docs/PHASE1_DESIGN.md`). Each phase is completed and
verified before the next begins.

**Current status: Phase 1 (design) complete.**

## Privacy by design
The central backend stores event metadata, sensitivity labels, risk scores, hashes, alerts,
and audit logs — **never raw client documents**.
