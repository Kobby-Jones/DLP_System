# Access Windows — the administrator decides who may work when

## What changed and why

Previously the *time* of an action mattered only through the behaviour model,
which infers whether a moment looks unusual. That is useful, but it is an
inference: mid-morning activity rarely looks anomalous, so a demonstration held
at 11:00 could not reliably produce a block.

An **access window** is the opposite kind of rule: the administrator states
outright when a person is permitted to handle sensitive files. Anything outside
that statement is acted on **immediately** — no model consulted, no waiting for
a particular hour.

## Using it (Access Windows page)

1. Choose the person.
2. Tick the days and set the permitted times (e.g. Mon–Fri, 08:00–17:00).
3. Choose what happens **outside** those hours: block the file, alert a
   supervisor, or warn the user.
4. Choose the scope: sensitive files only (default) or all activity.

Each rule shows whether it is **inside** or **outside** its window right now,
and each person shows a live **Allowed now / Blocked now** badge, so you can see
the effect before anyone tests it. Toggle a rule off to suspend it instantly;
remove it to return the person to unrestricted.

**A person with no rule is unrestricted** — the behaviour model still applies to
them exactly as before. Nothing about the existing flow changed.

Times are wall-clock times in the firm's timezone (Settings →
`organisation.timezone`, default Africa/Accra). Overnight windows work: a rule
of 22:00–06:00 on Friday covers Friday night into Saturday morning.

## How it fits with the rest of the system

```
document sensitivity + behaviour risk
        ↓
   policy engine            → allow / log / warn / alert / block
        ↓
   access window            → may only RAISE the response (never lower it)
        ↓
   authorization            → a supervisor's approval lowers it to log
        ↓
   decision recorded, alert raised, agent enforces
```

Two properties worth stating in a defence:

- **Escalate-only.** A "warn outside hours" rule cannot soften a block the
  policy already decided. Rules can tighten, never weaken.
- **Authorizations still win.** If a supervisor has approved that person's
  out-of-hours work, the action proceeds and is logged with the approval named.
  Access windows do not create a trap with no key.

Every rule created, toggled or removed is written to the audit log, and every
decision it drives records the human-readable reason
("Outside the hours set for this user (Mon-Fri 08:00-17:00); activity at
Tue 14:29 is not permitted").

## Demonstration — no commands, just copy a file

Set up once (agent.ini on the laptop): `poll_interval = 1`,
`notification_style = popup`.

1. **Access Windows page** → add a rule for the demo user whose permitted hours
   *exclude the present moment*, outside response **Block**. The badge reads
   "Blocked now".
2. **Copy one sensitive file** (e.g. `payroll_register_jul2026.csv`) into the
   watched cloud folder or onto a USB stick.
3. Within ~1–2 seconds: alert sound, pop-up dialog, and the file **disappears**
   from the folder. The dashboard shows the block, a critical alert, and the
   incident.
4. Change the rule's outside response to **Warn**, copy another file: the user
   gets a warning pop-up and the file **stays** — the administrator chose the
   severity, not the model.
5. Toggle the rule off, copy again: normal handling resumes.
6. Optional: grant an Authorization for that person and copy once more — it now
   goes through and is logged, naming who approved it.

Verified end to end on a Tuesday at 14:29 (ordinary working hours): rule set →
same file blocked in under two seconds, quarantined, pop-up raised; rule
switched to warn → file kept; rule removed → normal handling.

### Two things to know for the demo

- Copy a **different file name** each time. Re-copying the same name may not
  register as new activity.
- If you want to show **Warn**, use a fresh file after a quiet moment. Access
  windows only escalate, so if repeated copying has already pushed the
  behaviour model to "alert", a warn rule will not pull it back down.

## Everything can be driven from the dashboard

The Policies page now has an on/off switch per policy, so the deterministic
zero-tolerance rule can be enabled with a click — no terminal needed.
`scripts/demo_mode.py` still exists for convenience, but nothing requires it.

## The user-removal fix

Deleting a user used to fail with a database error whenever that person had any
history, because devices, events, alerts, audit entries and authorizations all
reference them.

Now:

- A user with **no history** is deleted outright.
- A user **with history** is **deactivated**: they can no longer sign in, but
  every record that names them stays intact. The dashboard explains exactly what
  is holding the account ("1 devices, 3 events") instead of showing an error.
- Deactivated accounts show a **Reactivate** action.
- Both outcomes are audit-logged (`user.deleted` / `user.deactivated` /
  `user.reactivate`).

In a compliance tool this is the correct behaviour: erasing a monitored user
would destroy the evidence the system exists to keep.
