"""Alert engine + alert/incident endpoint tests."""
from app.models.enums import AlertSeverity, ResponseAction
from app.services.alert_engine import severity_for


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def test_severity_mapping():
    assert severity_for(ResponseAction.BLOCK) == AlertSeverity.CRITICAL
    assert severity_for(ResponseAction.ALERT) == AlertSeverity.HIGH
    assert severity_for(ResponseAction.WARN) == AlertSeverity.MEDIUM
    assert severity_for(ResponseAction.ALLOW) is None
    assert severity_for(ResponseAction.LOG) is None


def _enroll(client):
    return client.post(
        "/api/v1/agent/enroll",
        json={"enrollment_secret": "change_me", "hostname": "ws-alert",
              "user_email": "admin@dlpsystem.com", "agent_version": "0.10.0"},
    ).json()


def test_ingest_raises_alert_and_incident(client, admin_token):
    headers = _h(_enroll(client)["agent_token"])
    before = client.get("/api/v1/alerts", headers=_h(admin_token)).json()["total"]

    batch = {"events": [
        {"action": "file_access", "channel": "local", "file_count": 1, "total_size_bytes": 500,
         "sensitivity_score": 0.0, "recent_sensitive_count": 0},          # allow -> no alert
        {"action": "usb_insert", "channel": "usb", "file_count": 150, "total_size_bytes": 900000000,
         "sensitivity_score": 0.98, "recent_sensitive_count": 40},        # block/alert -> alert + incident
    ]}
    client.post("/api/v1/agent/events", json=batch, headers=headers)

    alerts = client.get("/api/v1/alerts", headers=_h(admin_token)).json()
    assert alerts["total"] == before + 1        # exactly one alert from the extreme event
    top = alerts["items"][0]
    assert top["severity"] in ("high", "critical")
    assert top["status"] == "open"

    # A grouping incident exists and references the alert.
    incidents = client.get("/api/v1/incidents", headers=_h(admin_token)).json()
    assert incidents["total"] >= 1
    inc = client.get(f"/api/v1/incidents/{incidents['items'][0]['id']}", headers=_h(admin_token)).json()
    assert any(a["id"] == top["id"] for a in inc["alerts"])


def test_acknowledge_alert(client, admin_token):
    headers = _h(_enroll(client)["agent_token"])
    client.post("/api/v1/agent/events", json={"events": [
        {"action": "usb_insert", "channel": "usb", "file_count": 200, "total_size_bytes": 950000000,
         "sensitivity_score": 0.99, "recent_sensitive_count": 50},
    ]}, headers=headers)
    alert_id = client.get("/api/v1/alerts", headers=_h(admin_token)).json()["items"][0]["id"]

    r = client.patch(f"/api/v1/alerts/{alert_id}", headers=_h(admin_token), json={"status": "acknowledged"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "acknowledged"
    assert body["assigned_to"] is not None       # auto-assigned to the acting supervisor


def test_alerts_filter_by_status(client, admin_token):
    open_alerts = client.get("/api/v1/alerts", headers=_h(admin_token), params={"status": "open"}).json()
    assert all(a["status"] == "open" for a in open_alerts["items"])
