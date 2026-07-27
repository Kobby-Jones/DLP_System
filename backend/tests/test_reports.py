"""Reports: dashboard stats, summary, live events, CSV export."""


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def _seed_activity(client):
    enroll = client.post("/api/v1/agent/enroll", json={
        "enrollment_secret": "change_me", "hostname": "ws-report",
        "user_email": "admin@dlpsystem.com", "agent_version": "0.12.0"}).json()
    client.post("/api/v1/agent/events", headers=_h(enroll["agent_token"]), json={"events": [
        {"action": "file_access", "channel": "local", "sensitivity_score": 0.0},
        {"action": "usb_insert", "channel": "usb", "file_count": 120, "total_size_bytes": 800000000,
         "sensitivity_score": 0.97, "recent_sensitive_count": 30},
    ]})


def test_dashboard_stats(client, admin_token):
    _seed_activity(client)
    stats = client.get("/api/v1/dashboard/stats", headers=_h(admin_token)).json()
    for key in ["events_total", "decisions_total", "decisions_by_response", "alerts_by_severity",
                "risk_by_level", "users_total"]:
        assert key in stats
    assert stats["events_total"] >= 2
    assert stats["decisions_total"] >= 2
    assert isinstance(stats["decisions_by_response"], dict)


def test_report_summary(client, admin_token):
    _seed_activity(client)
    summary = client.get("/api/v1/reports/summary", headers=_h(admin_token), params={"days": 30}).json()
    assert "events_per_day" in summary and isinstance(summary["events_per_day"], list)
    assert "decisions_by_response" in summary
    assert "classification_by_class" in summary


def test_live_events(client, admin_token):
    _seed_activity(client)
    feed = client.get("/api/v1/dashboard/live-events", headers=_h(admin_token)).json()
    assert isinstance(feed, list) and len(feed) >= 2
    assert {"id", "action", "response", "risk_level"} <= set(feed[0].keys())


def test_csv_export(client, admin_token):
    _seed_activity(client)
    r = client.get("/api/v1/reports/export", headers=_h(admin_token), params={"dataset": "decisions"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    body = r.text.splitlines()
    assert body[0].startswith("id,behaviour_event_id")
    assert len(body) >= 2  # header + at least one row


def test_reports_rbac(client, admin_token):
    # create a staff user; they must not see reports
    roles = client.get("/api/v1/roles", headers=_h(admin_token)).json()
    staff_id = next(r["id"] for r in roles if r["name"] == "staff")
    client.post("/api/v1/users", headers=_h(admin_token), json={
        "email": "reportstaff@dlpsystem.com", "full_name": "Rep Staff",
        "password": "Passw0rd!", "role_id": staff_id})
    token = client.post("/api/v1/auth/login", data={
        "username": "reportstaff@dlpsystem.com", "password": "Passw0rd!"}).json()["access_token"]
    assert client.get("/api/v1/dashboard/stats", headers=_h(token)).status_code == 403
