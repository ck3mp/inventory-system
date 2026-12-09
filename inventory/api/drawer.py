"""Read drawer.json and work out what state it is in, for the API.

For now the file is read on every request; it is small. Phase 4 replaces this
with a store that watches the file, keeps it in memory, takes backups and
handles writes.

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

# What a badly hand-edited file can make the rules code trip over. Phase 3
# makes validate.check report these as issues instead.
_DATA_ERRORS = (KeyError, TypeError, AttributeError, ValueError, IndexError)


@dataclass(frozen=True)
class DrawerSnapshot:
    path: Path
    state: State
    read_at: datetime
    etag: str | None = None  # SHA-256 of the file's bytes
    document: dict[str, Any] | None = None
    issues: list[validate.Issue] = field(default_factory=list)
    detail: str | None = None  # why it is missing, unreadable or invalid

    @property
    def errors(self) -> list[validate.Issue]:
        return [i for i in self.issues if i.level == "error"]

    @property
    def warnings(self) -> list[validate.Issue]:
        return [i for i in self.issues if i.level == "warning"]

    def summary(self) -> dict[str, Any] | None:
        """Counts for the health line and the placeholder page; None if the
        document is too broken to count."""
        if self.document is None:
            return None
        try:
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
        except _DATA_ERRORS:
            return None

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
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return DrawerSnapshot(path, "missing", now, detail=f"No drawer file at {path}")
    except OSError as e:
        detail = f"Cannot read {path}: {e.strerror or e}"
        return DrawerSnapshot(path, "unreadable", now, detail=detail)

    etag = hashlib.sha256(raw).hexdigest()
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        return DrawerSnapshot(path, "unreadable", now, etag, detail=f"Not valid JSON: {e}")
    if not isinstance(document, dict):
        return DrawerSnapshot(path, "unreadable", now, etag, detail="Not a JSON object")

    try:
        issues = validate.check(document)
    except _DATA_ERRORS as e:
        detail = f"The rules check could not read this file ({type(e).__name__}: {e})"
        return DrawerSnapshot(path, "invalid", now, etag, document, detail=detail)
    state: State = "invalid" if any(i.level == "error" for i in issues) else "ok"
    return DrawerSnapshot(path, state, now, etag, document, issues)
