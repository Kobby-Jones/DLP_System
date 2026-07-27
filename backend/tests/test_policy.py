"""Policy engine unit tests + policy/decision endpoint + ingest-to-decision tests."""
from dataclasses import dataclass

from app.models.enums import ResponseAction
from app.services import policy_engine


@dataclass
class FakePolicy:
    id: int
    name: str
    priority: int
    conditions: dict
    response: ResponseAction
    is_active: bool = True


def test_matches_wildcards_and_values():
    assert policy_engine.matches({}, {"sensitivity": "sensitive"}) is True  # no conditions = wildcard
    assert policy_engine.matches({"sensitivity": ["sensitive"]}, {"sensitivity": "sensitive"}) is True
    assert policy_engine.matches({"sensitivity": ["sensitive"]}, {"sensitivity": "non_sensitive"}) is False


def test_evaluate_first_match_by_priority():
    policies = [
        FakePolicy(1, "block", 10, {"risk_level": ["high_risk"]}, ResponseAction.BLOCK),
        FakePolicy(2, "warn", 20, {"risk_level": ["high_risk"]}, ResponseAction.WARN),
    ]
    out = policy_engine.evaluate(policies, {"risk_level": "high_risk"})
    assert out.response == ResponseAction.BLOCK and out.policy_id == 1


def test_evaluate_default_log_when_no_match():
    out = policy_engine.evaluate([], {"sensitivity": "sensitive"})
    assert out.response == ResponseAction.LOG and out.policy_id is None


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def test_default_policies_seeded(client, admin_token):
    policies = client.get("/api/v1/policies", headers=_h(admin_token)).json()
    assert len(policies) >= 5
    names = {p["name"] for p in policies}
    assert "Block sensitive high-risk activity" in names


def test_evaluate_endpoint_matches_flow(client, admin_token):
    def evaluate(**ctx):
        return client.post("/api/v1/policies/evaluate", headers=_h(admin_token), json=ctx).json()["response"]

    assert evaluate(sensitivity="sensitive", risk_level="high_risk", destination="usb") == "block"
    assert evaluate(sensitivity="sensitive", risk_level="suspicious", destination="usb") == "alert"
    assert evaluate(sensitivity="sensitive", risk_level="suspicious", destination="local") == "warn"
    assert evaluate(sensitivity="sensitive", risk_level="normal", destination="local") == "log"
    assert evaluate(sensitivity="non_sensitive", risk_level="normal", destination="local") == "allow"


def test_create_custom_policy_and_reevaluate(client, admin_token):
    # A high-priority policy blocking any printing of sensitive data.
    client.post(
        "/api/v1/policies",
        headers=_h(admin_token),
        json={
            "name": "Block sensitive printing",
            "priority": 5,
            "conditions": {"sensitivity": ["sensitive"], "action": ["print"]},
            "response": "block",
        },
    )
    r = client.post(
        "/api/v1/policies/evaluate",
        headers=_h(admin_token),
        json={"sensitivity": "sensitive", "risk_level": "normal", "action": "print", "destination": "printer"},
    ).json()
    assert r["response"] == "block"


def test_agent_ingest_creates_decisions(client, admin_token):
    enroll = client.post(
        "/api/v1/agent/enroll",
        json={"enrollment_secret": "change_me", "hostname": "ws-policy",
              "user_email": "admin@dlpsystem.com", "agent_version": "0.9.0"},
    ).json()
    headers = _h(enroll["agent_token"])

    batch = {"events": [
        {"action": "file_access", "channel": "local", "file_count": 1, "total_size_bytes": 1000,
         "sensitivity_score": 0.0, "recent_sensitive_count": 0},            # non-sensitive -> allow
        {"action": "usb_insert", "channel": "usb", "file_count": 120, "total_size_bytes": 800000000,
         "sensitivity_score": 0.97, "recent_sensitive_count": 30},          # sensitive + high risk -> block/alert
    ]}
    assert client.post("/api/v1/agent/events", json=batch, headers=headers).json()["accepted"] == 2

    decisions = client.get("/api/v1/decisions", headers=_h(admin_token)).json()
    assert decisions["total"] >= 2
    responses = {d["final_response"] for d in decisions["items"]}
    # The benign event should be allowed; the extreme sensitive event should trigger a strong response.
    assert "allow" in responses
    assert responses & {"block", "alert", "warn"}
