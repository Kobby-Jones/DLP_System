"""Windows Service wrapper.

Running as a service is what makes the agent a real control rather than an
opt-in program: it starts before any user logs in, survives logout, restarts
after a crash, and a standard (non-administrator) user cannot stop it.

Install/uninstall is normally done through packaging/install-agent.bat, which
calls this module. Requires pywin32 (`pip install pywin32`).

    python -m src.service install
    python -m src.service start | stop | remove
"""
from __future__ import annotations

import logging
import sys

from src.runner import AgentRunner

try:
    import servicemanager
    import win32event
    import win32service
    import win32serviceutil

    _HAS_PYWIN32 = True
except ImportError:  # pragma: no cover - non-Windows or pywin32 absent
    _HAS_PYWIN32 = False

logger = logging.getLogger("agent.service")

SERVICE_NAME = "DLPAgent"
SERVICE_DISPLAY_NAME = "DLP Endpoint Agent"
SERVICE_DESCRIPTION = (
    "Monitors document handling on this workstation and reports activity to the "
    "Data Loss Prevention server."
)

if _HAS_PYWIN32:

    class DLPAgentService(win32serviceutil.ServiceFramework):
        _svc_name_ = SERVICE_NAME
        _svc_display_name_ = SERVICE_DISPLAY_NAME
        _svc_description_ = SERVICE_DESCRIPTION

        def __init__(self, args):
            super().__init__(args)
            self._stop_event = win32event.CreateEvent(None, 0, 0, None)
            self.runner: AgentRunner | None = None

        def SvcStop(self):  # noqa: N802 - required by the framework
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
            if self.runner:
                self.runner.stop()
            win32event.SetEvent(self._stop_event)

        def SvcDoRun(self):  # noqa: N802 - required by the framework
            servicemanager.LogMsg(
                servicemanager.EVENTLOG_INFORMATION_TYPE,
                servicemanager.PYS_SERVICE_STARTED,
                (self._svc_name_, ""),
            )
            try:
                self.runner = AgentRunner()
                self.runner.start()
                win32event.WaitForSingleObject(self._stop_event, win32event.INFINITE)
            except Exception:  # noqa: BLE001
                logger.exception("Service failed to start")
                raise


def main() -> None:
    if not _HAS_PYWIN32:
        print(
            "This command requires Windows with pywin32 installed:\n"
            "    pip install pywin32\n"
            "On macOS use a launchd plist; on Linux a systemd unit "
            "(see agent/deployment/).",
            file=sys.stderr,
        )
        raise SystemExit(1)

    if len(sys.argv) == 1:
        # Invoked by the Service Control Manager.
        servicemanager.Initialize()
        servicemanager.PrepareToHostSingle(DLPAgentService)
        servicemanager.StartServiceCtrlDispatcher()
    else:
        win32serviceutil.HandleCommandLine(DLPAgentService)


if __name__ == "__main__":
    main()
