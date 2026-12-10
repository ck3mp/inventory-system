"""Read drawer.json and work out what state it is in.

The store (store.py) keeps the latest snapshot in memory and reads the file
again only when its size or time changes.

States:
    ok          parsed, and the layout rules pass (warnings allowed)
    invalid     parsed, but the rules report errors (the app goes read-only)
    missing     no file at the configured path
    unreadable  the file exists but can't be read or isn't a JSON object
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from ..layout import model, validate

State = Literal["ok", "invalid", "missing", "unreadable"]

# What changes when the file is replaced or written: size, time and inode.
Signature = tuple[int, int, int]


def signature(path: Path) -> Signature | None:
    """The file's size, modification time and inode, or None if it isn't there."""
    try:
        st = path.stat()
    except FileNotFoundError:
        return None
    return (st.st_size, st.st_mtime_ns, st.st_ino)


@dataclass(frozen=True)
class DrawerSnapshot:
    path: Path
    state: State
    read_at: datetime
    etag: str | None = None  # SHA-256 of the file's bytes
    document: dict[str, Any] | None = None
    issues: list[validate.Issue] = field(default_factory=list)
    detail: str | None = None  # why it is missing, unreadable or invalid
    raw: bytes | None = field(default=None, repr=False, compare=False)  # the file as read
    signature: Signature | None = None  # taken just before reading

    @property
    def half_written(self) -> bool:
        """Read but not parsed: maybe caught in the middle of an in-place write."""
        return self.state == "unreadable" and self.raw is not None

    @property
    def errors(self) -> list[validate.Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> list[validate.Issue]:
        return [i for i in self.issues if i.level == "warning"]

    def summary(self) -> dict[str, Any] | None:
        """Counts for the health line and the placeholder page; None if the
        document's shape is too broken to count."""
        if self.document is None or validate.check_shape(self.document):
            return None
        dr = model.Drawer(self.document)
        return {
            "bins": len(self.document["bins"]),
            "placed": len(dr.placed),
            "unplaced": len(dr.unplaced),
            "volume_used": dr.volume_used(),
            "volume_total": dr.cols * dr.rows * dr.levels,
            "free_cells": len(dr.free_cells()),
            "grid": {"cols": dr.cols, "rows": dr.rows, "levels": dr.levels},
        }

    def describe(self) -> str:
        """One line for the log, e.g. `ok, 69 bins, 0 errors, 1 warning`."""
        if self.document is None:
            return f"{self.state}: {self.detail}"
        s = self.summary()
        bins = f", {s['bins']} bins" if s else ""
        e, w = len(self.errors), len(self.warnings)
        text = f"{self.state}{bins}, {e} error{'s' * (e != 1)}, {w} warning{'s' * (w != 1)}"
        return f"{text} ({self.detail})" if self.detail else text


def read_drawer(path: Path) -> DrawerSnapshot:
    now = datetime.now(UTC)
    sig = signature(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return DrawerSnapshot(path, "missing", now, detail=f"No drawer file at {path}")
    except OSError as e:
        detail = f"Cannot read {path}: {e.strerror or e}"
        return DrawerSnapshot(path, "unreadable", now, detail=detail, signature=sig)

    etag = hashlib.sha256(raw).hexdigest()

    def unreadable(detail: str) -> DrawerSnapshot:
        return DrawerSnapshot(path, "unreadable", now, etag, detail=detail, raw=raw, signature=sig)

    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return unreadable(f"Not valid JSON: {e}")
    if not isinstance(document, dict):
        return unreadable("Not a JSON object")

    issues = validate.check(document)  # reports a badly shaped file, never raises
    state: State = "invalid" if any(i.level == "error" for i in issues) else "ok"
    return DrawerSnapshot(path, state, now, etag, document, issues, raw=raw, signature=sig)
