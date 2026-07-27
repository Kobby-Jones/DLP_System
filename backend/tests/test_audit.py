"""Audit-log query + immutability + RBAC tests."""


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def _role_id(client, token, name):
    roles = client.get("/api/v1/roles", headers=_h(token)).json()
    return next(r["id"] for r in roles if r["name"] == name)


def _make_user(client, admin_token, email, role):
    rid = _role_id(client, admin_token, role)
    client.post("/api/v1/users", headers=_h(admin_token),
                json={"email": email, "full_name": email, "password": "Passw0rd!", "role_id": rid})
    return client.post("/api/v1/auth/login", data={"username": email, "password": "Passw0rd!"}).json()["access_token"]


def test_actions_are_logged_and_queryable(client, admin_token):
    # The admin_token fixture already logged in -> an auth.login entry exists.
    logs = client.get("/api/v1/audit-logs", headers=_h(admin_token)).json()
    assert logs["total"] >= 1
    logins = client.get("/api/v1/audit-logs", headers=_h(admin_token), params={"action": "auth.login"}).json()
    assert logins["total"] >= 1
    assert all(item["action"] == "auth.login" for item in logins["items"])


def test_user_creation_is_audited(client, admin_token):
    _make_user(client, admin_token, "audituser@dlpsystem.com", "staff")
    created = client.get("/api/v1/audit-logs", headers=_h(admin_token),
                         params={"action": "user.create", "entity_type": "user"}).json()
    assert created["total"] >= 1
    # metadata is exposed under the "metadata" key
    sample = client.get("/api/v1/audit-logs", headers=_h(admin_token)).json()["items"][0]
    assert "metadata" in sample


def test_agent_ingestion_is_audited(client, admin_token):
    enroll = client.post("/api/v1/agent/enroll", json={
        "enrollment_secret": "change_me", "hostname": "ws-audit",
        "user_email": "admin@dlpsystem.com", "agent_version": "0.11.0"}).json()
    client.post("/api/v1/agent/events", headers=_h(enroll["agent_token"]),
                json={"events": [{"action": "file_access", "channel": "local", "sensitivity_score": 0.0}]})
    logs = client.get("/api/v1/audit-logs", headers=_h(admin_token), params={"action": "agent.events"}).json()
    assert logs["total"] >= 1
    assert logs["items"][0]["actor_type"] == "agent"


def test_audit_log_is_append_only(client, admin_token):
    # No mutation routes exist -> DELETE/PATCH are not allowed.
    assert client.delete("/api/v1/audit-logs/1", headers=_h(admin_token)).status_code == 405
    assert client.patch("/api/v1/audit-logs/1", headers=_h(admin_token), json={}).status_code == 405


def test_auditor_can_read_staff_cannot(client, admin_token):
    auditor = _make_user(client, admin_token, "theauditor@dlpsystem.com", "auditor")
    staff = _make_user(client, admin_token, "thestaff@dlpsystem.com", "staff")
    assert client.get("/api/v1/audit-logs", headers=_h(auditor)).status_code == 200
    assert client.get("/api/v1/audit-logs", headers=_h(staff)).status_code == 403
