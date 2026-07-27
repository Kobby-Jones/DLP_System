"""Tests for the endpoint-agent API: enroll, heartbeat, event ingestion."""
from sqlalchemy import func, select

from app.models.behaviour import BehaviourEvent

ENROLL = {
    "enrollment_secret": "change_me",   # matches default AGENT_ENROLLMENT_SECRET in tests
    "hostname": "acct-ws-01",
    "user_email": "admin@dlpsystem.com",
    "os": "Linux",
    "os_version": "Ubuntu 24.04",
    "agent_version": "0.8.0",
}


def _enroll(client):
    r = client.post("/api/v1/agent/enroll", json=ENROLL)
    assert r.status_code == 200, r.text
    return r.json()


def test_enroll_requires_valid_secret(client):
    bad = {**ENROLL, "enrollment_secret": "wrong"}
    assert client.post("/api/v1/agent/enroll", json=bad).status_code == 401


def test_enroll_unknown_user(client):
    bad = {**ENROLL, "user_email": "ghost@dlpsystem.com"}
    assert client.post("/api/v1/agent/enroll", json=bad).status_code == 404


def test_enroll_heartbeat_and_ingest(client, db_session):
    enrolled = _enroll(client)
    token = enrolled["agent_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.post("/api/v1/agent/heartbeat", json={"agent_version": "0.8.1"}, headers=headers).status_code == 200

    before = db_session.scalar(select(func.count()).select_from(BehaviourEvent)) or 0
    batch = {
        "events": [
            {"action": "file_access", "channel": "local", "file_count": 1, "total_size_bytes": 2048,
             "sensitivity_score": 0.9, "recent_sensitive_count": 3, "file_name": "payroll_march.xlsx"},
            {"action": "usb_insert", "channel": "usb", "file_count": 50, "total_size_bytes": 500000000,
             "sensitivity_score": 0.95, "recent_sensitive_count": 20},
        ]
    }
    r = client.post("/api/v1/agent/events", json=batch, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["accepted"] == 2

    after = db_session.scalar(select(func.count()).select_from(BehaviourEvent)) or 0
    assert after == before + 2
    # Events are attributed to the enrolled device + its assigned user.
    ev = db_session.scalars(
        select(BehaviourEvent).where(BehaviourEvent.device_id == enrolled["device_id"]).order_by(BehaviourEvent.id)
    ).first()
    assert ev.user_id == enrolled["assigned_user_id"]
    assert ev.action.value == "file_access"


def test_ingest_requires_agent_token(client, admin_token):
    # A normal user access token is not an agent token.
    r = client.post(
        "/api/v1/agent/events",
        json={"events": []},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r.status_code == 401
