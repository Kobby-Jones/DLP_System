"""Authorizations: grant rules, RBAC, and the block→log downgrade in the
decision pipeline (authorization changes the response, never the visibility)."""
import datetime as dt

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.alert import Alert
from app.models.behaviour import Decision


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _in(hours: float) -> str:
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=hours)).isoformat()


def _make_user(client, admin_h, email, role_name, password="StaffPass123!"):
    roles = client.get("/api/v1/roles", headers=admin_h).json()
    role = next(r for r in roles if r["name"] == role_name)
    client.post(
        "/api/v1/users",
        json={"email": email, "full_name": email.split("@")[0], "password": password,
              "role_id": role["id"]},
        headers=admin_h,
    )
    login = client.post("/api/v1/auth/login", data={"username": email, "password": password})
    return login.json()["access_token"]


def _enroll_agent(client, user_email, hostname):
    r = client.post("/api/v1/agent/enroll", json={
        "enrollment_secret": "change_me", "hostname": hostname, "user_email": user_email,
    })
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['agent_token']}"}


HOSTILE_EVENT = {
    "action": "cloud_upload", "channel": "cloud", "file_count": 45,
    "total_size_bytes": 450_000_000, "sensitivity_score": 0.95,
    "recent_sensitive_count": 30, "file_name": "payroll_export.xlsx (+44 more)",
}


# ------------------------------------------------------------------- rules ---
def test_grant_requires_supervisor_and_forbids_self(client: TestClient, admin_token: str):
    admin_h = _auth(admin_token)
    staff_token = _make_user(client, admin_h, "auth-staff@dlpsystem.com", "staff")

    # Staff cannot grant at all.
    r = client.post("/api/v1/authorizations", headers=_auth(staff_token), json={
        "user_email": "admin@dlpsystem.com", "reason": "test grant", "expires_at": _in(4),
    })
    assert r.status_code == 403

    # The two-person rule: even an admin cannot authorize themselves.
    r = client.post("/api/v1/authorizations", headers=admin_h, json={
        "user_email": "admin@dlpsystem.com", "reason": "authorize myself", "expires_at": _in(4),
    })
    assert r.status_code == 422
    assert "your own" in r.json()["detail"]


def test_grant_validation(client: TestClient, admin_token: str):
    admin_h = _auth(admin_token)
    _make_user(client, admin_h, "auth-val@dlpsystem.com", "staff")
    base = {"user_email": "auth-val@dlpsystem.com", "reason": "year-end audit handover"}

    # Expiry is mandatory and must be in the future.
    assert client.post("/api/v1/authorizations", headers=admin_h,
                       json={**base, "expires_at": _in(-1)}).status_code == 422
    # 30-day cap: no open-ended exemptions.
    assert client.post("/api/v1/authorizations", headers=admin_h,
                       json={**base, "expires_at": _in(24 * 45)}).status_code == 422
    # Unknown beneficiary.
    assert client.post("/api/v1/authorizations", headers=admin_h,
                       json={"user_email": "ghost@dlpsystem.com", "reason": "x" * 10,
                             "expires_at": _in(4)}).status_code == 404
    # A valid grant works and reports active status.
    r = client.post("/api/v1/authorizations", headers=admin_h,
                    json={**base, "expires_at": _in(4), "action": "cloud_upload"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "active"
    assert body["user_email"] == "auth-val@dlpsystem.com"
    assert body["granted_by_email"] == "admin@dlpsystem.com"


# -------------------------------------------------- pipeline integration -----
def test_authorized_block_downgrades_to_log_and_raises_no_alert(
    client: TestClient, admin_token: str, db_session
):
    admin_h = _auth(admin_token)
    email = "auth-ama@dlpsystem.com"
    _make_user(client, admin_h, email, "accountant")
    agent_h = _enroll_agent(client, email, "ws-ama")

    # 1) Without authorization the hostile burst is blocked and alerts.
    r = client.post("/api/v1/agent/events", json={"events": [HOSTILE_EVENT]}, headers=agent_h)
    d0 = r.json()["decisions"][0]
    assert d0["response"] == "block"

    # 2) Supervisor grants a scoped, time-boxed exemption.
    grant = client.post("/api/v1/authorizations", headers=admin_h, json={
        "user_email": email,
        "reason": "Year-end handover to external auditors",
        "expires_at": _in(8),
        "action": "cloud_upload",
        "channel": "cloud",
    }).json()

    # 3) The same activity now proceeds as LOG — visible, attributable, unblocked.
    r = client.post("/api/v1/agent/events", json={"events": [HOSTILE_EVENT]}, headers=agent_h)
    d1 = r.json()["decisions"][0]
    assert d1["response"] == "log"
    assert f"authorization #{grant['id']}" in d1["reason"]

    decision = db_session.scalars(select(Decision).order_by(Decision.id.desc())).first()
    assert decision.authorization_id == grant["id"]
    assert decision.final_response.value == "log"
    # No alert for the authorized event (log is silent in the alert engine).
    assert db_session.scalar(
        select(Alert).where(Alert.decision_id == decision.id)
    ) is None

    # 4) A different action is NOT covered by the scoped grant.
    usb_event = {**HOSTILE_EVENT, "action": "file_copy", "channel": "usb"}
    r = client.post("/api/v1/agent/events", json={"events": [usb_event]}, headers=agent_h)
    assert r.json()["decisions"][0]["response"] == "block"

    # 5) Revocation restores the block immediately.
    client.post(f"/api/v1/authorizations/{grant['id']}/revoke", headers=admin_h)
    r = client.post("/api/v1/agent/events", json={"events": [HOSTILE_EVENT]}, headers=agent_h)
    assert r.json()["decisions"][0]["response"] == "block"


def test_expired_grant_no_longer_downgrades(client: TestClient, admin_token: str, db_session):
    admin_h = _auth(admin_token)
    email = "auth-kofi@dlpsystem.com"
    _make_user(client, admin_h, email, "accountant")
    agent_h = _enroll_agent(client, email, "ws-kofi")

    grant = client.post("/api/v1/authorizations", headers=admin_h, json={
        "user_email": email, "reason": "short migration window", "expires_at": _in(2),
    }).json()
    # Force-expire it in the DB (can't wait two hours in a test).
    from app.models.authorization import Authorization
    row = db_session.get(Authorization, grant["id"])
    row.expires_at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)
    db_session.add(row)
    db_session.commit()

    r = client.post("/api/v1/agent/events", json={"events": [HOSTILE_EVENT]}, headers=agent_h)
    assert r.json()["decisions"][0]["response"] == "block"

    listed = client.get("/api/v1/authorizations", headers=admin_h).json()
    assert next(g for g in listed if g["id"] == grant["id"])["status"] == "expired"
