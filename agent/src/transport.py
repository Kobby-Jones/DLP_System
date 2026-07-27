"""REST transport: enrollment, heartbeat and event delivery to the backend.

A `session` (anything with .post returning a requests-like response) can be
injected for testing without a network.
"""
from __future__ import annotations

import logging

from src.config import AgentConfig
from src.event import Event

logger = logging.getLogger("agent.transport")


class TransportError(RuntimeError):
    pass


class ApiClient:
    def __init__(self, config: AgentConfig, session=None):
        self.config = config
        self.base = config.backend_url.rstrip("/") + "/api/v1"
        self.device_id: int | None = None
        self._token: str | None = None
        # Per-event decisions from the most recent successful send_events call,
        # consumed by the enforcement layer. Older backends omit the field.
        self.last_decisions: list[dict] = []
        if session is None:
            import requests

            session = requests.Session()
        self._session = session

    @property
    def enrolled(self) -> bool:
        return self._token is not None

    def _auth_headers(self) -> dict:
        return {"Authorization": f"Bearer {self._token}"} if self._token else {}

    def enroll(self) -> dict:
        payload = {
            "enrollment_secret": self.config.enrollment_secret,
            "hostname": self.config.hostname,
            "user_email": self.config.user_email,
            "agent_version": self.config.agent_version,
        }
        resp = self._session.post(f"{self.base}/agent/enroll", json=payload, timeout=15)
        if resp.status_code != 200:
            raise TransportError(f"Enrollment failed ({resp.status_code}): {resp.text}")
        data = resp.json()
        self.device_id = data["device_id"]
        self._token = data["agent_token"]
        logger.info("Enrolled as device %s", self.device_id)
        return data

    def heartbeat(self) -> None:
        resp = self._session.post(
            f"{self.base}/agent/heartbeat",
            json={"agent_version": self.config.agent_version},
            headers=self._auth_headers(),
            timeout=15,
        )
        if resp.status_code != 200:
            raise TransportError(f"Heartbeat failed ({resp.status_code})")

    def send_events(self, events: list[Event]) -> int:
        if not events:
            return 0
        resp = self._session.post(
            f"{self.base}/agent/events",
            json={"events": [e.to_payload() for e in events]},
            headers=self._auth_headers(),
            timeout=30,
        )
        if resp.status_code != 200:
            raise TransportError(f"Event delivery failed ({resp.status_code}): {resp.text}")
        data = resp.json()
        decisions = data.get("decisions", [])
        self.last_decisions = decisions if isinstance(decisions, list) else []
        return data.get("accepted", 0)
