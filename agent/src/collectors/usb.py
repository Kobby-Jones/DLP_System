"""USB / removable-media collector.

Two jobs, not one:

1. **Device detection** - a newly-mounted removable drive raises `usb_insert`.
2. **Content monitoring** - every file written to a mounted removable drive
   raises `file_copy` on the `usb` channel, carrying the file's real path.

(2) is the part that makes USB policy enforceable. Detecting the insertion of a
stick tells the server that a drive appeared; it says nothing about the payroll
workbook that was dragged onto it thirty seconds later. Because the filesystem
collector only walks the folders named in `monitored_folders`, and a USB drive
is by definition not one of those (its mount point is not known until it is
plugged in), copies to removable media were previously invisible - which is why
policies matching `destination: usb` never fired. Watching the mount point
itself closes that gap, and because each event carries `paths`, a BLOCK
decision quarantines the copy off the stick exactly as it does for a local
folder.

Mount discovery is deliberately layered so the collector works with or without
optional dependencies:
  - psutil, when installed, reports removable partitions on every platform
  - Windows: GetLogicalDrives + GetDriveTypeW via ctypes (stdlib only)
  - POSIX: the conventional automount roots (/media, /run/media, /Volumes)
  - anything pinned in `usb_extra_mounts`, for drives the OS misreports

Known limitation, stated rather than hidden: a self-powered external USB hard
disk often reports itself to Windows as DRIVE_FIXED, indistinguishable from an
internal disk without querying the SetupAPI device tree. Pin such a drive with
`usb_extra_mounts = E:\\` in agent.ini to have it treated as removable.
"""
from __future__ import annotations

import logging
import os

from src.collectors import _scan
from src.collectors.base import Collector
from src.event import Event

logger = logging.getLogger("agent.collectors.usb")

try:
    import psutil  # type: ignore
    _HAS_PSUTIL = True
except Exception:  # pragma: no cover - optional dep
    _HAS_PSUTIL = False

# POSIX automount roots. Entries directly beneath these (or one level deeper,
# for the /run/media/<user>/<label> layout) are removable volumes.
_POSIX_MEDIA_ROOTS = ("/media", "/run/media", "/Volumes")

_DRIVE_REMOVABLE = 2


class UsbCollector(Collector):
    name = "usb"

    def __init__(
        self,
        scan_contents: bool = True,
        extra_mounts: list[str] | None = None,
        max_files: int = _scan.DEFAULT_MAX_FILES,
        hash_max_bytes: int = _scan.DEFAULT_HASH_MAX_BYTES,
    ):
        self.scan_contents = scan_contents
        self.extra_mounts = [m for m in (extra_mounts or []) if m]
        self.max_files = max_files
        self.hash_max_bytes = hash_max_bytes
        # Mount discovery always has at least one working strategy, so unlike
        # the old psutil-only implementation this collector is never silently
        # disabled on a machine where psutil failed to install.
        self.available = True
        self._known: set[str] = self._removable()
        # mountpoint -> {path: (mtime, size)}
        self._snapshots: dict[str, dict[str, tuple[float, int]]] = {}
        if self.scan_contents:
            # Prime from what is already plugged in, so files that were on the
            # drive before the agent started are not reported as fresh copies.
            for mount in self._known:
                self._snapshots[mount] = _scan.snapshot([mount], self.max_files)
        logger.info(
            "USB collector ready (content scanning %s); mounted now: %s",
            "on" if self.scan_contents else "off",
            ", ".join(sorted(self._known)) or "(none)",
        )

    # ------------------------------------------------------- mount discovery --
    def _removable(self) -> set[str]:
        mounts: set[str] = set()
        mounts |= self._removable_psutil()
        mounts |= self._removable_windows()
        mounts |= self._removable_posix()
        for extra in self.extra_mounts:
            if os.path.isdir(extra):
                mounts.add(extra)
        return mounts

    @staticmethod
    def _removable_psutil() -> set[str]:
        if not _HAS_PSUTIL:
            return set()
        mounts: set[str] = set()
        try:
            for part in psutil.disk_partitions(all=False):
                opts = (part.opts or "").lower()
                mountpoint = part.mountpoint or ""
                if "removable" in opts or "cdrom" in opts:
                    mounts.add(mountpoint)
                elif any(mountpoint.startswith(root + "/") for root in _POSIX_MEDIA_ROOTS):
                    mounts.add(mountpoint)
        except Exception:  # noqa: BLE001 - a collector must never crash the agent
            logger.exception("psutil partition enumeration failed")
        return {m for m in mounts if m}

    @staticmethod
    def _removable_windows() -> set[str]:
        """Removable drive letters via the Win32 API (no third-party deps)."""
        if os.name != "nt":
            return set()
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            mask = kernel32.GetLogicalDrives()
            found: set[str] = set()
            for index in range(26):
                if not (mask >> index) & 1:
                    continue
                root = f"{chr(ord('A') + index)}:\\"
                if kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)) == _DRIVE_REMOVABLE:
                    found.add(root)
            return found
        except Exception:  # noqa: BLE001
            logger.exception("Win32 removable-drive enumeration failed")
            return set()

    @staticmethod
    def _removable_posix() -> set[str]:
        """Volumes under the conventional automount roots."""
        if os.name == "nt":
            return set()
        found: set[str] = set()
        for root in _POSIX_MEDIA_ROOTS:
            if not os.path.isdir(root):
                continue
            try:
                for entry in os.scandir(root):
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    if os.path.ismount(entry.path):
                        found.add(entry.path)
                        continue
                    # /run/media/<user>/<label> puts the volume one level deeper.
                    try:
                        for sub in os.scandir(entry.path):
                            if sub.is_dir(follow_symlinks=False) and os.path.ismount(sub.path):
                                found.add(sub.path)
                    except OSError:
                        continue
            except OSError:
                continue
        return found

    # ----------------------------------------------------------------- poll --
    def poll(self) -> list[Event]:
        events: list[Event] = []
        current = self._removable()

        for mount in sorted(self._known - current):
            logger.info("Removable drive removed: %s", mount)
            self._snapshots.pop(mount, None)

        for mount in sorted(current - self._known):
            logger.info("Removable drive inserted: %s", mount)
            events.append(
                Event(action="usb_insert", channel="usb", file_name=mount, file_count=0)
            )
            if self.scan_contents:
                # Prime before diffing: the drive's existing contents arrived
                # with the drive, they were not copied onto it by this user.
                self._snapshots[mount] = _scan.snapshot([mount], self.max_files)

        self._known = current

        if self.scan_contents:
            events.extend(self._scan_mounts(current))
        return events

    def _scan_mounts(self, mounts: set[str]) -> list[Event]:
        events: list[Event] = []
        for mount in sorted(mounts):
            previous = self._snapshots.get(mount)
            if previous is None:
                # Newly seen without an insert notification (agent restart, or a
                # drive pinned via usb_extra_mounts). Prime, do not report.
                self._snapshots[mount] = _scan.snapshot([mount], self.max_files)
                continue
            current = _scan.snapshot([mount], self.max_files)
            for path, (mtime, size) in current.items():
                before = previous.get(path)
                if before is None:
                    action = "file_copy"          # written to removable media
                elif before != (mtime, size):
                    action = "file_access"        # edited in place on the stick
                else:
                    continue
                events.append(
                    Event(
                        action=action,
                        channel="usb",
                        total_size_bytes=size,
                        file_name=os.path.basename(path),
                        files=[_scan.file_meta(path, size, self.hash_max_bytes)],
                        paths=[path],
                    )
                )
            self._snapshots[mount] = current
        return events
