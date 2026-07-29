"""Shared scanning helpers used by the filesystem and USB collectors.

Both collectors do the same thing over different roots: snapshot a tree, diff it
against the previous snapshot, and describe the files behind each change. That
description is what lets the server keep a file inventory (the dashboard's
"Files scanned" figure) and what lets enforcement quarantine the right paths.

Only metadata leaves the workstation — name, size and a content hash. File
contents are never read into an event, matching the privacy design of the rest
of the agent.
"""
from __future__ import annotations

import hashlib
import logging
import os

logger = logging.getLogger("agent.scan")

# Files larger than this are inventoried by name/size but not hashed: reading a
# 4 GB archive every poll cycle would make the agent the performance problem it
# is meant to detect.
DEFAULT_HASH_MAX_BYTES = 20 * 1024 * 1024
# Upper bound on files tracked per root, so plugging in a 2 TB drive full of
# media does not stall the poll loop or exhaust memory.
DEFAULT_MAX_FILES = 20_000

_HASH_CHUNK = 1024 * 1024

# Snapshot entry: path -> (mtime, size)
Snapshot = dict


def snapshot(roots, max_files: int = DEFAULT_MAX_FILES) -> dict[str, tuple[float, int]]:
    """Map every file under `roots` to its (mtime, size).

    Never raises: a root that disappears mid-walk (a USB stick pulled out
    during a scan is the normal case) simply contributes nothing.
    """
    state: dict[str, tuple[float, int]] = {}
    truncated = False
    for root in roots:
        try:
            if not os.path.isdir(root):
                continue
            for dirpath, _dirs, files in os.walk(root, onerror=lambda _e: None):
                for name in files:
                    if len(state) >= max_files:
                        truncated = True
                        break
                    path = os.path.join(dirpath, name)
                    try:
                        st = os.stat(path)
                    except OSError:
                        continue
                    state[path] = (st.st_mtime, st.st_size)
                if truncated:
                    break
        except OSError:  # pragma: no cover - defensive, os.walk already swallows
            continue
        if truncated:
            logger.warning(
                "Scan of %s stopped at the %d-file limit; raise usb_max_files "
                "if this drive must be tracked in full",
                root, max_files,
            )
            break
    return state


def sha256_of(path: str, max_bytes: int = DEFAULT_HASH_MAX_BYTES) -> str | None:
    """Content hash of `path`, or None if it is too large / unreadable."""
    try:
        if os.path.getsize(path) > max_bytes:
            return None
        digest = hashlib.sha256()
        with open(path, "rb") as fh:
            while True:
                chunk = fh.read(_HASH_CHUNK)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()
    except (OSError, ValueError):
        # Locked by another process, deleted mid-read, or on a drive that was
        # just unplugged. The file is still inventoried, just without a hash.
        return None


def file_meta(path: str, size: int, hash_max_bytes: int = DEFAULT_HASH_MAX_BYTES) -> dict:
    """Metadata describing one file behind an event (never its contents)."""
    return {
        "name": os.path.basename(path),
        "hash": sha256_of(path, hash_max_bytes),
        "size": size,
    }
