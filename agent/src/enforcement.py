"""Enforcement layer: act on the backend's policy decisions on the workstation.

The backend is authoritative — policies live on the server, and every ingested
event comes back with a decision (allow / log / warn / alert / block). This
module turns those decisions into local action:

- warn  -> desktop notification telling the user the activity was flagged
- alert -> desktop notification that the activity was reported to a supervisor
- block -> the offending file(s) are moved into quarantine (see quarantine.py)
           and the user is told what happened and who to contact
- clipboard block -> the clipboard is cleared (only possible when the optional
           pyperclip dependency is present, i.e. the tray build)
- print block -> the spooled print job is cancelled outright. Printing is the
           one channel where the agent genuinely prevents the operation rather
           than containing it afterwards: the collector pauses each job as it
           enters the queue, so a BLOCK kills it before anything reaches paper.

Honest scope note (documented, not hidden): a userspace agent without a kernel
filesystem-filter driver cannot veto an operation *before* it happens. What it
can do — and what this implements — is containment within one poll cycle:
the copied/synced file is removed from the destination folder and locked away
in quarantine, which is the standard behaviour of agent-based DLP products in
their non-driver mode. For cloud-sync folders this genuinely prevents the
upload of anything the sync client had not yet pushed, and for shared/monitored
folders it removes the exposed copy.

Design rules, matching the rest of the agent:
- stdlib-first; optional deps degrade gracefully
- enforcement must NEVER crash the agent loop — every action is best-effort
  and every failure is logged, not raised
- notifications are fired non-blocking (Popen), never waited on
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from dataclasses import dataclass

from src.event import Event
from src.quarantine import QuarantineStore

logger = logging.getLogger("agent.enforcement")

APP_TITLE = "DLP Agent"

# Decision responses that produce a desktop notification.
_NOTIFY_RESPONSES = {"warn", "alert", "block"}


# ------------------------------------------------------------- notifications --
class Notifier:
    """Fire-and-forget desktop notifications, per platform, stdlib only.

    Windows : PowerShell toast via the WinRT ToastNotificationManager (works on
              Windows 10/11 with no extra packages); falls back to `msg` if
              PowerShell is unavailable.
    macOS   : `osascript -e 'display notification ...'`
    Linux   : `notify-send` (libnotify), present on all mainstream desktops.

    If no mechanism exists (headless CI, containers), the notification is
    logged and dropped — never an error.
    """

    def __init__(self, enabled: bool = True):
        self.enabled = enabled

    def notify(self, title: str, message: str) -> bool:
        """Returns True if a notification command was launched."""
        if not self.enabled:
            return False
        if sys.platform.startswith("win") and self._send_to_active_session(title, message):
            # Delivered straight into the logged-in user's session — this is
            # the path that actually works when the caller is a Session-0
            # Windows Service (LOCAL SYSTEM has no desktop of its own, so a
            # toast/PowerShell command launched from here is invisible; see
            # agent/README.md "Windows notification delivery").
            return True
        try:
            cmd = self._command(title, message)
        except Exception:  # pragma: no cover - defensive
            logger.exception("Failed to build notification command")
            return False
        if cmd is None:
            logger.info("No desktop notification mechanism available; message was: %s — %s",
                        title, message)
            return False
        try:
            subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
            )
            return True
        except OSError as exc:
            logger.warning("Desktop notification failed: %s", exc)
            return False

    @staticmethod
    def _send_to_active_session(title: str, message: str) -> bool:
        """Deliver a message into the current active console session via the
        WTSSendMessage API (stdlib-only, via ctypes — no pywin32 dependency).

        This is the only reliable way for a process running as LOCAL SYSTEM in
        Session 0 (a Windows Service) to put anything on the logged-in user's
        screen: Session 0 is isolated from every user desktop, so a toast or
        `msg` command *launched from* Session 0 completes without error but is
        never seen by anyone. WTSSendMessage exists specifically to cross that
        boundary. Returns False (never raises) if there is no logged-in
        session, or if the call is unavailable (non-Windows, sandboxed, etc.)
        — callers fall back to the PowerShell toast, which is correct for the
        tray build running inside the user's own session.
        """
        try:
            import ctypes

            wtsapi = ctypes.windll.wtsapi32  # type: ignore[attr-defined]
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            # WTSGetActiveConsoleSessionId is exported by kernel32.dll, not
            # wtsapi32.dll — calling it on the wtsapi handle raises
            # AttributeError ("function ... not found") and aborts delivery
            # before WTSSendMessageW (which *is* in wtsapi32.dll) ever runs.
            session_id = kernel32.WTSGetActiveConsoleSessionId()
            if session_id in (0xFFFFFFFF, -1):
                return False  # nobody logged in at the console

            response = ctypes.c_int()
            ok = wtsapi.WTSSendMessageW(
                None,               # local server
                session_id,
                title, len(title) * 2,
                message, len(message) * 2,
                0,                  # MB_OK
                0,                  # no timeout
                ctypes.byref(response),
                False,              # don't block waiting for the user to click OK
            )
            return bool(ok)
        except Exception:  # noqa: BLE001 - must never break the enforcement loop
            logger.exception("WTSSendMessage delivery failed")
            return False

    # The command is built (and unit-tested) separately from being launched.
    def _command(self, title: str, message: str) -> list[str] | None:
        if sys.platform.startswith("win"):
            return self._windows_command(title, message)
        if sys.platform == "darwin":
            if shutil.which("osascript"):
                script = (
                    f'display notification "{_esc_applescript(message)}" '
                    f'with title "{_esc_applescript(title)}"'
                )
                return ["osascript", "-e", script]
            return None
        if shutil.which("notify-send"):
            return ["notify-send", "--urgency=critical", "--app-name", APP_TITLE,
                    title, message]
        return None

    @staticmethod
    def _windows_command(title: str, message: str) -> list[str] | None:
        powershell = shutil.which("powershell") or shutil.which("pwsh")
        if powershell:
            # WinRT toast: no dependencies, works for the interactive user.
            script = _WINDOWS_TOAST_TEMPLATE.format(
                title=_esc_xml(title), message=_esc_xml(message)
            )
            return [powershell, "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
                    "-Command", script]
        msg_exe = shutil.which("msg")
        if msg_exe:  # pragma: no cover - only reachable on Windows without PowerShell
            return [msg_exe, "*", "/TIME:15", f"{title}: {message}"]
        return None  # pragma: no cover


_WINDOWS_TOAST_TEMPLATE = (
    "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
    "ContentType = WindowsRuntime] | Out-Null; "
    "$xml = New-Object Windows.Data.Xml.Dom.XmlDocument; "
    "$xml.LoadXml('<toast><visual><binding template=\"ToastGeneric\">"
    "<text>{title}</text><text>{message}</text></binding></visual></toast>'); "
    "$toast = New-Object Windows.UI.Notifications.ToastNotification($xml); "
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
    "'DLP Agent').Show($toast)"
)


def _esc_xml(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


def _esc_applescript(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


# --------------------------------------------------------------- enforcement --
@dataclass
class EnforcementResult:
    notified: int = 0
    quarantined: int = 0
    clipboard_cleared: int = 0
    print_jobs_cancelled: int = 0
    print_jobs_released: int = 0


class Enforcer:
    """Pairs the backend's decisions with the events the agent sent, and acts."""

    def __init__(
        self,
        enforcement_enabled: bool = True,
        notifications_enabled: bool = True,
        quarantine_dir: str | None = None,
        notifier: Notifier | None = None,
        store: QuarantineStore | None = None,
    ):
        self.enforcement_enabled = enforcement_enabled
        self.notifier = notifier or Notifier(enabled=notifications_enabled)
        self._store = store
        self._quarantine_dir = quarantine_dir

    @property
    def store(self) -> QuarantineStore:
        # Created lazily so importing/constructing the Enforcer never touches
        # the filesystem (e.g. in tests or when enforcement is disabled).
        if self._store is None:
            self._store = QuarantineStore(self._quarantine_dir)
        return self._store

    def apply(self, events: list[Event], decisions: list[dict]) -> EnforcementResult:
        """Act on a batch's decisions. Never raises."""
        result = EnforcementResult()
        for decision in decisions:
            try:
                event = self._match(events, decision)
                if event is None:
                    continue
                self._apply_one(event, decision, result)
            except Exception:  # noqa: BLE001 - enforcement must never kill the loop
                logger.exception("Enforcement failed for decision %s", decision)
        return result

    @staticmethod
    def _match(events: list[Event], decision: dict) -> Event | None:
        """Pair a decision with its event by batch index, cross-checked on action."""
        index = decision.get("index")
        if not isinstance(index, int) or not (0 <= index < len(events)):
            logger.warning("Decision with unmatchable index ignored: %s", decision)
            return None
        event = events[index]
        expected = decision.get("action")
        if expected is not None and expected != event.action:
            logger.warning(
                "Decision/event mismatch at index %s (%s != %s); ignoring",
                index, expected, event.action,
            )
            return None
        return event

    def _apply_one(self, event: Event, decision: dict, result: EnforcementResult) -> None:
        response = str(decision.get("response", "")).lower()

        # Print jobs are resolved first and for *every* response, including
        # allow/log: a job the collector paused is waiting on this decision and
        # must be released even when the verdict is "nothing to see here".
        print_outcome = self._resolve_print_jobs(event, response, result)

        if response not in _NOTIFY_RESPONSES:
            return  # allow / log: nothing further happens on the workstation

        reason = decision.get("reason") or "Data-loss prevention policy"
        subject = event.file_name or event.action.replace("_", " ")

        if response == "block" and self.enforcement_enabled:
            quarantined, clipboard_cleared = self._block(event, reason)
            result.quarantined += quarantined
            result.clipboard_cleared += clipboard_cleared
            if print_outcome == "cancelled":
                message = (
                    f"Printing of '{subject}' was blocked and the job cancelled. "
                    f"Reason: {reason}. Contact your supervisor if you need it printed."
                )
            elif quarantined:
                message = (
                    f"'{subject}' was blocked and moved to quarantine. "
                    f"Reason: {reason}. Contact your supervisor to release it."
                )
            elif clipboard_cleared:
                message = f"Clipboard content was blocked and cleared. Reason: {reason}."
            else:
                message = (
                    f"'{subject}' was blocked by policy and reported. Reason: {reason}."
                )
            if self.notifier.notify(f"{APP_TITLE} — Blocked", message):
                result.notified += 1
            return

        if response == "alert":
            message = (
                f"'{subject}' was flagged as high-risk and reported to your "
                f"supervisor. Reason: {reason}."
            )
            title = f"{APP_TITLE} — Security alert"
        elif response == "block":  # block with enforcement disabled -> notify only
            message = f"'{subject}' violates policy and was reported. Reason: {reason}."
            title = f"{APP_TITLE} — Policy violation"
        else:  # warn
            message = (
                f"'{subject}' was flagged by the data-loss prevention policy. "
                f"Reason: {reason}."
            )
            title = f"{APP_TITLE} — Warning"
        if self.notifier.notify(title, message):
            result.notified += 1

    # -------------------------------------------------------------- actions --
    def _block(self, event: Event, reason: str) -> tuple[int, int]:
        """Contain a blocked event. Returns (files_quarantined, clipboards_cleared)."""
        if event.action == "clipboard":
            return 0, self._clear_clipboard()
        if event.action == "print":
            # Containment for printing is cancelling the spooled job, already
            # done by _resolve_print_jobs. There is no file on disk to move.
            return 0, 0
        count = 0
        for path in event.paths:
            if self.store.quarantine(path, reason=reason) is not None:
                count += 1
        if not event.paths and event.action in {"file_copy", "cloud_upload", "file_access"}:
            logger.warning(
                "BLOCK decision for %s but no local path was recorded; nothing to quarantine",
                event.file_name or event.action,
            )
        return count, 0

    def _resolve_print_jobs(self, event: Event, response: str,
                            result: EnforcementResult) -> str | None:
        """Cancel or release the spooled jobs behind a print event.

        Returns "cancelled" if at least one job was killed, "released" if jobs
        were let through, or None if this event carries no spooler handles
        (which is the case for every non-print event, and for print events
        captured through the legacy drop folder).
        """
        jobs = (event.meta or {}).get("jobs") or []
        if not jobs:
            return None

        from src import printing  # imported lazily: no spooler cost in tests

        if response == "block" and self.enforcement_enabled:
            cancelled = 0
            for job in jobs:
                if printing.cancel_job(job.get("printer"), job.get("job_id")):
                    cancelled += 1
                    logger.warning(
                        "BLOCKED print job %s on %s: cancelled at the spooler",
                        job.get("job_id"), job.get("printer"),
                    )
                elif job.get("held"):
                    # Could not cancel it, so do not leave it paused forever.
                    printing.release_job(job.get("printer"), job.get("job_id"))
            result.print_jobs_cancelled += cancelled
            if cancelled:
                return "cancelled"
            logger.error(
                "BLOCK decision for print job(s) %s but the spooler refused to "
                "cancel; the document may still print",
                [j.get("job_id") for j in jobs],
            )
            return None

        released = 0
        for job in jobs:
            if job.get("held") and printing.release_job(job.get("printer"), job.get("job_id")):
                released += 1
        result.print_jobs_released += released
        return "released" if released else None

    @staticmethod
    def _clear_clipboard() -> int:
        """Best-effort clipboard wipe (pyperclip, tray build only)."""
        try:
            import pyperclip  # type: ignore

            pyperclip.copy("")
            logger.warning("BLOCKED clipboard content: clipboard cleared")
            return 1
        except Exception:  # noqa: BLE001 - optional dependency / headless session
            logger.info("Clipboard clear unavailable (pyperclip missing or no display)")
            return 0