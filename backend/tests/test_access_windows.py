"""Administrator-defined access windows, and the user-removal fix.

The point of these rules: an administrator states when a person may handle
sensitive data, and anything outside that statement is acted on at once — no
behaviour model, no waiting for a particular time of day.
"""
import datetime as dt

from fastapi.testclient import TestClient

# A single sensitive file to a cloud folder. Normal volume, so the behaviour
# model alone would only LOG it — any escalation here comes from the window.
SENSITIVE_EVENT = {
    "action": "cloud_upload", "channel": "cloud", "file_count": 1,
    "total_size_bytes": 200_000, "sensitivity_score": 0.9,
    "recent_sensitive_count": 1, "file_name": "payroll_register_jul2026.csv",
}
BENIGN_EVENT = {**SENSITIVE_EVENT, "sensitivity_score": 0.0,
                "file_name": "meeting_notes_july.csv"}


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _make_user(client, admin_h, email, role_name="accountant", password="WinPass123!"):
    roles = client.get("/api/v1/roles", headers=admin_h).json()
    role = next(r for r in roles if r["name"] == role_name)
    r = client.post("/api/v1/users", json={
        "email": email, "full_name": email.split("@")[0], "password": password,
        "role_id": role["id"]}, headers=admin_h)
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _agent_for(client, email, hostname):
    r = client.post("/api/v1/agent/enroll", json={
        "enrollment_secret": "change_me", "hostname": hostname, "user_email": email})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['agent_token']}"}


def _window_excluding_now(**overrides) -> dict:
    """A window that deliberately does NOT contain the current moment, so the
    test is valid whenever it runs."""
    now = dt.datetime.now(dt.timezone.utc)
    start = (now.hour + 3) % 24 * 60
    end = (now.hour + 6) % 24 * 60
    if start >= end:                      # keep it a simple same-day window
        start, end = 1 * 60, 4 * 60
        if 60 <= now.hour * 60 + now.minute < 240:
            start, end = 13 * 60, 16 * 60
    payload = {"label": "Permitted hours", "days": [0, 1, 2, 3, 4, 5, 6],
               "start_minute": start, "end_minute": end,
               "outside_response": "block", "sensitive_only": True}
    payload.update(overrides)
    return payload


def _window_including_now(**overrides) -> dict:
    payload = {"label": "Round-the-clock", "days": [0, 1, 2, 3, 4, 5, 6],
               "start_minute": 0, "end_minute": 1440,
               "outside_response": "block", "sensitive_only": True}
    payload.update(overrides)
    return payload


# ----------------------------------------------------- window mechanics ------
def test_window_covers_handles_days_and_overnight():
    from app.models.access_window import AccessWindow

    office = AccessWindow(user_id=1, label="Office", days="0,1,2,3,4",
                          start_minute=8 * 60, end_minute=17 * 60)
    wednesday_10 = dt.datetime(2026, 7, 29, 10, 0)     # Wednesday
    wednesday_19 = dt.datetime(2026, 7, 29, 19, 0)
    saturday_10 = dt.datetime(2026, 8, 1, 10, 0)
    assert office.covers(wednesday_10)
    assert not office.covers(wednesday_19)             # after hours
    assert not office.covers(saturday_10)              # not a listed day
    assert office.describe() == "Mon-Fri 08:00-17:00"

    night = AccessWindow(user_id=1, label="Night shift", days="4",  # starts Friday
                         start_minute=22 * 60, end_minute=6 * 60)
    assert night.covers(dt.datetime(2026, 7, 31, 23, 30))   # Friday 23:30
    assert night.covers(dt.datetime(2026, 8, 1, 5, 0))      # Saturday 05:00
    assert not night.covers(dt.datetime(2026, 8, 1, 7, 0))  # Saturday 07:00


# ------------------------------------------------- instant enforcement -------
def test_outside_window_blocks_a_single_file_immediately(client: TestClient, admin_token: str):
    admin_h = _auth(admin_token)
    email = "window-kofi@dlpsystem.com"
    uid = _make_user(client, admin_h, email)
    agent_h = _agent_for(client, email, "ws-window-kofi")

    # No windows yet: unrestricted, so normal handling is only logged.
    r = client.post("/api/v1/agent/events", json={"events": [SENSITIVE_EVENT]}, headers=agent_h)
    assert r.json()["decisions"][0]["response"] == "log"

    # Admin says: this person may only work at hours that exclude right now.
    payload = {**_window_excluding_now(), "user_id": uid}
    created = client.post("/api/v1/access-windows", json=payload, headers=admin_h)
    assert created.status_code == 201, created.text
    assert created.json()["currently_inside"] is False

    # Same event, same second — now blocked, with a human-readable reason.
    d = client.post("/api/v1/agent/events", json={"events": [SENSITIVE_EVENT]},
                    headers=agent_h).json()["decisions"][0]
    assert d["response"] == "block"
    assert "not permitted" in d["reason"]

    # Non-sensitive work is unaffected (sensitive_only rules).
    d = client.post("/api/v1/agent/events", json={"events": [BENIGN_EVENT]},
                    headers=agent_h).json()["decisions"][0]
    assert d["response"] == "allow"

    # The live check endpoint agrees, for the dashboard indicator.
    check = client.get(f"/api/v1/access-windows/check/{uid}", headers=admin_h).json()
    assert check["allowed_now"] is False
    assert check["outside_response"] == "block"

    # Disabling the rule restores normal handling at once.
    wid = created.json()["id"]
    assert client.patch(f"/api/v1/access-windows/{wid}", json={"is_active": False},
                        headers=admin_h).status_code == 200
    d = client.post("/api/v1/agent/events", json={"events": [SENSITIVE_EVENT]},
                    headers=agent_h).json()["decisions"][0]
    assert d["response"] == "log"


def test_inside_window_is_untouched_and_warn_is_configurable(client: TestClient, admin_token: str):
    admin_h = _auth(admin_token)
    email = "window-ama@dlpsystem.com"
    uid = _make_user(client, admin_h, email)
    agent_h = _agent_for(client, email, "ws-window-ama")

    inside = client.post("/api/v1/access-windows",
                         json={**_window_including_now(), "user_id": uid}, headers=admin_h)
    assert inside.status_code == 201
    assert inside.json()["currently_inside"] is True
    d = client.post("/api/v1/agent/events", json={"events": [SENSITIVE_EVENT]},
                    headers=agent_h).json()["decisions"][0]
    assert d["response"] == "log"          # permitted hours: nothing changes

    # Replace it with a warn-outside rule: the admin picks the severity.
    client.delete(f"/api/v1/access-windows/{inside.json()['id']}", headers=admin_h)
    client.post("/api/v1/access-windows",
                json={**_window_excluding_now(outside_response="warn"), "user_id": uid},
                headers=admin_h)
    d = client.post("/api/v1/agent/events", json={"events": [SENSITIVE_EVENT]},
                    headers=agent_h).json()["decisions"][0]
    assert d["response"] == "warn"


def test_window_never_downgrades_and_authorization_still_wins(client: TestClient, admin_token: str):
    admin_h = _auth(admin_token)
    email = "window-esi@dlpsystem.com"
    uid = _make_user(client, admin_h, email)
    agent_h = _agent_for(client, email, "ws-window-esi")

    # A "warn outside" rule must not soften a block the policy already decided.
    client.post("/api/v1/access-windows",
                json={**_window_excluding_now(outside_response="warn"), "user_id": uid},
                headers=admin_h)
    policies = client.get("/api/v1/policies", headers=admin_h).json()
    deterministic = next(p for p in policies
                         if p["name"].startswith("Block sensitive data on exfiltration"))
    client.patch(f"/api/v1/policies/{deterministic['id']}", json={"is_active": True},
                 headers=admin_h)
    d = client.post("/api/v1/agent/events", json={"events": [SENSITIVE_EVENT]},
                    headers=agent_h).json()["decisions"][0]
    assert d["response"] == "block"        # escalate-only: warn did not win

    # A supervisor's authorization still overrides everything.
    expires = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=4)).isoformat()
    grant = client.post("/api/v1/authorizations", headers=admin_h, json={
        "user_email": email, "reason": "Approved out-of-hours audit transfer",
        "expires_at": expires})
    assert grant.status_code == 201, grant.text
    d = client.post("/api/v1/agent/events", json={"events": [SENSITIVE_EVENT]},
                    headers=agent_h).json()["decisions"][0]
    assert d["response"] == "log"
    client.patch(f"/api/v1/policies/{deterministic['id']}", json={"is_active": False},
                 headers=admin_h)


def test_windows_require_valid_input(client: TestClient, admin_token: str):
    admin_h = _auth(admin_token)
    uid = _make_user(client, admin_h, "window-bad@dlpsystem.com")
    base = {"user_id": uid, "label": "Bad", "start_minute": 480, "end_minute": 1020}
    # No days selected.
    assert client.post("/api/v1/access-windows", json={**base, "days": []},
                       headers=admin_h).status_code == 422
    # Identical start and end.
    assert client.post("/api/v1/access-windows",
                       json={**base, "days": [0], "end_minute": 480},
                       headers=admin_h).status_code == 422
    # "allow" is not a meaningful outside-hours response.
    assert client.post("/api/v1/access-windows",
                       json={**base, "days": [0], "outside_response": "allow"},
                       headers=admin_h).status_code == 422
    # Unknown user.
    assert client.post("/api/v1/access-windows",
                       json={**base, "user_id": 99999, "days": [0]},
                       headers=admin_h).status_code == 404


# --------------------------------------------------- user removal fix --------
def test_deleting_a_user_without_history_removes_it(client: TestClient, admin_token: str):
    admin_h = _auth(admin_token)
    uid = _make_user(client, admin_h, "delete-fresh@dlpsystem.com")
    r = client.delete(f"/api/v1/users/{uid}", headers=admin_h)
    assert r.status_code == 200, r.text
    assert r.json()["outcome"] == "deleted"
    assert client.get(f"/api/v1/users/{uid}", headers=admin_h).status_code == 404


def test_deleting_a_user_with_history_deactivates_instead_of_failing(
    client: TestClient, admin_token: str
):
    """This is the bug fix: a user with a device/events used to raise a
    database error. Now the account is disabled and the audit trail survives."""
    admin_h = _auth(admin_token)
    email = "delete-busy@dlpsystem.com"
    uid = _make_user(client, admin_h, email)
    agent_h = _agent_for(client, email, "ws-delete-busy")
    client.post("/api/v1/agent/events", json={"events": [SENSITIVE_EVENT]}, headers=agent_h)

    r = client.delete(f"/api/v1/users/{uid}", headers=admin_h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["outcome"] == "deactivated"
    assert body["linked_records"]                 # names what is holding it
    assert "audit trail" in body["detail"]

    # Still listed, but disabled and unable to sign in.
    user = client.get(f"/api/v1/users/{uid}", headers=admin_h).json()
    assert user["is_active"] is False
    login = client.post("/api/v1/auth/login",
                        data={"username": email, "password": "WinPass123!"})
    assert login.status_code == 401

    # And it can be brought back.
    r = client.post(f"/api/v1/users/{uid}/reactivate", headers=admin_h)
    assert r.status_code == 200 and r.json()["is_active"] is True
    assert client.post("/api/v1/auth/login",
                       data={"username": email, "password": "WinPass123!"}).status_code == 200


def test_admin_cannot_delete_own_account(client: TestClient, admin_token: str):
    admin_h = _auth(admin_token)
    users = client.get("/api/v1/users", headers=admin_h).json()
    rows = users["items"] if isinstance(users, dict) else users
    me = next(u for u in rows if u["email"] == "admin@dlpsystem.com")
    assert client.delete(f"/api/v1/users/{me['id']}", headers=admin_h).status_code == 400
