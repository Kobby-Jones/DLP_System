"""Agent configuration.

Two sources, in precedence order:
  1. environment variables (DLP_*) — convenient for development and Docker
  2. agent.ini beside the executable — how a deployed workstation is configured

Environment variables win, so a support engineer can override a deployed setting
temporarily without editing the file. Constructing `AgentConfig()` directly
still reads only the environment, which keeps existing behaviour and tests
unchanged; call `AgentConfig.load()` to include agent.ini.
"""
from __future__ import annotations

import configparser
import re
import os
import socket
from dataclasses import dataclass, field
from pathlib import Path

from src.paths import config_path

AGENT_VERSION = "0.9.0"


def _folders(value: str | None) -> list[str]:
    """Split a configured folder list into individual paths.

    Accepts ';' and ',' on every platform, which is what a hand-edited agent.ini
    realistically contains. ':' is treated as a separator only for POSIX-style
    lists, because a Windows path's drive letter contains a colon
    (``C:\\Accounts``) and splitting on it would corrupt the path.
    """
    if not value:
        return []

    parts = [p.strip() for p in re.split(r"[;,]", value) if p.strip()]

    expanded: list[str] = []
    for part in parts:
        looks_windows = "\\" in part or re.match(r"^[A-Za-z]:", part)
        if ":" in part and not looks_windows:
            expanded.extend(p.strip() for p in part.split(":") if p.strip())
        else:
            expanded.append(part)
    return expanded


def _bool(value: str | None, default: bool) -> bool:
    """Parse a human-edited boolean ('true/false/1/0/yes/no/on/off').

    Unrecognised text falls back to the default rather than erroring, matching
    the config module's rule that a malformed agent.ini never stops the agent.
    """
    if value is None or not value.strip():
        return default
    lowered = value.strip().lower()
    if lowered in ("1", "true", "yes", "on"):
        return True
    if lowered in ("0", "false", "no", "off"):
        return False
    return default


def _int(value: str | None, default: int) -> int:
    """Parse a hand-edited integer, falling back rather than erroring."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _float(value: str | None, default: float) -> float:
    """Parse a hand-edited float, falling back rather than erroring."""
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


@dataclass
class AgentConfig:
    backend_url: str = field(default_factory=lambda: os.environ.get("DLP_BACKEND_URL", "http://localhost:8000"))
    enrollment_secret: str = field(default_factory=lambda: os.environ.get("DLP_ENROLLMENT_SECRET", "change_me"))
    user_email: str = field(default_factory=lambda: os.environ.get("DLP_USER_EMAIL", "admin@dlpsystem.com"))
    agent_version: str = AGENT_VERSION
    hostname: str = field(default_factory=socket.gethostname)

    # Folders to watch for file access/copy.
    monitored_folders: list[str] = field(default_factory=lambda: _folders(os.environ.get("DLP_MONITORED_FOLDERS")))
    # Cloud-sync folders (writes here are treated as cloud uploads).
    cloud_folders: list[str] = field(default_factory=lambda: _folders(os.environ.get("DLP_CLOUD_FOLDERS")))
    # Optional drop folders approximating print / email-attachment capture.
    print_folder: str | None = field(default_factory=lambda: os.environ.get("DLP_PRINT_FOLDER"))
    email_folder: str | None = field(default_factory=lambda: os.environ.get("DLP_EMAIL_FOLDER"))

    # Removable media. Detecting the insertion of a drive is not enough to
    # enforce a USB policy - the files written to the drive are the event that
    # matters - so the USB collector watches the contents of every mounted
    # removable volume as well.
    usb_scan_enabled: bool = field(
        default_factory=lambda: _bool(os.environ.get("DLP_USB_SCAN_ENABLED"), True)
    )
    # Drives the OS misreports as fixed (typically self-powered external USB
    # disks) can be pinned here so they are treated as removable anyway.
    usb_extra_mounts: list[str] = field(
        default_factory=lambda: _folders(os.environ.get("DLP_USB_EXTRA_MOUNTS"))
    )
    usb_max_files: int = field(
        default_factory=lambda: _int(os.environ.get("DLP_USB_MAX_FILES"), 20_000)
    )

    # Print monitoring reads the OS print spooler directly (Windows winspool /
    # POSIX CUPS), which is what makes printer policies enforceable without a
    # print-to-folder driver.
    print_spooler_enabled: bool = field(
        default_factory=lambda: _bool(os.environ.get("DLP_PRINT_SPOOLER_ENABLED"), True)
    )
    # Pause each job on arrival and only release it once the server's decision
    # is in, so a BLOCK cancels the job before anything is printed. Costs up to
    # one poll interval of latency per print job.
    print_hold_enabled: bool = field(
        default_factory=lambda: _bool(os.environ.get("DLP_PRINT_HOLD_ENABLED"), True)
    )
    # A held job is released regardless after this many seconds, so an
    # unreachable server can never leave a user unable to print.
    print_max_hold_seconds: float = field(
        default_factory=lambda: _float(os.environ.get("DLP_PRINT_MAX_HOLD_SECONDS"), 60.0)
    )

    # Files above this size are inventoried by name and size but not hashed.
    hash_max_bytes: int = field(
        default_factory=lambda: _int(os.environ.get("DLP_HASH_MAX_BYTES"), 20 * 1024 * 1024)
    )

    poll_interval: float = field(default_factory=lambda: float(os.environ.get("DLP_POLL_INTERVAL", "3")))
    heartbeat_interval: float = field(default_factory=lambda: float(os.environ.get("DLP_HEARTBEAT_INTERVAL", "30")))
    # Recent-sensitive activity window (seconds).
    recent_window: float = 300.0

    # Local enforcement: quarantine files on BLOCK decisions and show desktop
    # notifications on warn/alert/block. Both default ON — a DLP agent that
    # silently observes is not doing its job — but can be turned off per
    # workstation during a monitor-only rollout phase.
    enforcement_enabled: bool = field(
        default_factory=lambda: _bool(os.environ.get("DLP_ENFORCEMENT_ENABLED"), True)
    )
    notifications_enabled: bool = field(
        default_factory=lambda: _bool(os.environ.get("DLP_NOTIFICATIONS_ENABLED"), True)
    )
    # Override the quarantine location (defaults to <data_dir>/quarantine).
    quarantine_dir: str | None = field(default_factory=lambda: os.environ.get("DLP_QUARANTINE_DIR"))

    # ------------------------------------------------------------------ load --
    @classmethod
    def load(cls, path: str | Path | None = None) -> "AgentConfig":
        """Build a config from agent.ini, with environment variables overriding it.

        A missing or unreadable file is not an error — the agent falls back to
        environment variables and defaults, so it always starts.
        """
        ini_path = Path(path) if path else config_path()
        values: dict[str, str] = {}
        if ini_path.exists():
            parser = configparser.ConfigParser()
            try:
                parser.read(ini_path, encoding="utf-8")
                for section in ("agent", "monitoring", "enforcement"):
                    if parser.has_section(section):
                        values.update({k.lower(): v for k, v in parser.items(section)})
            except (configparser.Error, OSError):
                values = {}

        def pick(env: str, key: str, default: str | None = None) -> str | None:
            """Environment first, then the INI file, then the default."""
            return os.environ.get(env) or values.get(key) or default

        cfg = cls(
            backend_url=pick("DLP_BACKEND_URL", "backend_url", "http://localhost:8000"),
            enrollment_secret=pick("DLP_ENROLLMENT_SECRET", "enrollment_secret", "change_me"),
            user_email=pick("DLP_USER_EMAIL", "user_email", "admin@dlpsystem.com"),
            monitored_folders=_folders(pick("DLP_MONITORED_FOLDERS", "monitored_folders")),
            cloud_folders=_folders(pick("DLP_CLOUD_FOLDERS", "cloud_folders")),
            print_folder=pick("DLP_PRINT_FOLDER", "print_folder"),
            email_folder=pick("DLP_EMAIL_FOLDER", "email_folder"),
            usb_scan_enabled=_bool(pick("DLP_USB_SCAN_ENABLED", "usb_scan_enabled"), True),
            usb_extra_mounts=_folders(pick("DLP_USB_EXTRA_MOUNTS", "usb_extra_mounts")),
            usb_max_files=_int(pick("DLP_USB_MAX_FILES", "usb_max_files"), 20_000),
            print_spooler_enabled=_bool(
                pick("DLP_PRINT_SPOOLER_ENABLED", "print_spooler_enabled"), True
            ),
            print_hold_enabled=_bool(pick("DLP_PRINT_HOLD_ENABLED", "print_hold_enabled"), True),
            print_max_hold_seconds=_float(
                pick("DLP_PRINT_MAX_HOLD_SECONDS", "print_max_hold_seconds"), 60.0
            ),
            hash_max_bytes=_int(pick("DLP_HASH_MAX_BYTES", "hash_max_bytes"), 20 * 1024 * 1024),
            poll_interval=float(pick("DLP_POLL_INTERVAL", "poll_interval", "3")),
            heartbeat_interval=float(pick("DLP_HEARTBEAT_INTERVAL", "heartbeat_interval", "30")),
            enforcement_enabled=_bool(pick("DLP_ENFORCEMENT_ENABLED", "enforcement_enabled"), True),
            notifications_enabled=_bool(pick("DLP_NOTIFICATIONS_ENABLED", "notifications_enabled"), True),
            quarantine_dir=pick("DLP_QUARANTINE_DIR", "quarantine_dir"),
        )
        hostname = pick("DLP_HOSTNAME", "hostname")
        if hostname:
            cfg.hostname = hostname
        return cfg

    def describe(self) -> str:
        """One-line summary for logs. Never includes the enrollment secret."""
        return (
            f"backend={self.backend_url} user={self.user_email} host={self.hostname} "
            f"folders={len(self.monitored_folders)} cloud={len(self.cloud_folders)} "
            f"poll={self.poll_interval}s enforce={self.enforcement_enabled} "
            f"notify={self.notifications_enabled} usb_scan={self.usb_scan_enabled} "
            f"print_spooler={self.print_spooler_enabled} print_hold={self.print_hold_enabled}"
        )
