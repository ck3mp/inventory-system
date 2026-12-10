"""The drawer store: outside edits, half-written files, changes, backups and events."""

import asyncio
import hashlib
import json
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from inventory.api import store as store_module
from inventory.api.store import (
    QUEUE_SIZE,
    DrawerStore,
    Event,
    ReadOnly,
    SaveFailed,
    Stale,
    Unavailable,
    _offer,
)
from inventory.layout import model, ops
from tests.drawers import FIXTURE, bin_, edit_outside, later

NOW = datetime(2026, 12, 9, 18, 41, 5)


@pytest.fixture
def path(tmp_path) -> Path:
    p = tmp_path / "drawer.json"
    p.write_bytes(FIXTURE.read_bytes())
    return p


def store_for(path: Path, **kw) -> DrawerStore:
    kw.setdefault("clock", lambda: NOW)
    kw.setdefault("settle_s", 0.3)
    return DrawerStore(path, path.parent / "backups", **kw)


def backups_of(path: Path) -> list[Path]:
    folder = path.parent / "backups"
    return sorted(folder.iterdir()) if folder.exists() else []


def set_usage(code: str, usage: int):
    return lambda data: bin_(data, code).update(usage=usage)


# ---- reading ------------------------------------------------------------------------------


def test_the_file_is_read_at_the_start(path):
    s = store_for(path)
    assert s.snapshot.state == "ok"
    assert s.snapshot.etag == hashlib.sha256(path.read_bytes()).hexdigest()
    assert backups_of(path) == []


def test_an_unchanged_file_is_not_read_again(path, monkeypatch):
    s = store_for(path)
    reads = []
    monkeypatch.setattr(store_module, "read_drawer", lambda p: reads.append(p))
    assert s.refresh() is False
    assert s.current() is s.snapshot
    assert reads == []


def test_an_outside_edit_is_picked_up_and_the_old_version_kept(path, caplog):
    caplog.set_level("INFO", logger="drawer")
    s = store_for(path)
    old = path.read_bytes()
    edit_outside(path, set_usage("B1", 2))
    assert s.refresh() is True
    assert bin_(s.snapshot.document, "B1")["usage"] == 2
    [backup] = backups_of(path)
    assert backup.name == "drawer-2026-12-09T18-41-05.json"
    assert backup.read_bytes() == old
    assert "outside edit: ok, 36 bins, 0 errors, 1 warning" in caplog.text
    assert "previous version in drawer-2026-12-09T18-41-05.json" in caplog.text


def test_a_touch_without_a_change_is_ignored(path):
    s = store_for(path)
    later(path)
    assert s.refresh() is False
    assert backups_of(path) == []
    assert s.refresh() is False  # and the new time is remembered


def test_a_half_written_file_is_waited_for(path):
    s = store_for(path, settle_s=2.0)
    data = model.load(path)
    bin_(data, "B1")["usage"] = 2
    full = json.dumps(data, indent=2).encode()
    path.write_bytes(full[:300])  # caught in the middle of an in-place write

    def finish():
        time.sleep(0.2)
        path.write_bytes(full)

    writer = threading.Thread(target=finish)
    writer.start()
    try:
        assert s.refresh() is True
    finally:
        writer.join()
    assert s.snapshot.state == "ok"
    assert bin_(s.snapshot.document, "B1")["usage"] == 2


def test_a_file_that_stays_broken_is_reported(path):
    s = store_for(path, settle_s=0.2)
    path.write_text('{"bins": [', encoding="utf-8")
    started = time.monotonic()
    assert s.refresh() is True
    assert time.monotonic() - started >= 0.2
    assert s.snapshot.state == "unreadable"
    assert s.snapshot.detail.startswith("Not valid JSON")


def test_a_missing_file_and_then_one_that_appears(tmp_path, path):
    target = tmp_path / "later.json"
    s = store_for(target)
    assert s.snapshot.state == "missing"
    assert s.refresh() is False
    target.write_bytes(path.read_bytes())
    assert s.refresh() is True
    assert s.snapshot.state == "ok"
    assert backups_of(target) == []  # there was nothing before


def test_a_deleted_file_is_reported_and_its_last_version_kept(path):
    s = store_for(path)
    old = path.read_bytes()
    path.unlink()
    assert s.refresh() is True
    assert s.snapshot.state == "missing"
    assert [b.read_bytes() for b in backups_of(path)] == [old]


def test_derived_data_is_worked_out_once_per_version(path):
    s = store_for(path)
    first = s.derived(s.snapshot)
    assert first is not None and first["counts"]["bins"] == 36
    assert s.derived(s.snapshot) is first
    s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 2}), if_match=None)
    assert s.derived(s.snapshot) is not first


def test_improve_is_worked_out_once_per_version(path, monkeypatch):
    calls = []
    real = store_module.improve.improve
    monkeypatch.setattr(store_module.improve, "improve", lambda data: calls.append(1) or real(data))
    s = store_for(path)
    first = s.improved(s.snapshot)
    assert first["total"] == pytest.approx(511.75) and first["moves"][0]["code"] == "U3"
    assert s.improved(s.current()) is first and len(calls) == 1
    s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 2}), if_match=s.snapshot.etag)
    assert s.improved(s.snapshot)["total"] != first["total"] and len(calls) == 2


def test_two_requests_for_improve_at_once_work_it_out_once(path, monkeypatch):
    calls = []
    working, carry_on = threading.Event(), threading.Event()
    real = store_module.improve.improve

    def slow(data):
        calls.append(1)
        working.set()
        carry_on.wait(5)
        return real(data)

    monkeypatch.setattr(store_module.improve, "improve", slow)
    s = store_for(path)
    answers = []
    threads = [
        threading.Thread(target=lambda: answers.append(s.improved(s.snapshot))) for _ in range(2)
    ]
    for t in threads:
        t.start()
    assert working.wait(5)
    # While it's being worked out the drawer can still be read and changed: Improve has
    # its own lock. With the file's lock, these two lines would wait for it to finish.
    s.current()
    s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 2}), if_match="*", dry_run=True)
    assert answers == []
    carry_on.set()
    for t in threads:
        t.join(5)
    assert len(calls) == 1 and answers[0] is answers[1]


def test_nothing_is_derived_from_a_badly_shaped_file(path):
    data = json.loads(path.read_text())
    data["bins"][0]["size"] = "2x2x1"
    path.write_text(json.dumps(data), encoding="utf-8")
    s = store_for(path)
    assert s.snapshot.state == "invalid"
    assert s.derived(s.snapshot) is None


# ---- changing -----------------------------------------------------------------------------


def test_a_change_is_backed_up_saved_logged_and_announced(path, caplog):
    caplog.set_level("INFO", logger="drawer")
    s = store_for(path)
    old, etag = path.read_bytes(), s.snapshot.etag

    async def scenario():
        queue = s.subscribe()
        applied = await asyncio.to_thread(
            s.apply, lambda d: ops.update_bin(d, "B1", {"usage": 2}), if_match=etag
        )
        return applied, await asyncio.wait_for(queue.get(), 1)

    applied, event = asyncio.run(scenario())
    assert applied.saved and applied.etag != etag
    assert applied.etag == hashlib.sha256(path.read_bytes()).hexdigest() == s.snapshot.etag
    assert bin_(model.load(path), "B1")["usage"] == 2
    assert [b.read_bytes() for b in backups_of(path)] == [old]
    assert applied.backup == backups_of(path)[0]
    assert "updated B1: usage" in caplog.text
    assert (event.source, event.summary, event.etag) == ("app", "updated B1: usage", applied.etag)


def test_a_saved_file_keeps_the_stable_format(path, tmp_path):
    s = store_for(path)
    s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 2}), if_match=None)
    again = tmp_path / "again.json"
    model.save(model.load(path), again)
    assert again.read_bytes() == path.read_bytes()


def test_a_stale_etag_is_refused(path):
    s = store_for(path)
    before = path.read_bytes()
    with pytest.raises(Stale) as e:
        s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 2}), if_match="not-it")
    assert e.value.etag == s.snapshot.etag
    assert path.read_bytes() == before and backups_of(path) == []


def test_an_outside_edit_makes_an_old_etag_stale_at_once(path):
    s = store_for(path)
    seen = s.snapshot.etag
    edit_outside(path, set_usage("B1", 2))  # nothing has asked for the drawer since
    with pytest.raises(Stale) as e:
        s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 3}), if_match=seen)
    assert e.value.etag != seen
    assert bin_(model.load(path), "B1")["usage"] == 2  # the outside edit stands


def test_no_etag_or_a_star_skips_the_check(path):
    s = store_for(path)
    assert s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 2}), if_match="*").saved
    assert s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 3}), if_match=None).saved


def test_a_dry_run_or_a_change_that_changes_nothing_saves_nothing(path):
    s = store_for(path)
    before, etag = path.read_bytes(), s.snapshot.etag
    dry = s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 2}), if_match=etag, dry_run=True)
    assert not dry.saved and dry.etag == etag
    assert bin_(dry.change.data, "B1")["usage"] == 2  # the result is still there to show
    usage = bin_(s.snapshot.document, "B1")["usage"]
    same = s.apply(lambda d: ops.update_bin(d, "B1", {"usage": usage}), if_match=etag)
    assert not same.saved and same.change.summary == "no change to B1"
    assert path.read_bytes() == before and backups_of(path) == []


def test_a_file_that_breaks_the_rules_is_read_only(path):
    data = model.load(path)
    bin_(data, "B1")["placement"]["level"] = 4  # floating
    model.save(data, path)
    s = store_for(path)
    before = path.read_bytes()
    with pytest.raises(ReadOnly) as e:
        s.apply(lambda d: ops.update_bin(d, "X6", {"notes": "x"}), if_match=None)
    assert any(i.code == "B1" for i in e.value.issues)
    assert path.read_bytes() == before


def test_a_missing_file_cant_be_changed(tmp_path):
    s = store_for(tmp_path / "nope.json")
    with pytest.raises(Unavailable) as e:
        s.apply(ops.renumber, if_match=None)
    assert e.value.snapshot.state == "missing"


def test_errors_from_ops_pass_through_and_nothing_is_saved(path):
    s = store_for(path)
    with pytest.raises(ops.NotFound):
        s.apply(lambda d: ops.delete_bin(d, "Q9"), if_match=None)
    assert backups_of(path) == []


def test_no_backup_no_change(path):
    (path.parent / "backups").write_text("a file where the folder should be")
    s = store_for(path)
    before = path.read_bytes()
    with pytest.raises(SaveFailed, match=r"Couldn't save a backup .* so nothing was changed"):
        s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 2}), if_match=None)
    assert path.read_bytes() == before


# ---- backups ------------------------------------------------------------------------------


def test_two_backups_in_the_same_second_get_different_names(path):
    s = store_for(path)
    s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 2}), if_match=None)
    s.apply(lambda d: ops.update_bin(d, "B1", {"usage": 3}), if_match=None)
    assert [b.name for b in backups_of(path)] == [
        "drawer-2026-12-09T18-41-05-2.json",
        "drawer-2026-12-09T18-41-05.json",
    ]


def test_old_backups_are_removed_and_nothing_else(path, caplog):
    caplog.set_level("INFO", logger="drawer")
    folder = path.parent / "backups"
    folder.mkdir()
    old = NOW - timedelta(days=366)
    for name in (
        f"drawer-{old:%Y-%m-%dT%H-%M-%S}.json",
        f"drawer-{old:%Y-%m-%dT%H-%M-%S}-2.json",
        f"drawer-{NOW - timedelta(days=364):%Y-%m-%dT%H-%M-%S}.json",
        "notes.txt",
        "drawer-not-a-date.json",
    ):
        (folder / name).write_text("{}")
    store_for(path)
    assert sorted(p.name for p in folder.iterdir()) == [
        "drawer-2025-12-10T18-41-05.json",
        "drawer-not-a-date.json",
        "notes.txt",
    ]
    assert "removed 2 backups older than 365 days" in caplog.text


# ---- live updates -------------------------------------------------------------------------


def test_an_outside_edit_that_a_request_notices_is_announced(path):
    s = store_for(path)

    async def scenario():
        queue = s.subscribe()
        await asyncio.to_thread(edit_outside, path, set_usage("B1", 2))
        await asyncio.to_thread(s.current)  # what every request does first
        return await asyncio.wait_for(queue.get(), 1)

    event = asyncio.run(scenario())
    assert (event.source, event.summary, event.state) == ("outside", None, "ok")
    assert event.etag == s.snapshot.etag


def test_a_subscriber_that_falls_behind_keeps_the_newest_events():
    async def scenario():
        queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=QUEUE_SIZE)
        events = [Event(str(n), "ok", "app", None, NOW) for n in range(QUEUE_SIZE + 3)]
        for e in events:
            _offer(queue, e)
        return [queue.get_nowait().etag for _ in range(queue.qsize())]

    etags = asyncio.run(scenario())
    assert len(etags) == QUEUE_SIZE
    assert etags[-1] == str(QUEUE_SIZE + 2) and etags[0] == "3"


def test_closing_tells_every_subscriber_to_stop(path):
    s = store_for(path)

    async def scenario():
        queues = [s.subscribe(), s.subscribe()]
        s.close()
        return [await asyncio.wait_for(q.get(), 1) for q in queues]

    assert asyncio.run(scenario()) == [None, None]
