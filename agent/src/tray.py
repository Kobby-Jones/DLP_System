"""System-tray application.

Runs in the logged-in user's session with a status icon and menu — no terminal
window. Unlike the service it starts only after login and the user can quit it,
so it is the demonstration-friendly option rather than the enforcement one.

It is also the *more* capable option for clipboard monitoring: a service running
as LOCAL SYSTEM has no access to the interactive desktop's clipboard, whereas
this runs inside the user's session.

Requires pystray and Pillow (`pip install pystray pillow`).
"""
from __future__ import annotations

import logging
import sys
import webbrowser

from src.runner import AgentRunner

try:
    import pystray
    from PIL import Image, ImageDraw

    _HAS_TRAY = True
except ImportError:  # pragma: no cover - optional dependency
    _HAS_TRAY = False

logger = logging.getLogger("agent.tray")


def _make_icon(colour: str = "#2563eb") -> "Image.Image":
    """Draw a simple shield icon so no image file has to ship with the exe."""
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon(
        [(32, 4), (58, 16), (58, 34), (32, 60), (6, 34), (6, 16)],
        fill=colour,
        outline="#1e3a8a",
    )
    d.line([(20, 32), (29, 42), (45, 22)], fill="white", width=6)
    return img


def run() -> None:
    if not _HAS_TRAY:
        print(
            "The tray application requires:\n    pip install pystray pillow",
            file=sys.stderr,
        )
        raise SystemExit(1)

    runner = AgentRunner()
    runner.start()

    def status_text(_item=None) -> str:
        return runner.status

    def detail_text(_item=None) -> str:
        return f"Device: {runner.agent.client.device_id or 'not enrolled'}"

    def buffered_text(_item=None) -> str:
        n = runner.buffered_events
        return "All events delivered" if n == 0 else f"{n} event(s) queued"

    def open_dashboard(_icon=None, _item=None) -> None:
        webbrowser.open(runner.config.backend_url)

    def open_log(_icon=None, _item=None) -> None:
        if runner.log_file:
            webbrowser.open(runner.log_file.as_uri())

    def quit_app(icon, _item=None) -> None:
        logger.info("Quit requested from tray menu")
        runner.stop()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem(status_text, None, enabled=False),
        pystray.MenuItem(detail_text, None, enabled=False),
        pystray.MenuItem(buffered_text, None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Open dashboard", open_dashboard),
        pystray.MenuItem("View log file", open_log),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", quit_app),
    )

    icon = pystray.Icon("dlp_agent", _make_icon(), "DLP Endpoint Agent", menu)
    icon.run()


if __name__ == "__main__":
    run()
