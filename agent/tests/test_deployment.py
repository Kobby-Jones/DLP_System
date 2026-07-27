"""Tests for deployment support: INI config, paths, logging, runner lifecycle."""
import logging
from pathlib import Path

from src.config import AgentConfig, _folders
from src.logging_setup import setup_logging
from src.runner import AgentRunner

INI = """\
[agent]
backend_url = http://dlp-server
enrollment_secret = firm-secret
user_email = clerk@firm.com

[monitoring]
monitored_folders = C:\\Accounts; C:\\Shared
cloud_folders = C:\\OneDrive
poll_interval = 7
heartbeat_interval = 45
"""


def _write_ini(tmp_path: Path, body: str = INI) -> Path:
    p = tmp_path / "agent.ini"
    p.write_text(body, encoding="utf-8")
    return p


def test_folder_parsing_accepts_multiple_separators():
    assert _folders("A;B") == ["A", "B"]
    assert _folders("A,B") == ["A", "B"]
    assert _folders(" A ; B ") == ["A", "B"]
    assert _folders("") == []
    assert _folders(None) == []


def test_windows_drive_letters_survive_parsing():
    """Regression: ':' must not split a Windows path at its drive letter."""
    assert _folders("C:\\Accounts; D:\\Shared") == ["C:\\Accounts", "D:\\Shared"]
    assert _folders("C:\\Users\\Public\\Documents") == ["C:\\Users\\Public\\Documents"]


def test_posix_colon_lists_still_split():
    assert _folders("/home/a:/srv/b") == ["/home/a", "/srv/b"]


def test_load_reads_ini(tmp_path, monkeypatch):
    for var in ["DLP_BACKEND_URL", "DLP_ENROLLMENT_SECRET", "DLP_USER_EMAIL",
                "DLP_MONITORED_FOLDERS", "DLP_POLL_INTERVAL"]:
        monkeypatch.delenv(var, raising=False)
    cfg = AgentConfig.load(_write_ini(tmp_path))
    assert cfg.backend_url == "http://dlp-server"
    assert cfg.enrollment_secret == "firm-secret"
    assert cfg.user_email == "clerk@firm.com"
    assert cfg.monitored_folders == ["C:\\Accounts", "C:\\Shared"]
    assert cfg.cloud_folders == ["C:\\OneDrive"]
    assert cfg.poll_interval == 7
    assert cfg.heartbeat_interval == 45


def test_env_overrides_ini(tmp_path, monkeypatch):
    monkeypatch.setenv("DLP_BACKEND_URL", "http://override:9000")
    cfg = AgentConfig.load(_write_ini(tmp_path))
    assert cfg.backend_url == "http://override:9000"      # env wins
    assert cfg.user_email == "clerk@firm.com"             # ini still used


def test_missing_ini_falls_back_to_defaults(tmp_path, monkeypatch):
    for var in ["DLP_BACKEND_URL", "DLP_USER_EMAIL"]:
        monkeypatch.delenv(var, raising=False)
    cfg = AgentConfig.load(tmp_path / "does_not_exist.ini")
    assert cfg.backend_url == "http://localhost:8000"     # never fails to start


def test_malformed_ini_does_not_crash(tmp_path, monkeypatch):
    monkeypatch.delenv("DLP_BACKEND_URL", raising=False)
    bad = tmp_path / "agent.ini"
    bad.write_text("this is not = valid ini [[[", encoding="utf-8")
    cfg = AgentConfig.load(bad)                            # must not raise
    assert cfg.backend_url == "http://localhost:8000"


def test_describe_never_leaks_secret(tmp_path):
    cfg = AgentConfig.load(_write_ini(tmp_path))
    assert "firm-secret" not in cfg.describe()


def test_logging_writes_to_file(tmp_path, monkeypatch):
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path))
    import src.logging_setup as ls
    monkeypatch.setattr(ls, "_configured", False)
    monkeypatch.setattr(ls, "log_path", lambda: tmp_path / "agent.log")
    path = ls.setup_logging(logging.INFO)
    logging.getLogger("test").info("hello from the agent")
    assert path and path.exists()
    assert "hello from the agent" in path.read_text(encoding="utf-8")


class _FakeClient:
    """Backend that always refuses connections."""
    enrolled = False
    device_id = None

    def enroll(self):
        raise ConnectionError("backend down")

    def send_events(self, events):
        return 0

    def heartbeat(self):
        pass


def test_runner_survives_backend_outage(tmp_path, monkeypatch):
    """A workstation must keep running when the server is unreachable."""
    monkeypatch.delenv("DLP_MONITORED_FOLDERS", raising=False)
    cfg = AgentConfig.load(tmp_path / "none.ini")
    cfg.poll_interval = 0.05
    runner = AgentRunner(cfg)
    runner.agent.client = _FakeClient()

    runner.start()
    import time
    time.sleep(0.3)
    status = runner.status
    runner.stop(timeout=5)

    assert runner.enrolled is False
    assert "retrying" in status.lower()      # reported, not crashed
    assert runner.last_error is not None
