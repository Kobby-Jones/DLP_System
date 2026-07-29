"""Filesystem collector (stdlib only).

Snapshots monitored folders and, on each poll, diffs against the previous
snapshot to emit events:
- a file newly appearing  -> file_copy (or cloud_upload if under a cloud folder)
- a file whose mtime/size changed -> file_access

This is the most portable, dependency-free signal and covers the proposal's
"local file access", "file copy" and "cloud upload (monitored folders)" channels.
"""
from __future__ import annotations

import os
from pathlib import Path

from src.collectors import _scan
from src.collectors.base import Collector
from src.event import Event


class FilesystemCollector(Collector):
    name = "filesystem"

    def __init__(self, folders: list[str], cloud_folders: list[str] | None = None,
                 hash_max_bytes: int = _scan.DEFAULT_HASH_MAX_BYTES):
        self.folders = [Path(f) for f in folders]
        self.cloud_folders = [Path(f) for f in (cloud_folders or [])]
        self.hash_max_bytes = hash_max_bytes
        self.available = bool(self.folders or self.cloud_folders)
        self._snapshot: dict[str, tuple[float, int]] = {}
        # Prime the snapshot so pre-existing files don't flood on first poll.
        self._snapshot = self._scan()

    def _all_folders(self):
        return self.folders + self.cloud_folders

    def _scan(self) -> dict[str, tuple[float, int]]:
        state: dict[str, tuple[float, int]] = {}
        for folder in self._all_folders():
            if not folder.exists():
                continue
            for root, _dirs, files in os.walk(folder):
                for fn in files:
                    p = os.path.join(root, fn)
                    try:
                        st = os.stat(p)
                        state[p] = (st.st_mtime, st.st_size)
                    except OSError:
                        continue
        return state

    def _is_cloud(self, path: str) -> bool:
        return any(str(cf) in path for cf in self.cloud_folders)

    def poll(self) -> list[Event]:
        events: list[Event] = []
        current = self._scan()
        for path, (mtime, size) in current.items():
            prev = self._snapshot.get(path)
            if prev is None:
                if self._is_cloud(path):
                    action, channel = "cloud_upload", "cloud"
                else:
                    action, channel = "file_copy", "local"
                events.append(Event(action=action, channel=channel,
                                    total_size_bytes=size, file_name=os.path.basename(path),
                                    files=[_scan.file_meta(path, size, self.hash_max_bytes)],
                                    paths=[path]))
            elif prev != (mtime, size):
                events.append(Event(action="file_access", channel="local",
                                    total_size_bytes=size, file_name=os.path.basename(path),
                                    files=[_scan.file_meta(path, size, self.hash_max_bytes)],
                                    paths=[path]))
        self._snapshot = current
        return events
