"""Dated copies of the drawer file, the app's only history.

Before every change the app makes, and whenever it notices an outside edit, the
previous version is copied byte for byte to

    BACKUP_DIR/drawer-2026-12-09T18-41-05.json

in local time (the container's TZ). Two in the same second get `-2`, `-3` and
so on. Backups older than the retention period are deleted; nothing else in the
folder is touched.
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from pathlib import Path

__all__ = ["STAMP", "prune", "write"]

STAMP = "%Y-%m-%dT%H-%M-%S"
_NAME_RE = re.compile(r"^drawer-(\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2})(?:-\d+)?\.json$")


def write(folder: Path, raw: bytes, now: datetime) -> Path:
    """Save `raw` as a new backup and return its path. Never overwrites one."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = now.strftime(STAMP)
    n = 1
    while True:
        path = folder / (f"drawer-{stamp}.json" if n == 1 else f"drawer-{stamp}-{n}.json")
        try:
            with open(path, "xb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            return path
        except FileExistsError:
            n += 1


def prune(folder: Path, keep_days: int, now: datetime) -> list[Path]:
    """Delete backups older than `keep_days`; return what was deleted."""
    cutoff = now - timedelta(days=keep_days)
    removed = []
    try:
        names = sorted(os.listdir(folder))
    except FileNotFoundError:
        return []
    for name in names:
        m = _NAME_RE.match(name)
        if m and datetime.strptime(m.group(1), STAMP) < cutoff:
            path = folder / name
            path.unlink(missing_ok=True)
            removed.append(path)
    return removed
