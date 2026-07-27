"""USB-insertion collector.

Cross-platform detection of newly-mounted removable drives by diffing the set of
removable partitions. Requires `psutil`; if unavailable the collector disables
itself (logged) rather than failing the agent.
"""
from __future__ import annotations

from src.collectors.base import Collector
from src.event import Event

try:
    import psutil  # type: ignore
    _HAS_PSUTIL = True
except Exception:  # pragma: no cover - optional dep
    _HAS_PSUTIL = False


class UsbCollector(Collector):
    name = "usb"

    def __init__(self):
        self.available = _HAS_PSUTIL
        self._known: set[str] = self._removable() if _HAS_PSUTIL else set()

    @staticmethod
    def _removable() -> set[str]:
        mounts = set()
        for part in psutil.disk_partitions(all=False):
            opts = (part.opts or "").lower()
            if "removable" in opts or "/media" in part.mountpoint or "/run/media" in part.mountpoint:
                mounts.add(part.mountpoint)
        return mounts

    def poll(self) -> list[Event]:
        if not self.available:
            return []
        current = self._removable()
        new = current - self._known
        self._known = current
        return [Event(action="usb_insert", channel="usb", file_name=m) for m in sorted(new)]
