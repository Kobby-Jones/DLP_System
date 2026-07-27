"""Clipboard collector.

Polls the clipboard and emits an event when its text content changes. Requires
`pyperclip`; if unavailable the collector disables itself. Only the size of the
clipboard is reported, never its contents (privacy by design).
"""
from __future__ import annotations

from src.collectors.base import Collector
from src.event import Event

try:
    import pyperclip  # type: ignore
    _HAS_PYPERCLIP = True
except Exception:  # pragma: no cover - optional dep
    _HAS_PYPERCLIP = False


class ClipboardCollector(Collector):
    name = "clipboard"

    def __init__(self):
        self.available = _HAS_PYPERCLIP
        self._last: str | None = None

    def poll(self) -> list[Event]:
        if not self.available:
            return []
        try:
            text = pyperclip.paste()
        except Exception:  # pragma: no cover
            return []
        if text and text != self._last:
            self._last = text
            return [Event(action="clipboard", channel="local", total_size_bytes=len(text.encode("utf-8")))]
        return []
