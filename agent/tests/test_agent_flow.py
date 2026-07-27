"""Agent orchestration tests using a fake client (no network)."""
from pathlib import Path

from src.agent import Agent
from src.config import AgentConfig
from src.event import Event


class FakeClient:
    def __init__(self, fail=False):
        self.enrolled = True
        self.sent: list[Event] = []
        self.fail = fail
        self.heartbeats = 0

    def enroll(self):
        self.enrolled = True

    def heartbeat(self):
        self.heartbeats += 1

    def send_events(self, events):
        if self.fail:
            from src.transport import TransportError
            raise TransportError("boom")
        self.sent.extend(events)
        return len(events)


def _agent(tmp_path: Path, **cfg) -> tuple[Agent, FakeClient]:
    config = AgentConfig(monitored_folders=[str(tmp_path)], **cfg)
    client = FakeClient(fail=cfg.pop("fail", False) if "fail" in cfg else False)
    return Agent(config, client=client), client


def test_tick_collects_enriches_and_delivers(tmp_path: Path):
    """Files touched in one poll cycle are reported as a single burst event."""
    config = AgentConfig(monitored_folders=[str(tmp_path)])
    client = FakeClient()
    agent = Agent(config, client=client)

    (tmp_path / "payroll_2026.txt").write_text("data")   # sensitive by filename
    (tmp_path / "notes.txt").write_text("hi")            # not sensitive

    events = agent.tick()
    assert len(events) == 1                  # same action+channel -> one burst
    burst = client.sent[0]
    assert burst.file_count == 2             # volume signal preserved
    assert burst.total_size_bytes > 0
    # A burst is as sensitive as its most sensitive file.
    assert burst.sensitivity_score >= 0.5
    assert burst.recent_sensitive_count >= 1


def test_single_file_is_not_aggregated(tmp_path: Path):
    config = AgentConfig(monitored_folders=[str(tmp_path)])
    client = FakeClient()
    agent = Agent(config, client=client)

    (tmp_path / "invoice_001.txt").write_text("x")
    agent.tick()
    assert len(client.sent) == 1
    assert client.sent[0].file_count == 1
    assert client.sent[0].file_name == "invoice_001.txt"


def test_failed_delivery_buffers_and_retries(tmp_path: Path):
    config = AgentConfig(monitored_folders=[str(tmp_path)])
    client = FakeClient(fail=True)
    agent = Agent(config, client=client)

    (tmp_path / "invoice.txt").write_text("x")
    agent.tick()
    assert client.sent == []            # delivery failed
    assert len(agent._buffer) == 1      # event retained

    client.fail = False
    agent.flush()                       # retry succeeds
    assert len(client.sent) == 1 and agent._buffer == []
