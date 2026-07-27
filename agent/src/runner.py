"""Shared startup used by every launcher (console, service, tray).

Keeps one place where configuration is loaded, logging is set up, and the agent
is constructed, so the console app, Windows Service and tray app cannot drift
apart.
"""
from __future__ import annotations

import logging
import threading

from src.agent import Agent
from src.config import AgentConfig
from src.logging_setup import setup_logging
from src.paths import config_path
from src.transport import TransportError

logger = logging.getLogger("agent.runner")


class AgentRunner:
    """Runs the agent loop in a background thread with a clean stop signal."""

    def __init__(self, config: AgentConfig | None = None):
        self.log_file = setup_logging()
        self.config = config or AgentConfig.load()
        self.agent = Agent(self.config)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_error: str | None = None
        self.enrolled = False

        logger.info("DLP Agent %s starting", self.config.agent_version)
        logger.info("Config: %s (from %s)", self.config.describe(), config_path())
        if self.log_file:
            logger.info("Logging to %s", self.log_file)

    # ------------------------------------------------------------------ loop --
    def _ensure_enrolled(self) -> bool:
        if self.enrolled:
            return True
        try:
            self.agent.client.enroll()
            self.enrolled = True
            self.last_error = None
            logger.info("Enrolled with backend as device %s", self.agent.client.device_id)
            return True
        except TransportError as exc:
            self.last_error = str(exc)
            logger.warning("Enrollment failed, will retry: %s", exc)
        except Exception as exc:  # noqa: BLE001 - never crash the service
            self.last_error = str(exc)
            logger.warning("Cannot reach backend, will retry: %s", exc)
        return False

    def _loop(self) -> None:
        """Poll until stopped. Backend outages are retried, never fatal."""
        while not self._stop.is_set():
            try:
                if self._ensure_enrolled():
                    self.agent.tick()
            except Exception:  # noqa: BLE001
                logger.exception("Unexpected error in agent loop; continuing")
            self._stop.wait(self.config.poll_interval)
        logger.info("Agent loop stopped; flushing buffered events")
        try:
            self.agent.flush()
        except Exception:  # noqa: BLE001
            logger.exception("Final flush failed")

    # --------------------------------------------------------------- control --
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="dlp-agent", daemon=True)
        self._thread.start()
        logger.info("Agent running (polling every %ss)", self.config.poll_interval)

    def stop(self, timeout: float = 10.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=timeout)
        logger.info("Agent stopped")

    def run_forever(self) -> None:
        """Blocking run for console use (Ctrl-C to stop)."""
        self.start()
        try:
            while self._thread and self._thread.is_alive():
                self._thread.join(timeout=1.0)
        except KeyboardInterrupt:
            logger.info("Interrupted; shutting down")
            self.stop()

    @property
    def status(self) -> str:
        if self.last_error:
            return "Disconnected — retrying"
        if not self.enrolled:
            return "Connecting…"
        return "Protected — monitoring active"

    @property
    def buffered_events(self) -> int:
        return len(self.agent._buffer)  # noqa: SLF001 - internal by design
