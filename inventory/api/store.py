"""The live drawer file, held in memory.

The app has one DrawerStore. It

- reads the file at start, and again whenever its size, time or inode changes. That
  is checked on every request that reads or changes the drawer, and at no other time:
  nothing polls the file, and /api/health uses what's in memory, so an idle app leaves
  the NAS alone. A file replaced by hand (an outside edit, such as a restored backup)
  shows on the next request;
- waits up to `settle_s` for a file it catches half-written, because a file copied in
  by hand is written in place;
- makes every change through inventory.layout.ops, and refuses it if the caller's
  ETag is stale or the file on disk already breaks the rules (read-only mode);
- works out what's derived from the drawer, and the moves that would improve it, once
  per version of the file;
- backs up the previous version before each change it saves, and whenever it notices
  an outside edit;
- logs one line per change and tells live-update subscribers, about its own changes
  and about any outside edit a request notices.

Everything that reads or writes the file holds one lock, so the API's worker threads
never interleave. Improve has a lock of its own: it takes long enough that nothing else
should wait behind it.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from ..layout import derive, improve, model, ops, validate
from . import backups
from .drawer import DrawerSnapshot, read_drawer, signature

log = logging.getLogger("drawer")

Source = Literal["app", "outside"]

QUEUE_SIZE = 16  # pending events per subscriber; the oldest are dropped beyond this


class StoreError(Exception):
    pass


class Unavailable(StoreError):
    """The file is missing or can't be read, so there is nothing to change."""

    def __init__(self, snapshot: DrawerSnapshot) -> None:
        super().__init__(snapshot.detail or snapshot.state)
        self.snapshot = snapshot


class Stale(StoreError):
    """The caller's ETag isn't the current one: someone else changed the drawer."""

    def __init__(self, etag: str) -> None:
        super().__init__("The drawer has changed since you loaded it. Reload and try again.")
        self.etag = etag


class ReadOnly(StoreError):
    """The file on disk breaks the rules; it must be fixed before the app changes it."""

    def __init__(self, issues: list[validate.Issue]) -> None:
        super().__init__(
            "The drawer file breaks the rules, so nothing can be changed here until it's fixed."
        )
        self.issues = issues


class SaveFailed(StoreError):
    """A backup or the drawer file couldn't be written. The drawer is unchanged."""


@dataclass(frozen=True)
class Event:
    """The drawer file changed: by the app, or by someone else."""

    etag: str | None
    state: str
    source: Source
    summary: str | None  # the change log line, for the app's own changes
    at: datetime

    def to_dict(self) -> dict[str, Any]:
        return {
            "etag": self.etag,
            "state": self.state,
            "source": self.source,
            "summary": self.summary,
            "at": self.at.isoformat(timespec="seconds"),
        }


@dataclass(frozen=True)
class Applied:
    change: ops.Change
    etag: str  # the file's ETag afterwards (unchanged if nothing was saved)
    saved: bool
    backup: Path | None = None


class DrawerStore:
    def __init__(
        self,
        path: Path,
        backup_dir: Path,
        *,
        retention_days: int = 365,
        settle_s: float = 1.0,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        self.path = path
        self.backup_dir = backup_dir
        self.retention_days = retention_days
        self.settle_s = settle_s
        self._clock = clock  # local time, for backup names
        self._lock = threading.RLock()
        # None in a queue means "stop": the app is shutting down.
        self._subscribers: dict[asyncio.Queue[Event | None], asyncio.AbstractEventLoop] = {}
        self._derived: tuple[DrawerSnapshot, dict[str, Any] | None] | None = None
        self._improve_lock = threading.Lock()
        self._improved: tuple[DrawerSnapshot, dict[str, Any]] | None = None
        self._snap = self._read()
        self._prune_quietly()

    # ---- reading ---------------------------------------------------------------------

    @property
    def snapshot(self) -> DrawerSnapshot:
        """The version in memory, without checking the file."""
        return self._snap

    def current(self) -> DrawerSnapshot:
        """The latest version: checks the file first, so an outside edit shows at once."""
        self.refresh()
        return self._snap

    def refresh(self) -> bool:
        """Read the file again if it changed on disk. True if its content or state changed."""
        with self._lock:
            if signature(self.path) == self._snap.signature:
                return False
            previous, snap = self._snap, self._read()
            if snap.etag == previous.etag and snap.state == previous.state:
                self._snap = replace(previous, signature=snap.signature)  # touched, same bytes
                return False
            self._snap = snap
            backup = None
            if previous.raw is not None and previous.document is not None:
                try:
                    backup = backups.write(self.backup_dir, previous.raw, self._clock())
                except OSError as e:
                    log.warning("couldn't back up the previous version: %s", e.strerror or e)
                self._prune_quietly()
            kept = f"; previous version in {backup.name}" if backup else ""
            log.info("outside edit: %s%s", snap.describe(), kept)
            self._notify(snap, "outside", None)
            return True

    def derived(self, snap: DrawerSnapshot) -> dict[str, Any] | None:
        """inventory.layout.derive for a snapshot, worked out once per version. None if
        the file is too broken to work anything out."""
        with self._lock:
            if self._derived is None or self._derived[0] is not snap:
                doc = snap.document
                ok = doc is not None and not validate.check_shape(doc)
                self._derived = (snap, derive.derive(doc) if doc is not None and ok else None)
            return self._derived[1]

    def improved(self, snap: DrawerSnapshot) -> dict[str, Any]:
        """inventory.layout.improve for a snapshot whose drawer passes the rules, as
        plain data, worked out once per version. Two requests at once work it out once:
        the second waits for the first. Reads and changes don't wait, because this
        holds its own lock, not the file's."""
        with self._improve_lock:
            if self._improved is None or self._improved[0] is not snap:
                doc = snap.document
                assert doc is not None
                total, moves = improve.improve(doc)
                # kept as plain data: each move carries a whole changed drawer
                answer = improve.to_dict(total, moves, model.Drawer(doc))
                self._improved = (snap, answer)
            return self._improved[1]

    def _read(self) -> DrawerSnapshot:
        snap = read_drawer(self.path)
        deadline = time.monotonic() + self.settle_s
        while snap.half_written and time.monotonic() < deadline:
            time.sleep(0.05)
            snap = read_drawer(self.path)
        return snap

    # ---- changing --------------------------------------------------------------------

    def apply(
        self,
        change: Callable[[dict[str, Any]], ops.Change],
        *,
        if_match: str | None,
        dry_run: bool = False,
    ) -> Applied:
        """Make a change with a function from inventory.layout.ops, then back up the old
        file and save the new one.

        `if_match` is the ETag the caller last saw; None or "*" skips the check. Errors
        from ops pass through unchanged. A dry run, or a change that changes nothing,
        saves nothing.
        """
        with self._lock:
            self.refresh()
            snap = self._snap
            if snap.document is None or snap.etag is None or snap.raw is None:
                raise Unavailable(snap)
            if if_match not in (None, "*") and if_match != snap.etag:
                raise Stale(snap.etag)
            if snap.errors:
                raise ReadOnly(snap.errors)
            result = change(snap.document)
            if dry_run or _same(result.data, snap.document):
                return Applied(result, snap.etag, saved=False)
            try:
                backup = backups.write(self.backup_dir, snap.raw, self._clock())
            except OSError as e:
                raise SaveFailed(
                    f"Couldn't save a backup in {self.backup_dir}, so nothing was changed: "
                    f"{e.strerror or e}"
                ) from e
            try:
                model.save(result.data, self.path)
            except OSError as e:
                raise SaveFailed(f"Couldn't save {self.path}: {e.strerror or e}") from e
            self._snap = self._read()
            log.info("%s", result.summary)
            self._prune_quietly()
            self._notify(self._snap, "app", result.summary)
            return Applied(result, self._snap.etag or "", saved=True, backup=backup)

    # ---- backups ---------------------------------------------------------------------

    def prune(self) -> list[Path]:
        """Delete backups older than the retention period."""
        removed = backups.prune(self.backup_dir, self.retention_days, self._clock())
        if removed:
            n = len(removed)
            log.info(
                "removed %d backup%s older than %d days", n, "s" * (n != 1), self.retention_days
            )
        return removed

    def _prune_quietly(self) -> None:
        try:
            self.prune()
        except OSError as e:
            log.warning("couldn't remove old backups: %s", e.strerror or e)

    # ---- live updates ----------------------------------------------------------------

    def subscribe(self) -> asyncio.Queue[Event | None]:
        """A queue that gets an Event whenever the file changes, and None when the app
        is shutting down. Call from the event loop."""
        queue: asyncio.Queue[Event | None] = asyncio.Queue(maxsize=QUEUE_SIZE)
        with self._lock:
            self._subscribers[queue] = asyncio.get_running_loop()
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Event | None]) -> None:
        with self._lock:
            self._subscribers.pop(queue, None)

    def close(self) -> None:
        """Tell every subscriber to stop, so open live-update streams end and shutdown
        doesn't wait for them. Safe to call from a signal handler."""
        self._send(None)

    def _notify(self, snap: DrawerSnapshot, source: Source, summary: str | None) -> None:
        self._send(Event(snap.etag, snap.state, source, summary, datetime.now(UTC)))

    def _send(self, event: Event | None) -> None:
        for queue, loop in list(self._subscribers.items()):
            try:
                loop.call_soon_threadsafe(_offer, queue, event)
            except RuntimeError:  # that subscriber's event loop has closed
                self._subscribers.pop(queue, None)


def _offer(queue: asyncio.Queue[Event | None], event: Event | None) -> None:
    """Queue an event, dropping the oldest if the subscriber has fallen behind: each
    event only means "fetch the drawer again"."""
    if queue.full():
        with contextlib.suppress(asyncio.QueueEmpty):
            queue.get_nowait()
    queue.put_nowait(event)


def _same(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """The same drawer, apart from the date it was last updated."""
    return {**a, "updated": None} == {**b, "updated": None}
