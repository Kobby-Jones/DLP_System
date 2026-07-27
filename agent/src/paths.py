"""Filesystem locations for config and logs.

Resolves correctly whether the agent runs from source (development) or as a
PyInstaller-frozen executable, and whether it runs as a Windows Service (which
has no user profile and an unpredictable working directory).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "DLP Agent"


def is_frozen() -> bool:
    """True when running from a PyInstaller-built executable."""
    return getattr(sys, "frozen", False)


def app_dir() -> Path:
    """Directory containing the executable (frozen) or the agent package (source).

    A service's working directory is not its install directory, so never rely on
    a relative path — always resolve from the executable location.
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """Machine-wide directory for logs and runtime state.

    Machine-wide (not per-user) because a service runs as LOCAL SYSTEM and must
    write somewhere every account can reach.
    """
    if os.name == "nt":
        base = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
    elif sys.platform == "darwin":
        base = Path("/Library/Application Support")
    else:
        base = Path("/var/log")
    d = base / "DLPAgent"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        # Fall back to the app directory if we lack permission (e.g. non-admin run).
        d = app_dir()
    return d


def config_path() -> Path:
    """Location of agent.ini.

    Search order: DLP_CONFIG env override -> next to the executable (the normal
    deployment layout) -> the machine data directory.
    """
    override = os.environ.get("DLP_CONFIG")
    if override:
        return Path(override)
    beside = app_dir() / "agent.ini"
    if beside.exists():
        return beside
    return data_dir() / "agent.ini"


def log_path() -> Path:
    return data_dir() / "agent.log"
