"""The event-ingestion response echoes per-event decisions so the agent can
enforce (quarantine + desktop notification) on the workstation."""
from fastapi.testclient import TestClient

ENROLL = {
    "enrollment_secret": "change_me",
    "hostname": "acct-ws-enf",
    "user_email": "admin@dlpsystem.com",
    "agent_version": "0.9.0",
}


def _agent_headers(client: TestClient) -> dict:
    r = client.post("/api/v1/agent/enroll", json=ENROLL)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['agent_token']}"}


def test_ingest_returns_indexed_decisions(client: TestClient):
    headers = _agent_headers(client)
    batch = {
        "events": [
            # Benign: non-sensitive local access -> should not be blocked.
            {"action": "file_access", "channel": "local", "file_count": 1,
             "total_size_bytes": 1024, "sensitivity_score": 0.0,
             "file_name": "meeting_notes.xlsx"},
            # Hostile: large sensitive USB exfiltration burst.
            {"action": "file_copy", "channel": "usb", "file_count": 60,
             "total_size_bytes": 600_000_000, "sensitivity_score": 0.95,
             "recent_sensitive_count": 25, "file_name": "payroll_2026.xlsx (+59 more)"},
        ]
    }
    r = client.post("/api/v1/agent/events", json=batch, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["accepted"] == 2
    decisions = body["decisions"]
    assert len(decisions) == 2

    # Decisions are index-aligned with the submitted events and echo identity.
    assert [d["index"] for d in decisions] == [0, 1]
    assert decisions[0]["action"] == "file_access"
    assert decisions[0]["file_name"] == "meeting_notes.xlsx"
    assert decisions[1]["action"] == "file_copy"

    for d in decisions:
        assert d["response"] in {"allow", "log", "warn", "alert", "block"}
        assert d["risk_level"] in {"normal", "suspicious", "high_risk"}
        assert d["sensitivity"] in {"sensitive", "non_sensitive"}

    # The benign event must never come back as a block; the sensitive USB burst
    # must at least be escalated beyond silent logging by the default policies.
    assert decisions[0]["response"] in {"allow", "log"}
    assert decisions[0]["sensitivity"] == "non_sensitive"
    assert decisions[1]["sensitivity"] == "sensitive"
    assert decisions[1]["response"] in {"warn", "alert", "block"}
