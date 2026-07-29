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
  - Windows: GetDriveTypeW, plus a storage-bus query for disks Windows calls
    "fixed" (see below) - both via ctypes, stdlib only
  - POSIX: the conventional automount roots (/media, /run/media, /Volumes)
  - anything pinned in `usb_extra_mounts`, for drives the OS still misreports

Why the bus query is needed
---------------------------
`GetDriveTypeW` answers "is the *media* removable?", not "is the *drive*
removable?". A USB flash stick answers DRIVE_REMOVABLE because you can pull the
media out. A self-powered external USB hard disk answers DRIVE_FIXED, exactly
like the internal system disk, because its platters are sealed inside - even
though a user can unplug the whole thing and walk out with it. Trusting
GetDriveTypeW alone therefore left the single largest exfiltration device in a
typical office completely unmonitored.

So any drive Windows calls "fixed" is asked one further question, through
IOCTL_STORAGE_QUERY_PROPERTY: what bus are you actually on? USB, FireWire, SD
and MMC are all portable regardless of what the drive type said. Internal
SATA/NVMe disks answer with their own bus types and are correctly left alone.
The handle is opened with zero desired access, which is a metadata-only query
and needs no administrator rights.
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
_DRIVE_FIXED = 3

# Storage buses that mean "the user can unplug this and carry it away", even
# when Windows reports the drive itself as fixed.
_PORTABLE_BUS_TYPES = {
    0x07,  # BusTypeUsb   - external USB HDDs and SSDs
    0x0A,  # BusType1394  - FireWire enclosures
    0x0C,  # BusTypeSd    - SD cards in a built-in reader
    0x0D,  # BusTypeMmc   - MMC/eMMC cards
}
_BUS_TYPE_NAMES = {0x07: "USB", 0x0A: "FireWire", 0x0C: "SD", 0x0D: "MMC"}

_IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400
_STORAGE_DEVICE_PROPERTY = 0
_PROPERTY_STANDARD_QUERY = 0
_FILE_SHARE_READ_WRITE = 0x00000003
_OPEN_EXISTING = 3
# Byte offset of BusType within STORAGE_DEVICE_DESCRIPTOR; the reply must reach
# at least this far to be usable.
_BUS_TYPE_MIN_BYTES = 32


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
    def _storage_bus_type(letter: str) -> int | None:
        """The bus a drive letter actually sits on, or None if unknowable.

        Uses IOCTL_STORAGE_QUERY_PROPERTY with StorageDeviceProperty. The volume
        handle is opened with a desired access of 0 - enough to ask the driver
        about itself, not enough to read a single byte of data - so this works
        without administrator rights and cannot touch user content.
        """
        if os.name != "nt":
            return None
        try:
            import ctypes
            from ctypes import wintypes

            class STORAGE_PROPERTY_QUERY(ctypes.Structure):
                _fields_ = [
                    ("PropertyId", wintypes.DWORD),
                    ("QueryType", wintypes.DWORD),
                    ("AdditionalParameters", ctypes.c_byte * 1),
                ]

            class STORAGE_DEVICE_DESCRIPTOR(ctypes.Structure):
                _fields_ = [
                    ("Version", wintypes.DWORD),
                    ("Size", wintypes.DWORD),
                    ("DeviceType", ctypes.c_byte),
                    ("DeviceTypeModifier", ctypes.c_byte),
                    ("RemovableMedia", ctypes.c_byte),
                    ("CommandQueueing", ctypes.c_byte),
                    ("VendorIdOffset", wintypes.DWORD),
                    ("ProductIdOffset", wintypes.DWORD),
                    ("ProductRevisionOffset", wintypes.DWORD),
                    ("SerialNumberOffset", wintypes.DWORD),
                    ("BusType", wintypes.DWORD),
                    ("RawPropertiesLength", wintypes.DWORD),
                    ("RawDeviceProperties", ctypes.c_byte * 1),
                ]

            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            kernel32.CreateFileW.restype = wintypes.HANDLE
            kernel32.CreateFileW.argtypes = [
                wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
            ]
            invalid = ctypes.c_void_p(-1).value

            # The \\.\X: form addresses the volume itself rather than its
            # contents, which is what the storage driver answers questions about.
            handle = kernel32.CreateFileW(
                f"\\\\.\\{letter}:", 0, _FILE_SHARE_READ_WRITE, None,
                _OPEN_EXISTING, 0, None,
            )
            if not handle or handle == invalid:
                return None
            try:
                query = STORAGE_PROPERTY_QUERY(
                    _STORAGE_DEVICE_PROPERTY, _PROPERTY_STANDARD_QUERY,
                    (ctypes.c_byte * 1)(),
                )
                # Generous buffer: the descriptor is followed by variable-length
                # vendor/product strings we do not read but must not truncate.
                buffer = ctypes.create_string_buffer(1024)
                returned = wintypes.DWORD()
                ok = kernel32.DeviceIoControl(
                    handle, _IOCTL_STORAGE_QUERY_PROPERTY,
                    ctypes.byref(query), ctypes.sizeof(query),
                    buffer, ctypes.sizeof(buffer),
                    ctypes.byref(returned), None,
                )
                if not ok or returned.value < _BUS_TYPE_MIN_BYTES:
                    return None
                descriptor = ctypes.cast(
                    buffer, ctypes.POINTER(STORAGE_DEVICE_DESCRIPTOR)
                ).contents
                return int(descriptor.BusType)
            finally:
                kernel32.CloseHandle(handle)
        except Exception:  # noqa: BLE001 - a probe must never crash the agent
            logger.exception("Storage bus query failed for %s:", letter)
            return None

    @staticmethod
    def _classify_drives(mask: int, drive_type_of, bus_type_of) -> set[str]:
        """Decide which drive letters count as removable.

        Pure decision logic, with the two Win32 lookups injected, so the rule
        that actually matters - an external USB disk is removable even though
        Windows calls it fixed - is testable off Windows.
        """
        found: set[str] = set()
        for index in range(26):
            if not (mask >> index) & 1:
                continue
            letter = chr(ord("A") + index)
            root = f"{letter}:\\"
            drive_type = drive_type_of(root)

            if drive_type == _DRIVE_REMOVABLE:
                found.add(root)
                continue
            if drive_type != _DRIVE_FIXED:
                continue  # network, optical, RAM disk - not our concern here

            # Windows says fixed. Ask the hardware what it is really plugged
            # into: an external USB disk is fixed media on a portable bus.
            bus = bus_type_of(letter)
            if bus in _PORTABLE_BUS_TYPES:
                logger.info(
                    "Treating %s as removable: reported as a fixed disk but "
                    "attached over %s", root, _BUS_TYPE_NAMES.get(bus, "a portable bus"),
                )
                found.add(root)
        return found

    @classmethod
    def _removable_windows(cls) -> set[str]:
        """Removable drive letters via the Win32 API (no third-party deps)."""
        if os.name != "nt":
            return set()
        try:
            import ctypes

            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            return cls._classify_drives(
                kernel32.GetLogicalDrives(),
                lambda root: kernel32.GetDriveTypeW(ctypes.c_wchar_p(root)),
                cls._storage_bus_type,
            )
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