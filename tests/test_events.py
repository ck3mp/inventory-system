"""Live updates over /api/events, through a real server: the test client can't read a
stream that never ends."""

import json
import shutil
import signal
import socket
import threading
import time
from collections.abc import Iterator

import httpx2 as httpx
import pytest
import uvicorn

from inventory.api import store as store_module
from inventory.api.app import create_app
from inventory.api.server import Server
from inventory.config import Config
from inventory.layout import model
from tests.drawers import FIXTURE, bin_, edit_outside


class Running:
    def __init__(self, tmp_path):
        self.drawer = tmp_path / "drawer.json"
        shutil.copy(FIXTURE, self.drawer)
        app = create_app(Config(drawer_file=self.drawer))
        self.store = app.state.store
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        self.base = f"http://127.0.0.1:{sock.getsockname()[1]}"
        # A long grace period, so a shutdown that waited for open streams would show.
        config = uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=10)
        self.server = Server(config, on_exit=app.state.store.close)
        self.thread = threading.Thread(
            target=self.server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        self.thread.start()
        deadline = time.monotonic() + 5
        while not self.server.started:
            assert time.monotonic() < deadline, "the server didn't start"
            time.sleep(0.01)

    def stop(self):
        """What `docker stop` does: SIGTERM."""
        self.server.handle_exit(signal.SIGTERM, None)
        self.thread.join(15)


@pytest.fixture
def server(tmp_path) -> Iterator[Running]:
    running = Running(tmp_path)
    yield running
    running.stop()


def events(lines: Iterator[str]) -> Iterator[tuple[str, dict]]:
    """(event, data) pairs from a server-sent event stream."""
    name, data = None, None
    for line in lines:
        if line.startswith("event: "):
            name = line.removeprefix("event: ")
        elif line.startswith("data: "):
            data = json.loads(line.removeprefix("data: "))
        elif line == "" and name is not None:
            yield name, data
            name, data = None, None


def test_live_updates_for_the_apps_changes_and_outside_edits(server):
    base, drawer = server.base, server.drawer
    with httpx.Client(base_url=base, timeout=5) as c:
        etag = c.get("/api/drawer").headers["etag"]
        with c.stream("GET", "/api/events") as stream:
            assert stream.headers["content-type"].startswith("text/event-stream")
            assert stream.headers["cache-control"] == "no-cache"
            assert stream.headers["x-accel-buffering"] == "no"  # proxies mustn't buffer it
            # asked for gzip like any browser, but a stream is sent as it is, at once
            assert "gzip" in stream.request.headers["accept-encoding"]
            assert "content-encoding" not in stream.headers
            received = events(stream.iter_lines())

            name, data = next(received)
            assert name == "ready"
            assert data == {"etag": etag.strip('"'), "state": "ok"}

            r = c.patch("/api/bins/B1", json={"usage": 2}, headers={"If-Match": etag})
            assert r.status_code == 200
            name, data = next(received)
            assert name == "changed"
            assert data["source"] == "app" and data["summary"] == "updated B1: usage"
            assert data["etag"] == r.json()["etag"]

            edit_outside(drawer, lambda d: bin_(d, "B1").update(usage=3))
            now = c.get("/api/drawer").headers["etag"]  # a reload notices the edit
            name, data = next(received)
            assert name == "changed"
            assert data["source"] == "outside" and data["summary"] is None
            assert data["etag"] == now.strip('"')
    assert bin_(model.load(drawer), "B1")["usage"] == 3


def test_a_broken_outside_edit_is_announced_too(server):
    base, drawer = server.base, server.drawer
    with httpx.Client(base_url=base, timeout=5) as c, c.stream("GET", "/api/events") as stream:
        received = events(stream.iter_lines())
        assert next(received)[0] == "ready"
        drawer.write_text("{ not json", encoding="utf-8")  # stays broken, so it's reported
        assert c.get("/api/drawer").json()["status"]["state"] == "unreadable"
        name, data = next(received)
        assert (name, data["state"], data["source"]) == ("changed", "unreadable", "outside")


def test_an_idle_app_never_touches_the_file(server, monkeypatch):
    """Nothing polls the drawer file, even with a page open, so the NAS can rest. An
    outside edit shows when something asks for the drawer."""
    checks = []
    real = store_module.signature
    monkeypatch.setattr(store_module, "signature", lambda p: checks.append(p) or real(p))
    with (
        httpx.Client(base_url=server.base, timeout=5) as c,
        c.stream("GET", "/api/events") as stream,
    ):
        received = events(stream.iter_lines())
        assert next(received)[0] == "ready"
        before = server.store.snapshot.etag
        edit_outside(server.drawer, lambda d: bin_(d, "B1").update(usage=2))  # by hand
        time.sleep(1.2)
        assert c.get("/api/health").status_code == 200  # Docker's health check
        assert checks == []
        assert server.store.snapshot.etag == before
        c.get("/api/drawer")  # the page is reloaded
        assert checks
        name, data = next(received)
        assert (name, data["source"]) == ("changed", "outside")
        assert data["etag"] != before


def test_stopping_the_app_ends_open_streams_at_once(server):
    with (
        httpx.Client(base_url=server.base, timeout=5) as c,
        c.stream("GET", "/api/events") as stream,
    ):
        lines = stream.iter_lines()
        received = events(lines)
        assert next(received)[0] == "ready"
        started = time.monotonic()
        threading.Thread(target=server.stop).start()
        assert list(lines) == []  # the stream ends instead of waiting for the grace period
        server.thread.join(5)
        assert not server.thread.is_alive()
        assert time.monotonic() - started < 3
