"""Agent orchestrator: build collectors, enroll, poll, enrich, and ship events."""
from __future__ import annotations

import logging
import time
from collections import defaultdict, deque

from src.config import AgentConfig
from src.collectors.base import Collector
from src.collectors.clipboard import ClipboardCollector
from src.collectors.filesystem import FilesystemCollector
from src.collectors.limited import EmailCollector, PrintCollector
from src.collectors.printer import PrintSpoolerCollector
from src.collectors.usb import UsbCollector
from src.enforcement import Enforcer
from src.event import Event
from src.transport import ApiClient, TransportError

logger = logging.getLogger("agent")

# Filename hints used for a lightweight local sensitivity estimate. (A real
# deployment would classify content via the model; the agent avoids shipping full
# document text, so it estimates from the filename.)
_SENSITIVE_HINTS = ("payroll", "tax", "invoice", "statement", "bank", "salary", "financial", "client")


def _estimate_sensitivity(file_name: str | None) -> float:
    if not file_name:
        return 0.0
    lowered = file_name.lower()
    return 0.8 if any(h in lowered for h in _SENSITIVE_HINTS) else 0.0


def _merge_meta(group: list[Event]) -> dict:
    """Union the local-only handles of a burst (currently print spooler jobs)."""
    jobs = [job for ev in group for job in (ev.meta or {}).get("jobs", [])]
    return {"jobs": jobs} if jobs else {}


def aggregate_burst(events: list[Event]) -> list[Event]:
    """Collapse events from one poll cycle into per-(action, channel) bursts.

    The behaviour model treats `file_count` and `total_size_bytes` as volume
    signals — in training, anomalous activity averages ~117 files against ~3 for
    normal activity. Reporting each file as its own event pinned `file_count` to
    1 forever, so the model's strongest discriminator could never fire in
    production: copying 60 payroll files looked identical to opening one.

    Aggregating restores that signal, and matches how a person actually behaves
    (one deliberate action moving many files) rather than how the filesystem
    happens to report it.
    """
    if len(events) <= 1:
        return events

    groups: dict[tuple[str, str], list[Event]] = defaultdict(list)
    for ev in events:
        groups[(ev.action, ev.channel)].append(ev)

    merged: list[Event] = []
    for (action, channel), group in groups.items():
        if len(group) == 1:
            merged.append(group[0])
            continue
        first = group[0]
        names = [e.file_name for e in group if e.file_name]
        merged.append(
            Event(
                action=action,
                channel=channel,
                file_count=len(group),
                total_size_bytes=sum(e.total_size_bytes for e in group),
                # A burst is as sensitive as its most sensitive file.
                sensitivity_score=max(e.sensitivity_score for e in group),
                recent_sensitive_count=max(e.recent_sensitive_count for e in group),
                file_name=(f"{names[0]} (+{len(names) - 1} more)" if len(names) > 1
                           else (names[0] if names else None)),
                occurred_at=first.occurred_at,
                # Union of the burst's file metadata, so the server still
                # inventories every file even though they arrive as one event.
                files=[f for e in group for f in e.files],
                # Union of the burst's paths, so a BLOCK quarantines every file.
                paths=[p for e in group for p in e.paths],
                # Union of the burst's vetoable handles, so a BLOCK cancels
                # every spooled job in the burst, not just the first.
                meta=_merge_meta(group),
            )
        )
    return merged


class Agent:
    def __init__(self, config: AgentConfig, client: ApiClient | None = None,
                 enforcer: Enforcer | None = None):
        self.config = config
        self.client = client or ApiClient(config)
        self.enforcer = enforcer or Enforcer(
            enforcement_enabled=config.enforcement_enabled,
            notifications_enabled=config.notifications_enabled,
            quarantine_dir=config.quarantine_dir,
        )
        self.collectors: list[Collector] = self._build_collectors()
        self._buffer: list[Event] = []
        self._recent_sensitive: deque[float] = deque()
        self._last_heartbeat = 0.0

    def _build_collectors(self) -> list[Collector]:
        cfg = self.config
        collectors: list[Collector] = [
            FilesystemCollector(cfg.monitored_folders, cfg.cloud_folders,
                                hash_max_bytes=cfg.hash_max_bytes),
            UsbCollector(scan_contents=cfg.usb_scan_enabled,
                         extra_mounts=cfg.usb_extra_mounts,
                         max_files=cfg.usb_max_files,
                         hash_max_bytes=cfg.hash_max_bytes),
            ClipboardCollector(),
        ]
        if cfg.print_spooler_enabled:
            # Holding jobs is only meaningful when the agent is allowed to act
            # on a BLOCK; in monitor-only mode jobs are reported, never paused.
            collectors.append(PrintSpoolerCollector(
                hold_jobs=cfg.print_hold_enabled and cfg.enforcement_enabled,
                max_hold_seconds=cfg.print_max_hold_seconds,
            ))
        collectors += [
            PrintCollector(cfg.print_folder),
            EmailCollector(cfg.email_folder),
        ]
        active = [c for c in collectors if c.available]
        logger.info("Active collectors: %s", ", ".join(c.name for c in active) or "(none)")
        disabled = [c.name for c in collectors if not c.available]
        if disabled:
            logger.info("Disabled collectors (missing deps/config): %s", ", ".join(disabled))
        return collectors

    def _enrich(self, event: Event, now: float) -> Event:
        event.sensitivity_score = _estimate_sensitivity(event.file_name)
        if event.sensitivity_score >= 0.5:
            self._recent_sensitive.append(now)
        window_start = now - self.config.recent_window
        while self._recent_sensitive and self._recent_sensitive[0] < window_start:
            self._recent_sensitive.popleft()
        event.recent_sensitive_count = len(self._recent_sensitive)
        return event

    def collect(self) -> list[Event]:
        now = time.time()
        events: list[Event] = []
        for collector in self.collectors:
            if not collector.available:
                continue
            try:
                for ev in collector.poll():
                    events.append(self._enrich(ev, now))
            except Exception:  # pragma: no cover - a collector must never crash the agent
                logger.exception("Collector %s failed", collector.name)

        merged = aggregate_burst(events)
        if len(merged) < len(events):
            logger.info(
                "Aggregated %d file events into %d burst event(s)", len(events), len(merged)
            )
        return merged

    def flush(self) -> int:
        """Try to deliver buffered events; keep them buffered on failure.

        After a successful delivery, the backend's per-event decisions are
        enforced locally (quarantine on block, desktop notification on
        warn/alert/block). Fake/legacy clients without `last_decisions` simply
        produce no enforcement.
        """
        if not self._buffer:
            return 0
        sent = list(self._buffer)
        try:
            accepted = self.client.send_events(self._buffer)
            logger.info("Delivered %d events", accepted)
            self._buffer.clear()
        except TransportError as exc:
            logger.warning("Delivery failed, buffering %d events: %s", len(self._buffer), exc)
            return 0
        decisions = getattr(self.client, "last_decisions", None) or []
        if decisions:
            result = self.enforcer.apply(sent, decisions)
            if (result.quarantined or result.notified or result.clipboard_cleared
                    or result.print_jobs_cancelled):
                logger.info(
                    "Enforcement: %d file(s) quarantined, %d notification(s), "
                    "%d clipboard clear(s), %d print job(s) cancelled",
                    result.quarantined, result.notified, result.clipboard_cleared,
                    result.print_jobs_cancelled,
                )
        return accepted

    def tick(self) -> list[Event]:
        """One collect+deliver cycle. Returns the events collected this tick."""
        events = self.collect()
        self._buffer.extend(events)
        self.flush()
        self._maybe_heartbeat()
        return events

    def _maybe_heartbeat(self) -> None:
        now = time.time()
        if now - self._last_heartbeat >= self.config.heartbeat_interval:
            try:
                self.client.heartbeat()
                self._last_heartbeat = now
            except TransportError as exc:  # pragma: no cover
                logger.warning("Heartbeat failed: %s", exc)

    def run(self) -> None:  # pragma: no cover - long-running loop
        if not self.client.enrolled:
            self.client.enroll()
        logger.info("Agent running. Polling every %ss. Ctrl-C to stop.", self.config.poll_interval)
        try:
            while True:
                self.tick()
                time.sleep(self.config.poll_interval)
        except KeyboardInterrupt:
            logger.info("Shutting down; flushing %d buffered events.", len(self._buffer))
            self.flush()
        finally:
            self.release_held_jobs()

    def release_held_jobs(self) -> int:
        """Release any print jobs still paused awaiting a decision.

        Called on shutdown so stopping the agent can never leave a user with a
        permanently stuck print queue.
        """
        released = 0
        for collector in self.collectors:
            releaser = getattr(collector, "release_all", None)
            if callable(releaser):
                try:
                    released += releaser()
                except Exception:  # noqa: BLE001 - shutdown is best effort
                    logger.exception("Failed to release held jobs on %s", collector.name)
        return released
