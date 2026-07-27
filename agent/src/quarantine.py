"""Quarantine store for blocked files (stdlib only).

When the backend's policy decision for an event is BLOCK, the enforcement layer
moves the offending file(s) out of the monitored/cloud-sync folder into a
machine-wide quarantine directory. Moving the file is the containment: a
cloud-sync client can no longer upload what is no longer in its folder, and the
copy in the shared folder is gone.

Every quarantined file gets a manifest entry (JSON Lines) recording where it
came from, when, and why — so an administrator can review and restore false
positives with `python -m src.quarantine list|restore`.

Design notes:
- Quarantined copies are renamed ``<timestamp>__<original-name>`` to avoid
  collisions and to sort chronologically.
- On POSIX the quarantine directory is chmod 0700 and files 0600, so ordinary
  users cannot read exfiltrated-then-blocked sensitive data out of quarantine.
  On Windows the directory lives under %PROGRAMDATA%\\DLPAgent, which standard
  users cannot browse when the agent runs as a service.
- Restore refuses to overwrite an existing file at the original path.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from src.paths import data_dir

logger = logging.getLogger("agent.quarantine")

MANIFEST_NAME = "manifest.jsonl"


@dataclass
class QuarantineRecord:
    quarantined_name: str
    original_path: str
    quarantined_at: str
    reason: str
    size_bytes: int
    restored: bool = False

    def to_json(self) -> str:
        return json.dumps(self.__dict__, ensure_ascii=False)


class QuarantineStore:
    def __init__(self, directory: str | Path | None = None):
        self.dir = Path(directory) if directory else data_dir() / "quarantine"
        self.dir.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            try:
                os.chmod(self.dir, 0o700)
            except OSError:  # pragma: no cover - best effort on odd filesystems
                pass
        self.manifest = self.dir / MANIFEST_NAME

    # ---------------------------------------------------------------- write --
    def quarantine(self, path: str | Path, reason: str) -> QuarantineRecord | None:
        """Move `path` into quarantine. Returns the record, or None if the file
        vanished or could not be moved (never raises)."""
        src = Path(path)
        try:
            size = src.stat().st_size
        except OSError:
            logger.warning("Cannot quarantine %s: file no longer exists", src)
            return None

        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        target = self.dir / f"{stamp}__{src.name}"
        try:
            shutil.move(str(src), str(target))
        except OSError as exc:
            logger.error("Failed to quarantine %s: %s", src, exc)
            return None
        if os.name != "nt":
            try:
                os.chmod(target, 0o600)
            except OSError:  # pragma: no cover
                pass

        record = QuarantineRecord(
            quarantined_name=target.name,
            original_path=str(src),
            quarantined_at=dt.datetime.now(dt.timezone.utc).isoformat(),
            reason=reason,
            size_bytes=size,
        )
        self._append(record)
        logger.warning("BLOCKED and quarantined %s -> %s (%s)", src, target.name, reason)
        return record

    def _append(self, record: QuarantineRecord) -> None:
        try:
            with self.manifest.open("a", encoding="utf-8") as fh:
                fh.write(record.to_json() + "\n")
        except OSError as exc:  # pragma: no cover - manifest write is best effort
            logger.error("Failed to write quarantine manifest: %s", exc)

    # ----------------------------------------------------------------- read --
    def records(self) -> list[QuarantineRecord]:
        if not self.manifest.exists():
            return []
        out: list[QuarantineRecord] = []
        for line in self.manifest.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(QuarantineRecord(**json.loads(line)))
            except (ValueError, TypeError):
                logger.warning("Skipping corrupt manifest line: %s", line[:120])
        return out

    def latest_records(self) -> dict[str, QuarantineRecord]:
        """Manifest entries deduplicated by file name, keeping the newest —
        so a restored file's final state wins over its original entry."""
        latest: dict[str, QuarantineRecord] = {}
        for record in self.records():
            latest[record.quarantined_name] = record
        return latest

    # -------------------------------------------------------------- restore --
    def restore(self, quarantined_name: str) -> Path:
        """Move a quarantined file back to its original path. Raises on error
        (this is an operator-facing CLI action, not the agent loop)."""
        matches = [r for r in self.records() if r.quarantined_name == quarantined_name]
        if not matches:
            raise FileNotFoundError(f"No manifest entry for '{quarantined_name}'")
        record = matches[-1]
        src = self.dir / quarantined_name
        if not src.exists():
            raise FileNotFoundError(f"Quarantined file missing on disk: {src}")
        dest = Path(record.original_path)
        if dest.exists():
            raise FileExistsError(f"Refusing to overwrite existing file: {dest}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dest))
        if os.name != "nt":
            try:
                os.chmod(dest, 0o644)
            except OSError:  # pragma: no cover
                pass
        record.restored = True
        self._append(record)  # append-only manifest: the restore is a new entry
        logger.info("Restored %s -> %s", quarantined_name, dest)
        return dest


# --------------------------------------------------------------------- CLI --
def main(argv: list[str] | None = None) -> int:  # pragma: no cover - thin CLI
    import argparse

    parser = argparse.ArgumentParser(
        prog="python -m src.quarantine",
        description="Inspect and restore files quarantined by the DLP agent.",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="List quarantined files")
    p_restore = sub.add_parser("restore", help="Restore a quarantined file to its original path")
    p_restore.add_argument("name", help="Quarantined file name as shown by `list`")
    args = parser.parse_args(argv)

    store = QuarantineStore()
    if args.cmd == "list":
        records = [r for r in store.records() if not r.restored]
        if not records:
            print(f"Quarantine is empty ({store.dir})")
            return 0
        for r in records:
            print(f"{r.quarantined_name}\t{r.size_bytes}B\t{r.quarantined_at}\t{r.original_path}\t{r.reason}")
        return 0
    # restore
    dest = store.restore(args.name)
    print(f"Restored to {dest}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
