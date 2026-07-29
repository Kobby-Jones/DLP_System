"""Print spooler access: list, hold, release and cancel print jobs.

Shared by the print collector (which reports jobs) and the enforcement layer
(which cancels them), so both talk to the same abstraction.

Why this exists
---------------
The original print collector watched an optional "drop folder" - a stand-in for
real print capture that only produces events if something else is configured to
write PDFs into it. On a normal workstation nothing does, so the collector sat
disabled and printing was never monitored at all. The spooler is where print
jobs actually live, on every platform, and it is queryable without a kernel
driver.

Printing is also the one exfiltration channel where a userspace agent can still
veto the operation rather than merely contain it after the fact. A job sits in
the spooler queue between "user pressed Print" and "paper comes out"; pausing it
on arrival and cancelling it if the server returns BLOCK stops the print
genuinely, not retroactively. That is what `hold_jobs` enables.

Backends
--------
Windows : winspool.drv via ctypes - EnumPrinters/EnumJobs/SetJob. No pywin32.
POSIX   : CUPS command line - lpstat/lp/cancel, present wherever printing is.
Neither : a null backend, so the agent runs unchanged on a machine with no
          print subsystem (containers, CI).

Every function is best-effort and never raises: a failure to reach the spooler
degrades to "no print monitoring", never to a crashed agent.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess

logger = logging.getLogger("agent.printing")

# --- Win32 constants ---------------------------------------------------------
_PRINTER_ENUM_LOCAL = 0x00000002
_PRINTER_ENUM_CONNECTIONS = 0x00000004
_JOB_CONTROL_PAUSE = 1
_JOB_CONTROL_RESUME = 2
_JOB_CONTROL_CANCEL = 3
_PRINTER_ALL_ACCESS = 0x000F000C
# Jobs already finished or being deleted are not worth reporting or holding.
_JOB_STATUS_PRINTED = 0x00000080
_JOB_STATUS_DELETED = 0x00000100
_JOB_STATUS_DELETING = 0x00000004

_CUPS_TIMEOUT = 5


class _NullSpooler:
    """Used when the platform exposes no reachable print subsystem."""

    name = "none"
    available = False

    def list_jobs(self) -> list[dict]:
        return []

    def pause(self, printer: str, job_id) -> bool:
        return False

    def resume(self, printer: str, job_id) -> bool:
        return False

    def cancel(self, printer: str, job_id) -> bool:
        return False


# ------------------------------------------------------------------ Windows --
class WindowsSpooler(_NullSpooler):
    """Windows print spooler via winspool.drv (ctypes, stdlib only)."""

    name = "winspool"

    def __init__(self):
        self.available = False
        self._winspool = None
        if os.name != "nt":
            return
        try:
            import ctypes

            self._ctypes = ctypes
            self._winspool = ctypes.WinDLL("winspool.drv")
            self._build_structs()
            self.available = True
        except Exception:  # noqa: BLE001
            logger.exception("Windows print spooler unavailable")

    def _build_structs(self):
        import ctypes
        from ctypes import wintypes

        class PRINTER_INFO_4W(ctypes.Structure):
            _fields_ = [
                ("pPrinterName", wintypes.LPWSTR),
                ("pServerName", wintypes.LPWSTR),
                ("Attributes", wintypes.DWORD),
            ]

        class SYSTEMTIME(ctypes.Structure):
            _fields_ = [(f, wintypes.WORD) for f in (
                "wYear", "wMonth", "wDayOfWeek", "wDay",
                "wHour", "wMinute", "wSecond", "wMilliseconds",
            )]

        class JOB_INFO_2W(ctypes.Structure):
            _fields_ = [
                ("JobId", wintypes.DWORD),
                ("pPrinterName", wintypes.LPWSTR),
                ("pMachineName", wintypes.LPWSTR),
                ("pUserName", wintypes.LPWSTR),
                ("pDocument", wintypes.LPWSTR),
                ("pNotifyName", wintypes.LPWSTR),
                ("pDatatype", wintypes.LPWSTR),
                ("pPrintProcessor", wintypes.LPWSTR),
                ("pParameters", wintypes.LPWSTR),
                ("pDriverName", wintypes.LPWSTR),
                ("pDevMode", ctypes.c_void_p),
                ("pStatus", wintypes.LPWSTR),
                ("pSecurityDescriptor", ctypes.c_void_p),
                ("Status", wintypes.DWORD),
                ("Priority", wintypes.DWORD),
                ("Position", wintypes.DWORD),
                ("StartTime", wintypes.DWORD),
                ("UntilTime", wintypes.DWORD),
                ("TotalPages", wintypes.DWORD),
                ("Size", wintypes.DWORD),
                ("Submitted", SYSTEMTIME),
                ("Time", wintypes.DWORD),
                ("PagesPrinted", wintypes.DWORD),
            ]

        self._PRINTER_INFO_4W = PRINTER_INFO_4W
        self._JOB_INFO_2W = JOB_INFO_2W

    # -- handles --
    def _open(self, printer: str, admin: bool):
        """Open a printer handle. Admin access is needed to touch other users'
        jobs; fall back to default access so listing still works for a
        non-elevated tray build."""
        import ctypes
        from ctypes import wintypes

        handle = wintypes.HANDLE()
        if admin:
            class PRINTER_DEFAULTSW(ctypes.Structure):
                _fields_ = [
                    ("pDatatype", wintypes.LPWSTR),
                    ("pDevMode", ctypes.c_void_p),
                    ("DesiredAccess", wintypes.DWORD),
                ]

            defaults = PRINTER_DEFAULTSW(None, None, _PRINTER_ALL_ACCESS)
            if self._winspool.OpenPrinterW(printer, ctypes.byref(handle), ctypes.byref(defaults)):
                return handle
        if self._winspool.OpenPrinterW(printer, ctypes.byref(handle), None):
            return handle
        return None

    def _close(self, handle) -> None:
        try:
            self._winspool.ClosePrinter(handle)
        except Exception:  # noqa: BLE001 - pragma: no cover
            pass

    # -- enumeration --
    def _printers(self) -> list[str]:
        import ctypes
        from ctypes import wintypes

        flags = _PRINTER_ENUM_LOCAL | _PRINTER_ENUM_CONNECTIONS
        needed = wintypes.DWORD(0)
        returned = wintypes.DWORD(0)
        self._winspool.EnumPrintersW(flags, None, 4, None, 0,
                                     ctypes.byref(needed), ctypes.byref(returned))
        if needed.value == 0:
            return []
        buffer = ctypes.create_string_buffer(needed.value)
        if not self._winspool.EnumPrintersW(flags, None, 4, buffer, needed.value,
                                            ctypes.byref(needed), ctypes.byref(returned)):
            return []
        array = ctypes.cast(buffer, ctypes.POINTER(self._PRINTER_INFO_4W))
        return [array[i].pPrinterName for i in range(returned.value) if array[i].pPrinterName]

    def list_jobs(self) -> list[dict]:
        if not self.available:
            return []
        jobs: list[dict] = []
        for printer in self._printers():
            try:
                jobs.extend(self._jobs_for(printer))
            except Exception:  # noqa: BLE001
                logger.exception("Failed to enumerate jobs on %s", printer)
        return jobs

    def _jobs_for(self, printer: str) -> list[dict]:
        import ctypes
        from ctypes import wintypes

        handle = self._open(printer, admin=False)
        if handle is None:
            return []
        try:
            needed = wintypes.DWORD(0)
            returned = wintypes.DWORD(0)
            self._winspool.EnumJobsW(handle, 0, 0xFFFFFFFF, 2, None, 0,
                                     ctypes.byref(needed), ctypes.byref(returned))
            if needed.value == 0:
                return []
            buffer = ctypes.create_string_buffer(needed.value)
            if not self._winspool.EnumJobsW(handle, 0, 0xFFFFFFFF, 2, buffer, needed.value,
                                            ctypes.byref(needed), ctypes.byref(returned)):
                return []
            array = ctypes.cast(buffer, ctypes.POINTER(self._JOB_INFO_2W))
            out = []
            for i in range(returned.value):
                job = array[i]
                if job.Status & (_JOB_STATUS_PRINTED | _JOB_STATUS_DELETED | _JOB_STATUS_DELETING):
                    continue
                out.append({
                    "printer": printer,
                    "job_id": int(job.JobId),
                    "document": job.pDocument or "(untitled document)",
                    "user": job.pUserName or "",
                    "pages": int(job.TotalPages or 0),
                    "size": int(job.Size or 0),
                })
            return out
        finally:
            self._close(handle)

    # -- control --
    def _set_job(self, printer: str, job_id, command: int) -> bool:
        if not self.available:
            return False
        handle = self._open(printer, admin=True)
        if handle is None:
            return False
        try:
            return bool(self._winspool.SetJobW(handle, int(job_id), 0, None, command))
        except Exception:  # noqa: BLE001
            logger.exception("SetJob(%s) failed for job %s on %s", command, job_id, printer)
            return False
        finally:
            self._close(handle)

    def pause(self, printer: str, job_id) -> bool:
        return self._set_job(printer, job_id, _JOB_CONTROL_PAUSE)

    def resume(self, printer: str, job_id) -> bool:
        return self._set_job(printer, job_id, _JOB_CONTROL_RESUME)

    def cancel(self, printer: str, job_id) -> bool:
        return self._set_job(printer, job_id, _JOB_CONTROL_CANCEL)


# --------------------------------------------------------------------- CUPS --
class CupsSpooler(_NullSpooler):
    """POSIX print spooler via the CUPS command-line tools."""

    name = "cups"
    # e.g. "HP_LaserJet-42   alice   14336   Mon 21 Jul 2026 09:14:02 AM GMT"
    _JOB_LINE = re.compile(r"^(?P<id>\S+-(?P<num>\d+))\s+(?P<user>\S+)\s+(?P<size>\d+)")

    def __init__(self):
        self.available = bool(shutil.which("lpstat")) and os.name != "nt"

    @staticmethod
    def _run(args: list[str]) -> str | None:
        try:
            proc = subprocess.run(args, capture_output=True, text=True,
                                  timeout=_CUPS_TIMEOUT, check=False)
            return proc.stdout if proc.returncode == 0 else None
        except (OSError, subprocess.SubprocessError):
            return None

    def list_jobs(self) -> list[dict]:
        if not self.available:
            return []
        out = self._run(["lpstat", "-W", "not-completed", "-o"])
        if not out:
            return []
        jobs = []
        for line in out.splitlines():
            match = self._JOB_LINE.match(line.strip())
            if not match:
                continue
            job_id = match.group("id")
            jobs.append({
                "printer": job_id.rsplit("-", 1)[0],
                "job_id": job_id,
                # CUPS reports the queue id, not the source document title; the
                # id is the best stable identifier available without an IPP query.
                "document": job_id,
                "user": match.group("user"),
                "pages": 0,
                "size": int(match.group("size")),
            })
        return jobs

    def pause(self, printer: str, job_id) -> bool:
        return self._run(["lp", "-i", str(job_id), "-H", "hold"]) is not None

    def resume(self, printer: str, job_id) -> bool:
        return self._run(["lp", "-i", str(job_id), "-H", "resume"]) is not None

    def cancel(self, printer: str, job_id) -> bool:
        return self._run(["cancel", str(job_id)]) is not None


# ------------------------------------------------------------------ facade --
_spooler = None


def get_spooler():
    """The platform's spooler backend (cached). Never None."""
    global _spooler
    if _spooler is None:
        if os.name == "nt":
            candidate = WindowsSpooler()
        else:
            candidate = CupsSpooler()
        if not candidate.available:
            logger.info("No print spooler backend available; print monitoring disabled")
            candidate = _NullSpooler()
        else:
            logger.info("Print spooler backend: %s", candidate.name)
        _spooler = candidate
    return _spooler


def cancel_job(printer: str, job_id) -> bool:
    """Cancel a spooled job. Returns True if the spooler accepted the command."""
    try:
        return get_spooler().cancel(printer, job_id)
    except Exception:  # noqa: BLE001 - enforcement must never raise
        logger.exception("Cancelling print job %s on %s failed", job_id, printer)
        return False


def release_job(printer: str, job_id) -> bool:
    """Release a held job so it prints."""
    try:
        return get_spooler().resume(printer, job_id)
    except Exception:  # noqa: BLE001
        logger.exception("Releasing print job %s on %s failed", job_id, printer)
        return False
