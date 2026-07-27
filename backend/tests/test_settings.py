"""Tests for the settings API (Settings page backend)."""
from fastapi.testclient import TestClient


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_settings_require_auth(client: TestClient):
    assert client.get("/api/v1/settings").status_code == 401


def test_list_settings_returns_full_catalogue_with_defaults(client: TestClient, admin_token: str):
    r = client.get("/api/v1/settings", headers=_auth(admin_token))
    assert r.status_code == 200, r.text
    items = r.json()
    keys = {s["key"] for s in items}
    assert {"organisation.name", "retention.audit_log_days", "agent.enforcement_enabled"} <= keys
    org = next(s for s in items if s["key"] == "organisation.name")
    assert org["is_default"] is True
    assert org["value"] == org["default"]


def test_update_reset_roundtrip(client: TestClient, admin_token: str):
    h = _auth(admin_token)
    r = client.put("/api/v1/settings/organisation.name", json={"value": "Tarkwa Ledger Ltd"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["value"] == "Tarkwa Ledger Ltd"
    assert r.json()["is_default"] is False

    # Persisted: the list now shows the override.
    listed = client.get("/api/v1/settings", headers=h).json()
    org = next(s for s in listed if s["key"] == "organisation.name")
    assert org["value"] == "Tarkwa Ledger Ltd"

    # Reset reverts to the default.
    r = client.delete("/api/v1/settings/organisation.name", headers=h)
    assert r.status_code == 200
    assert r.json()["is_default"] is True


def test_update_validates_type_and_key(client: TestClient, admin_token: str):
    h = _auth(admin_token)
    # Integer setting rejects a string.
    assert (
        client.put("/api/v1/settings/retention.audit_log_days", json={"value": "soon"}, headers=h).status_code
        == 422
    )
    # Boolean setting rejects an integer.
    assert (
        client.put("/api/v1/settings/alerts.incident_grouping", json={"value": 1}, headers=h).status_code
        == 422
    )
    # Unknown keys are rejected, not silently created.
    assert client.put("/api/v1/settings/nope.nope", json={"value": "x"}, headers=h).status_code == 404


def test_write_requires_admin(client: TestClient, admin_token: str):
    # Create a supervisor, who may read but not write.
    h = _auth(admin_token)
    roles = client.get("/api/v1/roles", headers=h).json()
    supervisor_role = next(r for r in roles if r["name"] == "supervisor")
    email = "settings-supervisor@dlpsystem.com"
    client.post(
        "/api/v1/users",
        json={
            "email": email,
            "full_name": "Settings Supervisor",
            "password": "SuperPass123!",
            "role_id": supervisor_role["id"],
        },
        headers=h,
    )
    login = client.post("/api/v1/auth/login", data={"username": email, "password": "SuperPass123!"})
    sup = _auth(login.json()["access_token"])
    assert client.get("/api/v1/settings", headers=sup).status_code == 200
    assert (
        client.put("/api/v1/settings/organisation.name", json={"value": "X Ltd"}, headers=sup).status_code
        == 403
    )
