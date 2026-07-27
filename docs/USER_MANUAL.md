# User Manual

For the person who runs the DLP system day to day — typically a partner, office manager or IT
contact at the firm. No technical background assumed.

---

## What this system does

It watches how staff handle documents on their work computers and steps in when something looks
risky. It makes decisions in two stages:

1. **Is this document sensitive?** Payroll, tax returns, invoices, bank statements, financial
   statements and client records are sensitive. Meeting notes and supply orders are not.
2. **If it is sensitive, is this person's behaviour normal?** Opening a payroll file at the desk on
   a Tuesday afternoon is normal. Copying 120 client files to a personal USB drive at 2 a.m. is not.

Only when *both* signals point to risk does the system warn, alert or block. This is deliberate: a
tool that alerts on ordinary work gets ignored within a week.

**It does not read or store your clients' documents.** The system keeps a record of *what happened*
— who, when, what type of file, which channel — never the file contents.

---

## Signing in

Go to your firm's DLP address (your IT contact will provide it, e.g. `https://dlp.yourfirm.com`)
and sign in with your email and password. Use the sun/moon icon for dark mode.

---

## The Dashboard

Your daily overview:

- **Events monitored** — total activity recorded.
- **Open alerts** — items waiting for someone to look at them. This is the number that matters.
- **Open incidents** — grouped cases under investigation.
- **Files scanned** — documents that have been classified.
- **Decisions by response** — the mix of allow/log/warn/alert/block.
- **Live events** — recent activity as it arrives, with its risk level and outcome.

A healthy day looks like mostly `allow` and `log`, with **no** open alerts.

---

## Responses explained

| Response | Meaning | What you do |
|---|---|---|
| **Allow** | Ordinary, non-sensitive activity | Nothing |
| **Log** | Sensitive document, normal behaviour — recorded for the audit trail | Nothing |
| **Warn** | Sensitive document, slightly unusual behaviour | Review when convenient |
| **Alert** | Sensitive data heading to USB, cloud or email in an unusual way | Review promptly |
| **Block** | High-risk handling of sensitive data — the action is stopped | Investigate now |

---

## Working with alerts

**Alerts** lists everything needing attention, newest first, colour-coded by severity
(critical / high / medium). Filter by status to see only what's open.

For each alert you can:
- **Ack** (acknowledge) — "I've seen this and I'm looking into it." It's assigned to you.
- **Resolve** — "Dealt with, no further action."

A sensible routine: check open alerts each morning, acknowledge what you're investigating, resolve
what turns out to be legitimate. Most alerts have an innocent explanation — an accountant genuinely
did need to take those files to a client meeting. The value is that you *know*, and there's a record.

**Incidents** group several high-severity alerts involving the same person, so a pattern of risky
behaviour becomes one case rather than a scattering of separate warnings.

---

## Policies

**Policies** shows the rules that decide each response, in the order they're checked — the first
matching rule wins.

The default rules are:

| Priority | Situation | Response |
|---|---|---|
| 10 | Sensitive document + high-risk behaviour | Block |
| 20 | Sensitive document + suspicious behaviour, going to USB/cloud/email | Alert |
| 30 | Sensitive document + suspicious behaviour | Warn |
| 40 | Sensitive document + normal behaviour | Log |
| 50 | Non-sensitive document | Allow |

**Try a scenario** — the evaluator at the top lets you pick a situation (sensitivity, risk, role,
action, destination) and see exactly what the system would do and which rule fired. Use this before
changing anything.

Changing rules requires an administrator. Getting too many alerts? Make a rule stricter. Worried
something is slipping through? Add a higher-priority rule — for example blocking all printing of
payroll regardless of behaviour.

---

## Authorizations (approved exceptions)

Sometimes a blocked action is legitimate — the year-end handover of payroll files to your external
auditor, or a one-off migration to a new cloud folder. Don't weaken the policy for everyone;
grant a scoped **authorization** instead (Authorizations page, supervisors and admins):

1. Enter the staff member's email, a reason, and an expiry (required, at most 30 days).
2. Optionally narrow it to one action and channel — narrower is safer.
3. While the grant is active, that person's matching warn/alert/block decisions are downgraded to
   **log**: the work proceeds, nothing is quarantined, no alarm is raised — but every covered
   action is still recorded, tagged with the authorization and your reason.

Three safeguards are built in and cannot be bypassed: you can never authorize *yourself* (a
second person must approve risky work), every grant expires on its own, and an authorized action
is never invisible — it is logged, not allowed silently. Revoking a grant restores blocking
immediately, and both granting and revoking appear in the audit log.

---

## Reports

**Reports** shows activity over the last 30 days: events per day, the mix of responses, and
documents by type. Use **Export decisions / alerts / audit** to download CSV files for a board
paper, an auditor, or your own records.

---

## Audit Logs

Every action in the system is recorded permanently — logins, user changes, policy edits, alert
handling, and agent activity. **Nobody can edit or delete these entries, including administrators.**

That matters for two reasons: it demonstrates to a regulator or client that you have accountability
controls, and it protects staff, since the record shows what actually happened rather than what
someone remembers.

Filter by action type to answer questions like "who changed our policies last month?"

---

## Users and Roles

**Users** manages accounts (administrators only). Each staff member needs an account before their
computer's agent can be installed.

| Role | Can do |
|---|---|
| **Admin** | Everything, including users and policies |
| **Supervisor** | Review alerts and incidents, view reports |
| **Auditor** | Read-only, including audit logs |
| **Accountant / Staff** | Ordinary staff — monitored, no dashboard access |

Give people the least access they need. Most staff need no account beyond the one their agent
enrols against.

---

## The workstation agent

Each monitored computer runs a small background program. It:
- starts automatically with the computer and needs no attention;
- has no window and cannot be closed by a standard user;
- reports *activity*, never document contents;
- keeps working if the server is temporarily unreachable, sending events once it returns.

Monitored computers appear under **Devices**. If one stops reporting, its "last seen" time will fall
behind — worth asking about.

### What staff see on their computer

The server's decision for each activity is enforced on the workstation itself:

- **Warn / Alert** — the staff member gets a desktop notification saying the activity was flagged
  (and, for alerts, that it was reported to a supervisor). Nothing is removed.
- **Block** — the offending file is immediately moved out of the monitored or cloud-sync folder into
  a locked **quarantine** area on that computer, and the notification tells the person to contact
  their supervisor. A file removed from a cloud-sync folder cannot be uploaded by the sync client.

### Releasing a blocked file (false positives)

If a legitimate file was blocked, an administrator on that workstation lists and restores it:

```
python -m src.quarantine list
python -m src.quarantine restore <quarantined-file-name>
```

The file returns to exactly where it was taken from (never overwriting a newer copy), and every
quarantine and restore is recorded in the agent's manifest. Enforcement can be switched to
monitor-only per workstation (`enforcement_enabled = false` in `agent.ini`) during rollout.

---

## Frequently asked questions

**Does it read our clients' files?**
No. It classifies the *type* of document and records that a file of that type was handled. Content
is never stored or transmitted.

**Will it slow computers down?**
No. It checks for activity every few seconds and uses negligible resources.

**Someone had a legitimate reason for an alert. Have I done something wrong?**
No — that's normal and expected. Acknowledge it, note the explanation, resolve it. The system flags
the unusual; you supply the context.

**Can staff turn it off?**
Not without administrator rights on their machine. That's deliberate — protection you can switch off
isn't protection.

**Do we have to tell staff?**
Yes. Monitoring should be disclosed in your staff handbook or acceptable-use policy. Beyond the
legal position in most jurisdictions, undisclosed monitoring damages trust far more than the
monitoring itself.

**What if we get too many alerts?**
Tune the policies. Persistent noise means the rules don't match how your firm actually works — that's
a configuration issue, not something to endure.

---

## Getting help

- Check **Audit Logs** to see what happened and when.
- Your IT contact can check server logs and the agent log on a workstation
  (`C:\ProgramData\DLPAgent\agent.log`).
- Technical detail lives in `DEPLOYMENT.md`, `INSTALLATION.md` and `API.md`.
