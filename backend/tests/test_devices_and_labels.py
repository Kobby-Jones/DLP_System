"""Devices tab, plus the "stop showing raw ids" work across alerts, incidents
and audit logs.
"""
import datetime as dt


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def _enroll(client, hostname, agent_version="0.9.0"):
    return client.post("/api/v1/agent/enroll", json={
        "enrollment_secret": "change_me", "hostname": hostname,
        "user_email": "admin@dlpsystem.com", "os": "Windows", "os_version": "11",
        "agent_version": agent_version, "mac_address": "00:11:22:33:44:55",
    }).json()


# ------------------------------------------------------------------ devices --
def test_devices_lists_enrolled_agents_with_owner_and_join_time(client, admin_token):
    _enroll(client, "acct-ws-77")
    page = client.get("/api/v1/devices", headers=_h(admin_token)).json()

    device = next(d for d in page["items"] if d["hostname"] == "acct-ws-77")
    assert device["assigned_user_name"] == "System Administrator" or device["assigned_user_name"]
    assert device["assigned_user_id"] is not None
    assert device["enrolled_at"]                      # the joining time
    dt.datetime.fromisoformat(device["enrolled_at"])  # parseable
    assert device["status"] == "enrolled"
    assert device["agent_version"] == "0.9.0"
    assert device["os"] == "Windows"


def test_device_is_online_only_while_it_keeps_reporting(client, admin_token):
    """A device whose agent was killed can never mark itself offline, so
    liveness is derived from the last heartbeat rather than stored."""
    enroll = _enroll(client, "acct-ws-78")
    fresh = client.get("/api/v1/devices", headers=_h(admin_token)).json()
    device = next(d for d in fresh["items"] if d["hostname"] == "acct-ws-78")
    assert device["is_online"] is True
    assert device["last_seen_label"] == "just now"

    # Age the last heartbeat past the offline threshold.
    from app.models.device import Device
    from tests.conftest import _TestSession

    with _TestSession() as db:
        row = db.get(Device, enroll["device_id"])
        row.last_seen_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)
        db.add(row)
        db.commit()

    stale = client.get("/api/v1/devices", headers=_h(admin_token)).json()
    device = next(d for d in stale["items"] if d["hostname"] == "acct-ws-78")
    assert device["is_online"] is False
    assert "hour" in device["last_seen_label"]


def test_devices_can_be_searched_and_filtered(client, admin_token):
    _enroll(client, "finance-laptop-01")
    hits = client.get(
        "/api/v1/devices", headers=_h(admin_token), params={"search": "finance-laptop"}
    ).json()
    assert hits["total"] >= 1
    assert all("finance-laptop" in d["hostname"] for d in hits["items"])

    none = client.get(
        "/api/v1/devices", headers=_h(admin_token), params={"status": "revoked"}
    ).json()
    assert all(d["status"] == "revoked" for d in none["items"])


def test_device_date_filter_uses_enrollment_time(client, admin_token):
    _enroll(client, "acct-ws-79")
    today = client.get(
        "/api/v1/devices", headers=_h(admin_token), params={"period": "today"}
    ).json()
    assert any(d["hostname"] == "acct-ws-79" for d in today["items"])

    yesterday = client.get(
        "/api/v1/devices", headers=_h(admin_token), params={"period": "yesterday"}
    ).json()
    assert not any(d["hostname"] == "acct-ws-79" for d in yesterday["items"])


def test_revoking_a_device_keeps_its_history(client, admin_token):
    enroll = _enroll(client, "acct-ws-80")
    client.post("/api/v1/agent/events", headers=_h(enroll["agent_token"]), json={"events": [
        {"action": "file_copy", "channel": "usb", "file_name": "ledger.xlsx"},
    ]})

    revoked = client.patch(
        f"/api/v1/devices/{enroll['device_id']}", headers=_h(admin_token),
        json={"status": "revoked"},
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked"
    assert revoked.json()["is_online"] is False

    detail = client.get(
        f"/api/v1/devices/{enroll['device_id']}", headers=_h(admin_token)
    ).json()
    assert detail["events_reported"] >= 1   # history intact


def test_devices_require_a_privileged_role(client, admin_token):
    roles = client.get("/api/v1/roles", headers=_h(admin_token)).json()
    staff_id = next(r["id"] for r in roles if r["name"] == "staff")
    client.post("/api/v1/users", headers=_h(admin_token), json={
        "email": "devicestaff@dlpsystem.com", "full_name": "Device Staff",
        "password": "StaffPass123!", "role_id": staff_id,
    })
    token = client.post("/api/v1/auth/login", data={
        "username": "devicestaff@dlpsystem.com", "password": "StaffPass123!",
    }).json()["access_token"]

    assert client.get("/api/v1/devices", headers=_h(token)).status_code == 403


# --------------------------------------------------- human-readable labels --
def test_incident_titles_name_the_person_not_their_id(client, admin_token):
    """The reported bug: incidents read "Data-loss risk for user #2"."""
    # conftest shares one database across the whole suite, so a priority-1
    # policy left behind here would outrank the seeded set and change what
    # every later test sees. Create it, use it, remove it.
    policy = client.post("/api/v1/policies", headers=_h(admin_token), json={
        "name": "Block sensitive USB for label test", "priority": 1,
        "conditions": {"sensitivity": ["sensitive"], "destination": ["usb"]},
        "response": "block", "is_active": True,
    }).json()
    try:
        enroll = _enroll(client, "acct-ws-labels")
        client.post("/api/v1/agent/events", headers=_h(enroll["agent_token"]), json={"events": [
            {"action": "file_copy", "channel": "usb", "sensitivity_score": 0.95,
             "file_name": "payroll_march.xlsx"},
        ]})
    finally:
        client.delete(f"/api/v1/policies/{policy['id']}", headers=_h(admin_token))

    incidents = client.get("/api/v1/incidents", headers=_h(admin_token)).json()
    assert incidents["items"], "expected an incident to be opened"
    incident = incidents["items"][0]
    assert "#" not in incident["title"]
    assert incident["subject_user_name"]
    assert incident["subject_user_name"] in incident["title"]
    assert incident["alert_count"] >= 1


def test_alerts_carry_incident_title_and_user_name(client, admin_token):
    alerts = client.get("/api/v1/alerts", headers=_h(admin_token)).json()
    assert alerts["items"], "expected alerts from the previous scenario"
    linked = [a for a in alerts["items"] if a["incident_id"]]
    assert linked, "expected at least one alert grouped into an incident"
    alert = linked[0]
    assert alert["incident_title"] and "#" not in alert["incident_title"]
    assert alert["user_name"]
    assert alert["device_hostname"]
    assert alert["action"] and alert["channel"]


def test_audit_entity_shows_the_name_not_the_id(client, admin_token):
    """The reported bug: audit Entity read "device #1" / "user #2"."""
    enroll = _enroll(client, "audit-label-ws")
    logs = client.get(
        "/api/v1/audit-logs", headers=_h(admin_token),
        params={"entity_type": "device"},
    ).json()

    entry = next(
        e for e in logs["items"]
        if e["entity_id"] == enroll["device_id"] and e["action"] == "agent.enroll"
    )
    assert entry["entity_label"] == "audit-label-ws"
    assert entry["actor_label"] == "DLP Agent"   # non-human actor, named as such


def test_audit_actor_shows_the_users_name(client, admin_token):
    client.get("/api/v1/users", headers=_h(admin_token))
    logs = client.get(
        "/api/v1/audit-logs", headers=_h(admin_token), params={"action": "auth.login"}
    ).json()
    if logs["items"]:
        assert logs["items"][0]["actor_label"]
        assert "#" not in logs["items"][0]["actor_label"]


def test_deleted_entities_still_show_something_useful(client, admin_token):
    """An audit trail that silently drops a reference is worse than one that
    admits the target is gone."""
    from app.services import labels

    assert labels.fallback("device", 999) == "device #999"
    assert labels.fallback(None, None) is None


# ---------------------------------------------------------- date filtering --
def test_alerts_and_incidents_accept_a_date_filter(client, admin_token):
    for path in ("/api/v1/alerts", "/api/v1/incidents", "/api/v1/audit-logs"):
        today = client.get(path, headers=_h(admin_token), params={"period": "today"})
        assert today.status_code == 200
        old = client.get(path, headers=_h(admin_token), params={"period": "yesterday"})
        assert old.status_code == 200
        assert old.json()["total"] <= today.json()["total"] or old.json()["total"] == 0


def test_report_summary_buckets_by_day_week_and_month(client, admin_token):
    for granularity in ("day", "week", "month"):
        summary = client.get(
            "/api/v1/reports/summary", headers=_h(admin_token),
            params={"period": "this_year", "granularity": granularity},
        ).json()
        assert summary["granularity"] == granularity
        assert summary["range_label"]
        for point in summary["events_per_day"]:
            assert point["label"] and point["date"] and point["count"] >= 0

    monthly = client.get(
        "/api/v1/reports/summary", headers=_h(admin_token),
        params={"period": "this_year", "granularity": "month"},
    ).json()
    daily = client.get(
        "/api/v1/reports/summary", headers=_h(admin_token),
        params={"period": "this_year", "granularity": "day"},
    ).json()
    # Same events, fewer buckets when grouped more coarsely.
    assert sum(p["count"] for p in monthly["events_per_day"]) == \
        sum(p["count"] for p in daily["events_per_day"])
    assert len(monthly["events_per_day"]) <= len(daily["events_per_day"])


def test_csv_export_honours_the_date_filter_and_resolves_names(client, admin_token):
    body = client.get(
        "/api/v1/reports/export", headers=_h(admin_token),
        params={"dataset": "audit", "period": "this_year"},
    )
    assert body.status_code == 200
    header = body.text.splitlines()[0]
    assert "entity" in header and "actor" in header

    empty = client.get(
        "/api/v1/reports/export", headers=_h(admin_token),
        params={"dataset": "audit", "period": "yesterday"},
    )
    assert empty.status_code == 200
    assert len(empty.text.strip().splitlines()) == 1  # header only
