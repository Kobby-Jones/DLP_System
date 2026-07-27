"""Print and email-attachment collectors (documented OS-limited approximations).

Generic, cross-platform interception of print jobs and email attachments is not
possible without OS-specific hooks (Windows print spooler APIs, MAPI/Outlook
add-ins, mail-client plugins). As the proposal permits, these collectors monitor
optional "drop folders": files appearing in the configured print folder are
treated as print jobs, and files in the email folder as outgoing attachments.
On a real deployment these folders would be fed by a print-to-folder driver or a
mail-client save-attachments rule.
"""
from __future__ import annotations

import os
from pathlib import Path

from src.collectors.base import Collector
from src.event import Event


class _DropFolderCollector(Collector):
    def __init__(self, folder: str | None, action: str, channel: str):
        self.folder = Path(folder) if folder else None
        self.action = action
        self.channel = channel
        self.available = self.folder is not None
        self._seen: set[str] = set()
        if self.folder and self.folder.exists():
            self._seen = {str(p) for p in self.folder.glob("*") if p.is_file()}

    def poll(self) -> list[Event]:
        if not self.available or not self.folder.exists():
            return []
        events: list[Event] = []
        for p in self.folder.glob("*"):
            if p.is_file() and str(p) not in self._seen:
                self._seen.add(str(p))
                try:
                    size = p.stat().st_size
                except OSError:
                    size = 0
                events.append(Event(action=self.action, channel=self.channel,
                                    total_size_bytes=size, file_name=p.name))
        return events


class PrintCollector(_DropFolderCollector):
    name = "print"

    def __init__(self, folder: str | None):
        super().__init__(folder, action="print", channel="printer")


class EmailCollector(_DropFolderCollector):
    name = "email"

    def __init__(self, folder: str | None):
        super().__init__(folder, action="email_attachment", channel="email")
