#!/usr/bin/env python3
"""Drive a complete, reproducible DLP demonstration against a running system.

Sends four realistic scenarios through the real API and prints what the system
decided for each, so a panel sees the full range of responses — allow, log,
warn/alert, block — rather than a screen of "normal".

Why this is needed: routine activity genuinely *is* normal, so simply copying a
few files during working hours correctly produces no alert. To show detection
you have to perform activity that is actually anomalous.

    python scripts/demo_scenario.py --url http://localhost --secret <enrollment-secret>

Requires: the stack running, models trained, and POST /models/sync done once.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys

try:
    import requests
except ImportError:  # pragma: no cover
    sys.exit("This script needs 'requests':  pip install requests")


SCENARIOS = [
    {
        "label": "1. Routine work — opening a couple of admin files",
        "expect": "allow / log",
        "event": {
            "action": "file_access", "channel": "local", "file_count": 2,
            "total_size_bytes": 14_000, "sensitivity_score": 0.0,
            "recent_sensitive_count": 1, "file_name": "meeting_notes.xlsx",
        },
    },
    {
        "label": "2. Normal accounting work — reviewing payroll on the local drive",
        "expect": "log (sensitive but normal behaviour)",
        "event": {
            "action": "file_access", "channel": "local", "file_count": 3,
            "total_size_bytes": 21_000, "sensitivity_score": 0.8,
            "recent_sensitive_count": 3, "file_name": "payroll_march_2026.xlsx",
        },
    },
    {
        "label": "3. Sensitive files copied to a USB drive",
        "expect": "warn / alert",
        "event": {
            "action": "file_copy", "channel": "usb", "file_count": 8,
            "total_size_bytes": 56_000, "sensitivity_score": 0.9,
            "recent_sensitive_count": 8, "file_name": "client_records_master.xlsx",
        },
    },
    {
        "label": "4. Bulk exfiltration — 120 client files to cloud at 02:00 Sunday",
        "expect": "block (high risk)",
        "event": {
            "action": "cloud_upload", "channel": "cloud", "file_count": 120,
            "total_size_bytes": 840_000, "sensitivity_score": 0.95,
            "recent_sensitive_count": 120, "file_name": "client_archive.zip",
            "_offhours": True,
        },
    },
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="http://localhost", help="Base URL of the DLP server")
    ap.add_argument("--secret", default="change_me", help="AGENT_ENROLLMENT_SECRET")
    ap.add_argument("--email", default="admin@dlpsystem.com", help="User the device belongs to")
    ap.add_argument("--admin-password", default="ChangeMe123!")
    args = ap.parse_args()

    api = args.url.rstrip("/") + "/api/v1"

    print(f"\nDLP demonstration against {api}\n" + "=" * 70)

    # 1. Enroll a demo device.
    enroll = requests.post(f"{api}/agent/enroll", json={
        "enrollment_secret": args.secret,
        "hostname": "DEMO-WORKSTATION",
        "user_email": args.email,
        "agent_version": "demo",
    }, timeout=20)
    if enroll.status_code != 200:
        print(f"Enrollment failed ({enroll.status_code}): {enroll.text}")
        print("Check --secret matches AGENT_ENROLLMENT_SECRET and that the user exists.")
        return 1
    token = enroll.json()["agent_token"]
    print(f"Enrolled demo device #{enroll.json()['device_id']}\n")

    # 2. Send each scenario.
    offhours = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).replace(hour=2)
    for s in SCENARIOS:
        event = {k: v for k, v in s["event"].items() if not k.startswith("_")}
        if s["event"].get("_offhours"):
            event["occurred_at"] = offhours.isoformat()
        r = requests.post(f"{api}/agent/events", json={"events": [event]},
                          headers={"Authorization": f"Bearer {token}"}, timeout=20)
        ok = r.status_code == 200
        print(f"{s['label']}")
        print(f"   expected: {s['expect']}")
        print(f"   sent: {'accepted' if ok else r.text}")

    # 3. Show what the system decided.
    admin = requests.post(f"{api}/auth/login",
                          data={"username": args.email, "password": args.admin_password},
                          timeout=20)
    if admin.status_code != 200:
        print("\nCould not log in as admin to display results; check the dashboard.")
        return 0
    hdr = {"Authorization": f"Bearer {admin.json()['access_token']}"}

    print("\n" + "=" * 70 + "\nDecisions recorded:\n")
    decisions = requests.get(f"{api}/decisions", headers=hdr, params={"limit": 10}, timeout=20).json()
    for d in reversed(decisions.get("items", [])[:len(SCENARIOS)]):
        print(f"   risk={d['risk_level']:<11} response={d['final_response']:<7} {d.get('reason','')[:60]}")

    alerts = requests.get(f"{api}/alerts", headers=hdr, params={"limit": 10}, timeout=20).json()
    print(f"\nAlerts raised: {alerts.get('total', 0)}")
    for a in alerts.get("items", [])[:5]:
        print(f"   [{a['severity']:<8}] {a['title']}")

    print("\nOpen the dashboard to see these on the Alerts, Incidents and Reports pages.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
