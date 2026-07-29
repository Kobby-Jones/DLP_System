"""Print collector backed by the real print spooler.

Emits a `print` event on the `printer` channel for every job that enters the
queue, so policies matching `destination: printer` finally have something to
match against. Compare `limited.PrintCollector`, which is kept for backwards
compatibility but only fires if a drop folder is configured and fed.

When `hold_jobs` is on, each newly-seen job is paused the moment it is detected
and the event carries the spooler handle. The enforcement layer then cancels the
job outright on a BLOCK decision, or releases it for anything else. That makes
printing the one channel where the agent prevents the exfiltration instead of
containing it afterwards - at the cost of up to one poll interval of latency on
every print.

Safety valve: a job held longer than `max_hold_seconds` is released regardless.
If the server is unreachable, or the agent is stopped mid-cycle, the user's
document still prints rather than sitting paused forever.
"""
from __future__ import annotations

import logging
import time

from src import printing
from src.collectors.base import Collector
from src.event import Event

logger = logging.getLogger("agent.collectors.printer")

DEFAULT_MAX_HOLD_SECONDS = 60.0


class PrintSpoolerCollector(Collector):
    name = "print_spooler"

    def __init__(self, hold_jobs: bool = False,
                 max_hold_seconds: float = DEFAULT_MAX_HOLD_SECONDS):
        self.hold_jobs = hold_jobs
        self.max_hold_seconds = max_hold_seconds
        self._spooler = printing.get_spooler()
        self.available = bool(getattr(self._spooler, "available", False))
        # (printer, job_id) -> held-at timestamp (or None when not held)
        self._seen: dict[tuple[str, object], float | None] = {}
        if self.available:
            # Prime with whatever is already queued so a backlog from before the
            # agent started is not reported as fresh printing activity.
            for job in self._safe_list():
                self._seen[(job["printer"], job["job_id"])] = None
            logger.info("Print spooler monitoring active (hold=%s)", self.hold_jobs)

    def _safe_list(self) -> list[dict]:
        try:
            return self._spooler.list_jobs()
        except Exception:  # noqa: BLE001 - never crash the poll loop
            logger.exception("Listing print jobs failed")
            return []

    def poll(self) -> list[Event]:
        if not self.available:
            return []
        now = time.time()
        jobs = self._safe_list()
        live = {(job["printer"], job["job_id"]) for job in jobs}

        # Forget jobs that have left the queue (printed, cancelled elsewhere).
        for key in list(self._seen):
            if key not in live:
                self._seen.pop(key, None)

        events: list[Event] = []
        for job in jobs:
            key = (job["printer"], job["job_id"])
            if key in self._seen:
                self._release_if_stale(job, key, now)
                continue

            held = False
            if self.hold_jobs:
                held = self._spooler.pause(job["printer"], job["job_id"])
                if not held:
                    logger.warning(
                        "Could not hold print job %s on %s; it will print before "
                        "the server's decision arrives",
                        job["job_id"], job["printer"],
                    )
            self._seen[key] = now if held else None

            document = job.get("document") or "(untitled document)"
            size = int(job.get("size") or 0)
            events.append(
                Event(
                    action="print",
                    channel="printer",
                    total_size_bytes=size,
                    file_name=document,
                    # A print job is a file leaving the organisation even though
                    # it has no path on disk; inventory it by name so it counts
                    # towards the server's scanned-file total.
                    files=[{"name": document, "hash": None, "size": size}],
                    meta={"jobs": [{
                        "printer": job["printer"],
                        "job_id": job["job_id"],
                        "held": held,
                    }]},
                )
            )
            logger.info(
                "Print job detected: '%s' on %s (%d pages, %d bytes, held=%s)",
                document, job["printer"], job.get("pages") or 0, size, held,
            )
        return events

    def _release_if_stale(self, job: dict, key, now: float) -> None:
        """Never let a held job outlive the decision it is waiting for."""
        held_at = self._seen.get(key)
        if held_at is None or (now - held_at) < self.max_hold_seconds:
            return
        logger.warning(
            "Releasing print job %s on %s after %.0fs with no decision from the "
            "server (fail-open so the user is not left unable to print)",
            job["job_id"], job["printer"], now - held_at,
        )
        self._spooler.resume(job["printer"], job["job_id"])
        self._seen[key] = None

    def release_all(self) -> int:
        """Release every job this collector is still holding. Called on shutdown."""
        released = 0
        for (printer, job_id), held_at in list(self._seen.items()):
            if held_at is None:
                continue
            if self._spooler.resume(printer, job_id):
                released += 1
            self._seen[(printer, job_id)] = None
        if released:
            logger.info("Released %d held print job(s) on shutdown", released)
        return released
