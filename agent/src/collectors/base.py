"""Collector interface. Each collector polls a monitored surface and returns events."""
from __future__ import annotations

import abc

from src.event import Event


class Collector(abc.ABC):
    name: str = "collector"
    available: bool = True

    @abc.abstractmethod
    def poll(self) -> list[Event]:
        """Return events observed since the previous poll (may be empty)."""
        raise NotImplementedError
