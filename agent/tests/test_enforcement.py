"""Enforcement tests: quarantine, notification dispatch, decision pairing."""
from pathlib import Path

from src.agent import Agent
from src.config import AgentConfig, _bool
from src.enforcement import Enforcer, Notifier
from src.event import Event
from src.quarantine import QuarantineStore


class RecordingNotifier(Notifier):
    """Captures notifications instead of launching processes."""

    def __init__(self):
        super().__init__(enabled=True)
        self.messages: list[tuple[str, str]] = []

    def notify(self, title: str, message: str) -> bool:
        self.messages.append((title, message))
        return True


def _enforcer(tmp_path: Path, **kw) -> tuple[Enforcer, RecordingNotifier]:
    notifier = RecordingNotifier()
    enf = Enforcer(quarantine_dir=str(tmp_path / "q"), notifier=notifier, **kw)
    return enf, notifier


# ------------------------------------------------------------- quarantine ----
def test_quarantine_moves_file_and_records_manifest(tmp_path: Path):
    store = QuarantineStore(tmp_path / "q")
    victim = tmp_path / "payroll_2026.xlsx"
    victim.write_bytes(b"salary data")

    record = store.quarantine(victim, reason="Sensitive data on USB")
    assert record is not None
    assert not victim.exists()                      # gone from the source folder
    quarantined = tmp_path / "q" / record.quarantined_name
    assert quarantined.exists()
    assert quarantined.read_bytes() == b"salary data"
    assert record.original_path == str(victim)
    assert record.reason == "Sensitive data on USB"
    assert store.latest_records()[record.quarantined_name].restored is False


def test_quarantine_missing_file_returns_none(tmp_path: Path):
    store = QuarantineStore(tmp_path / "q")
    assert store.quarantine(tmp_path / "ghost.xlsx", reason="x") is None
    assert store.records() == []


def test_restore_puts_file_back_and_refuses_overwrite(tmp_path: Path):
    store = QuarantineStore(tmp_path / "q")
    victim = tmp_path / "docs" / "tax_returns.xlsx"
    victim.parent.mkdir()
    victim.write_bytes(b"tax data")
    record = store.quarantine(victim, reason="policy")
    assert record is not None

    restored_to = store.restore(record.quarantined_name)
    assert restored_to == victim
    assert victim.read_bytes() == b"tax data"
    assert store.latest_records()[record.quarantined_name].restored is True

    # A file already at the destination is never silently overwritten.
    victim2 = tmp_path / "docs" / "tax_returns.xlsx"
    record2 = store.quarantine(victim2, reason="policy again")
    victim2.write_bytes(b"newer content")
    try:
        store.restore(record2.quarantined_name)
        raised = False
    except FileExistsError:
        raised = True
    assert raised
    assert victim2.read_bytes() == b"newer content"


# -------------------------------------------------------------- notifier -----
def test_notifier_builds_a_platform_command_or_none():
    cmd = Notifier()._command("DLP Agent", "test message")
    # On any platform the result is either a launchable argv list or None
    # (headless). Never an exception.
    assert cmd is None or (isinstance(cmd, list) and len(cmd) >= 2)


def test_notifier_disabled_sends_nothing():
    assert Notifier(enabled=False).notify("t", "m") is False


# ------------------------------------------------------------ enforcement ----
def test_block_decision_quarantines_and_notifies(tmp_path: Path):
    enf, notifier = _enforcer(tmp_path)
    f1 = tmp_path / "payroll.xlsx"
    f2 = tmp_path / "bank_statement.xlsx"
    f1.write_bytes(b"a")
    f2.write_bytes(b"b")
    burst = Event(action="file_copy", channel="usb", file_count=2,
                  file_name="payroll.xlsx (+1 more)", paths=[str(f1), str(f2)])

    result = enf.apply(
        [burst],
        [{"index": 0, "action": "file_copy", "response": "block",
          "risk_level": "high_risk", "sensitivity": "sensitive",
          "reason": "Sensitive data leaving via USB"}],
    )

    assert result.quarantined == 2
    assert not f1.exists() and not f2.exists()
    assert result.notified == 1
    title, message = notifier.messages[0]
    assert "Blocked" in title
    assert "quarantine" in message


def test_warn_and_alert_notify_without_touching_files(tmp_path: Path):
    enf, notifier = _enforcer(tmp_path)
    f = tmp_path / "invoice.xlsx"
    f.write_bytes(b"x")
    ev = Event(action="file_copy", file_name="invoice.xlsx", paths=[str(f)])

    result = enf.apply(
        [ev, ev],
        [
            {"index": 0, "action": "file_copy", "response": "warn", "reason": "r1"},
            {"index": 1, "action": "file_copy", "response": "alert", "reason": "r2"},
        ],
    )
    assert f.exists()                               # warn/alert never quarantine
    assert result.quarantined == 0
    assert result.notified == 2
    assert "Warning" in notifier.messages[0][0]
    assert "alert" in notifier.messages[1][0].lower()


def test_allow_and_log_are_silent(tmp_path: Path):
    enf, notifier = _enforcer(tmp_path)
    ev = Event(action="file_access", file_name="notes.xlsx")
    result = enf.apply(
        [ev, ev],
        [{"index": 0, "action": "file_access", "response": "allow"},
         {"index": 1, "action": "file_access", "response": "log"}],
    )
    assert result.notified == 0 and result.quarantined == 0
    assert notifier.messages == []


def test_enforcement_disabled_notifies_but_never_quarantines(tmp_path: Path):
    enf, notifier = _enforcer(tmp_path, enforcement_enabled=False)
    f = tmp_path / "clients.xlsx"
    f.write_bytes(b"x")
    ev = Event(action="cloud_upload", channel="cloud", file_name="clients.xlsx",
               paths=[str(f)])
    result = enf.apply([ev], [{"index": 0, "action": "cloud_upload",
                               "response": "block", "reason": "policy"}])
    assert f.exists()
    assert result.quarantined == 0
    assert result.notified == 1
    assert "Policy violation" in notifier.messages[0][0]


def test_bad_index_or_mismatched_action_is_ignored(tmp_path: Path):
    enf, notifier = _enforcer(tmp_path)
    f = tmp_path / "a.xlsx"
    f.write_bytes(b"x")
    ev = Event(action="file_copy", file_name="a.xlsx", paths=[str(f)])
    result = enf.apply(
        [ev],
        [
            {"index": 7, "action": "file_copy", "response": "block"},     # out of range
            {"index": 0, "action": "usb_insert", "response": "block"},    # wrong action
            {"action": "file_copy", "response": "block"},                 # missing index
        ],
    )
    assert f.exists()
    assert result.quarantined == 0 and result.notified == 0
    assert notifier.messages == []


# ------------------------------------------------- agent flush integration ---
class DecidingClient:
    """Fake client that returns a block decision for every event sent."""

    def __init__(self):
        self.enrolled = True
        self.last_decisions: list[dict] = []

    def heartbeat(self):
        pass

    def send_events(self, events):
        self.last_decisions = [
            {"index": i, "action": e.action, "response": "block",
             "risk_level": "high_risk", "sensitivity": "sensitive",
             "reason": "test policy"}
            for i, e in enumerate(events)
        ]
        return len(events)


def test_agent_flush_enforces_backend_decisions(tmp_path: Path):
    watched = tmp_path / "watched"
    watched.mkdir()
    config = AgentConfig(monitored_folders=[str(watched)])
    notifier = RecordingNotifier()
    enforcer = Enforcer(quarantine_dir=str(tmp_path / "q"), notifier=notifier)
    agent = Agent(config, client=DecidingClient(), enforcer=enforcer)

    leak = watched / "payroll_leak.xlsx"
    leak.write_bytes(b"salary data")
    agent.tick()

    assert not leak.exists()                        # quarantined off the disk
    q_files = [p for p in (tmp_path / "q").iterdir() if p.name != "manifest.jsonl"]
    assert len(q_files) == 1
    assert q_files[0].read_bytes() == b"salary data"
    assert len(notifier.messages) == 1


def test_agent_flush_with_legacy_client_still_works(tmp_path: Path):
    """A client without `last_decisions` (older backend / test fake) is fine."""

    class LegacyClient:
        enrolled = True

        def heartbeat(self):
            pass

        def send_events(self, events):
            return len(events)

    watched = tmp_path / "watched"
    watched.mkdir()
    config = AgentConfig(monitored_folders=[str(watched)])
    agent = Agent(config, client=LegacyClient(),
                  enforcer=Enforcer(quarantine_dir=str(tmp_path / "q")))
    (watched / "notes.xlsx").write_bytes(b"x")
    assert agent.tick()                             # no exception, event delivered
    assert (watched / "notes.xlsx").exists()


# ------------------------------------------------------------------ config ---
def test_bool_parsing_and_config_defaults(tmp_path: Path):
    assert _bool("true", False) and _bool("Yes", False) and _bool("1", False)
    assert not _bool("false", True) and not _bool("off", True)
    assert _bool("gibberish", True) is True         # malformed -> default
    assert _bool(None, False) is False

    ini = tmp_path / "agent.ini"
    ini.write_text(
        "[agent]\nbackend_url = http://srv\n"
        "[enforcement]\nenforcement_enabled = false\nnotifications_enabled = true\n"
        f"quarantine_dir = {tmp_path / 'qdir'}\n",
        encoding="utf-8",
    )
    cfg = AgentConfig.load(ini)
    assert cfg.enforcement_enabled is False
    assert cfg.notifications_enabled is True
    assert cfg.quarantine_dir == str(tmp_path / "qdir")
    # Defaults when the section is absent: enforcement ON.
    assert AgentConfig().enforcement_enabled is True


def test_event_payload_never_ships_local_paths():
    ev = Event(action="file_copy", file_name="a.xlsx", paths=["/secret/local/a.xlsx"])
    payload = ev.to_payload()
    assert "paths" not in payload
    assert payload["file_name"] == "a.xlsx"
