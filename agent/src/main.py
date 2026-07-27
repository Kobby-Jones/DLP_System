"""Console entrypoint (development / manual runs).

For deployed workstations use the Windows Service (src.service) or the tray
application (src.tray) instead — see agent/README.md.
"""
from __future__ import annotations

from src.runner import AgentRunner


def main() -> None:
    AgentRunner().run_forever()


if __name__ == "__main__":
    main()
