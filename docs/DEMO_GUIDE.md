# Demonstration Guide — Guaranteed Demo Data

Everything referenced here is produced by `python scripts/demo_data.py` against a
running backend, and every value in that script was verified against the models
trained with `--seed 42` to give the exact outcome listed below. Timestamps are
pinned inside the events (hour and weekday are model features), so the results
do not depend on when you run the demo.

## Setup (once)

```bash
cd ml && python -m classification.train --seed 42 && python -m behaviour.train --seed 42
cd ../backend && uvicorn app.main:app          # seeds admin, roles, policies on startup
cd .. && python scripts/demo_data.py           # ~10 seconds; prints ✓ per check
```

Re-running the script is safe: users and documents are reused; extra events only
make the dashboard fuller.

## The cast (all passwords `DemoPass123!`)

| Person | Email | Role | Story |
|---|---|---|---|
| Admin | admin@dlpsystem.com | admin | full control, settings, model management |
| Kwame Owusu | kwame.owusu@dlpsystem.com | supervisor | works alerts, grants the authorization |
| Ama Mensah | ama.mensah@dlpsystem.com | accountant | legitimate year-end handover (authorized exception) |
| Kofi Boateng | kofi.boateng@dlpsystem.com | accountant | the insider-threat storyline |
| Efua Asante | efua.asante@dlpsystem.com | auditor | read-only oversight |

## Feature-by-feature: data → guaranteed result

**1. Document classification (Files, Model Performance).** Eight documents, one
per class, each verified to classify correctly: `payroll_register_jul2026.xlsx`
(payroll, conf 0.84), `invoice_INV-2026-0731.pdf` (invoice, 0.98),
`gcb_statement_jun2026.pdf` (bank_statement, 0.95), `gra_corporate_return_2025.pdf`
(tax), `statement_of_financial_position_2025.xlsx` (financial_statement),
`client_record_osei_enterprises.docx` (client_records) — all **sensitive** — and
`office_notice_aircon.docx` (administrative), `community_football_fixtures.txt`
(unknown) — both **non_sensitive**. To demo interactively, paste any of these
texts (they're inside `scripts/demo_data.py`) into the file-scan endpoint or
tell the story from the script's ✓ output.

**2. The five policy responses (Policies, Decisions).** Five events on Kofi's
workstation, each landing on a different response — this is the heart of the demo
because it walks the entire proposal flowchart with one row per branch:

| # | Story | Event data | Risk (measured) | Result |
|---|---|---|---|---|
| A | Opens the aircon notice, Tue 11:00 | file_access, local, 1 file, non-sensitive | normal (0.079) | **allow** |
| B | Opens July payroll, Tue 10:00 | file_access, local, 1 file, sensitive 0.8 | normal (0.101) | **log** |
| C | Prints 30 client files, Sun 23:00 | print, printer, 150 MB, sensitive 0.9 | suspicious (−0.030) | **warn** |
| D | Copies 12 bank statements to USB, Fri 17:00 | file_copy, usb, 80 MB, sensitive 0.8 | suspicious (−0.022) | **alert** |
| E | Uploads 45 payroll files to cloud, Sat 02:30 | cloud_upload, cloud, 450 MB, sensitive 0.95 | high_risk (−0.100) | **block** |

Talking point: C and D have the *same* risk level — the destination decides.
Suspicious handling toward an exfiltration channel (USB/cloud/email) alerts a
supervisor; toward the office printer it only warns the user. In the Policies
page simulator, enter sensitivity=sensitive, risk=high_risk to reproduce E live.

**3. Alerts & incidents.** Scenario D creates a high alert; scenario E (run
twice) creates critical alerts that the engine groups into **one open incident**
for Kofi. Demo the workflow as Kwame: acknowledge → resolve an alert; open the
incident and show the linked alerts.

**4. Authorizations (approved exceptions).** The script shows the full arc:
Ama attempts the same night burst → **block**; Kwame grants her a 5-day
authorization scoped to cloud_upload/cloud ("Year-end handover to external
auditors"); the identical burst now returns **log**, with the decision reason
naming the authorization; her USB copy — outside the grant's scope — still
**alerts**. The page shows Ama's grant as ACTIVE and Kofi's as REVOKED. Live
demo move: revoke Ama's grant on stage, re-run
`python scripts/demo_data.py` and point at step 5's first line — she blocks again.
(Granting is also worth doing live to show the self-authorization refusal:
log in as Kwame and try to authorize *kwame.owusu@* — rejected, two-person rule.)

**5. Settings.** `organisation.name` is customised to "Adinkra & Associates
Chartered Accountants" — show the *customised* badge, edit a value as admin,
then log in as Efua to show read-only, and point at the `setting.update` entry
in Audit Logs. Reset reverts to the default.

**6. Model Performance.** Shows real seed-42 metrics (SVM ≈ 98.75% accuracy vs
RF ≈ 97.19%, and the behaviour detector's detection/false-positive rates with
its confusion matrix). Admin-only Activate/Sync buttons demonstrate role gating.

**7. Reports, Audit, Users/Roles.** All populated by the above: events/day and
the response mix chart are non-empty, CSV exports have rows, and the audit log
shows user creation, the setting change, and authorization grant/revoke.

## The physical demo: live blocking on a workstation

This is the most persuasive two minutes. On a machine running the agent (or in
a second terminal with the agent configured against your backend), run:

```bash
# 45 sensitive-named files landing in a watched cloud-sync folder at once
for i in $(seq -w 1 45); do
  head -c 200000 /dev/urandom > /path/to/cloud-folder/payroll_batch_$i.xlsx
done
```

Within one poll cycle (~3 s): a desktop notification appears, the 45 files
vanish from the folder into quarantine, and the dashboard shows the block
decision, a critical alert, and the incident. Then release one file on stage:

```bash
python -m src.quarantine list
python -m src.quarantine restore <name-from-list>
```

A single file named `meeting_notes.xlsx` dropped in the same folder passes
through untouched — the contrast makes the point. (Filename sensitivity hints
the agent recognises: payroll, tax, invoice, statement, bank, salary,
financial, client.)

## If a ✓ becomes a ✗

The only ways the guaranteed outcomes change: models trained without
`--seed 42` (retrain), missing `ml/artifacts` (train first — the backend
degrades risk to *normal* without the behaviour model, so E comes back `log`),
or edited/deactivated default policies (re-seed or restore priorities 10–50).
