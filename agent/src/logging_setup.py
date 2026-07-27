"""Logging configuration for headless operation.

A packaged agent has no console, so logs go to a rotating file. Console output
is added only when a terminal is actually attached (development, or the tray
app launched from a shell).
"""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from src.paths import log_path

_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
_configured = False


def setup_logging(level: int = logging.INFO, to_file: bool = True) -> Path | None:
    """Configure root logging. Returns the log file path (or None if file logging
    was unavailable)."""
    global _configured
    if _configured:
        return log_path() if to_file else None

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    formatter = logging.Formatter(_FORMAT)

    written_to: Path | None = None
    if to_file:
        try:
            path = log_path()
            handler = RotatingFileHandler(
                path, maxBytes=2_000_000, backupCount=5, encoding="utf-8"
            )
            handler.setFormatter(formatter)
            root.addHandler(handler)
            written_to = path
        except OSError:
            pass  # keep running even if the log location is not writable

    # Only add console output when a real terminal is attached.
    if sys.stderr is not None and getattr(sys.stderr, "isatty", lambda: False)():
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(formatter)
        root.addHandler(console)

    if not root.handlers:
        root.addHandler(logging.NullHandler())

    _configured = True
    return written_to
