"""The HTTP API, against copies of the made-up sample drawer."""

import copy
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from inventory import __version__
from inventory.api.app import create_app
from inventory.config import Config, parse_allowed_hosts
from inventory.layout import model

FIXTURE = Path(__file__).parent / "fixtures" / "sample-drawer.json"


def client(drawer: Path, **overrides) -> TestClient:
    cfg = Config(drawer_file=drawer, **overrides)
    return TestClient(create_app(cfg))


@pytest.fixture
def drawer(tmp_path) -> Path:
    p = tmp_path / "drawer.json"
    shutil.copy(FIXTURE, p)
    return p


# ---- /api/health -----------------------------------------------------------------------


def test_health_reports_version_and_drawer(drawer):
    r = client(drawer).get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["version"] == __version__
    assert body["drawer"]["state"] == "ok"
    assert body["drawer"]["errors"] == 0 and body["drawer"]["warnings"] == 1
    assert body["drawer"]["summary"]["bins"] == 36


def test_missing_file_is_reported_but_the_app_stays_healthy(tmp_path):
    c = client(tmp_path / "nope.json")
    health = c.get("/api/health")
    assert health.status_code == 200
    assert health.json()["drawer"]["state"] == "missing"
    r = c.get("/api/drawer")
    assert r.status_code == 503
    assert r.json()["state"] == "missing"
    assert "No drawer file" in r.json()["detail"]


def test_half_written_or_broken_json_is_unreadable(drawer):
    drawer.write_text(FIXTURE.read_text()[:500], encoding="utf-8")
    r = client(drawer).get("/api/drawer")
    assert r.status_code == 503
    assert r.json()["state"] == "unreadable"
    assert r.json()["detail"].startswith("Not valid JSON")


# ---- /api/drawer -----------------------------------------------------------------------


def test_drawer_returns_the_document_with_an_etag(drawer):
    r = client(drawer).get("/api/drawer")
    assert r.status_code == 200
    body = r.json()
    assert body["document"] == model.load(FIXTURE)
    assert body["state"] == "ok"
    assert body["issues"] == [
        {"level": "warning", "code": "X6", "message": "no home yet (placement is null)"}
    ]
    assert body["summary"]["grid"] == {"cols": 12, "rows": 8, "levels": 4}
    assert r.headers["etag"] == f'"{body["etag"]}"'
    assert r.headers["cache-control"] == "no-cache"


def test_matching_if_none_match_gets_304(drawer):
    c = client(drawer)
    etag = c.get("/api/drawer").headers["etag"]
    assert c.get("/api/drawer", headers={"If-None-Match": etag}).status_code == 304
    assert c.get("/api/drawer", headers={"If-None-Match": f"W/{etag}"}).status_code == 304
    assert c.get("/api/drawer", headers={"If-None-Match": '"stale"'}).status_code == 200


def test_an_outside_edit_changes_the_etag(drawer):
    c = client(drawer)
    before = c.get("/api/drawer").headers["etag"]
    data = model.load(drawer)
    next(b for b in data["bins"] if b["code"] == "B1")["usage"] = 2
    model.save(data, drawer)
    after = c.get("/api/drawer")
    assert after.headers["etag"] != before
    assert next(b for b in after.json()["document"]["bins"] if b["code"] == "B1")["usage"] == 2


def test_a_layout_error_makes_the_drawer_invalid(drawer):
    data = model.load(drawer)
    next(b for b in data["bins"] if b["code"] == "B1")["placement"]["level"] = 4  # floating
    model.save(data, drawer)
    body = client(drawer).get("/api/drawer").json()
    assert body["state"] == "invalid"
    assert any(i["level"] == "error" and i["code"] == "B1" for i in body["issues"])


def test_a_badly_hand_edited_file_is_invalid_not_a_crash(drawer):
    data = json.loads(drawer.read_text())
    bad = copy.deepcopy(data)
    bad["bins"][0]["size"] = "2x2x1"  # a string where an object belongs
    drawer.write_text(json.dumps(bad), encoding="utf-8")
    r = client(drawer).get("/api/drawer")
    assert r.status_code == 200
    body = r.json()
    assert body["state"] == "invalid"
    assert body["summary"] is None  # too broken to count
    code = bad["bins"][0]["code"]
    assert any(i["code"] == code and "size must be" in i["message"] for i in body["issues"])


# ---- hosts -------------------------------------------------------------------------------


def test_unknown_host_names_are_refused(drawer):
    c = client(drawer, allowed_hosts=parse_allowed_hosts("nas.local"))
    assert c.get("/api/health", headers={"Host": "evil.example"}).status_code == 400
    assert c.get("/api/health", headers={"Host": "nas.local:8420"}).status_code == 200
    assert c.get("/api/health", headers={"Host": "127.0.0.1:8000"}).status_code == 200


# ---- the frontend ------------------------------------------------------------------------


@pytest.fixture
def static_dir(tmp_path) -> Path:
    root = tmp_path / "dist"
    (root / "assets").mkdir(parents=True)
    (root / "index.html").write_text("<!doctype html><title>app</title>", encoding="utf-8")
    (root / "assets" / "index-abc123.js").write_text("console.log(1)", encoding="utf-8")
    (root / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("outside", encoding="utf-8")
    return root


def test_without_a_build_the_root_explains(drawer):
    r = client(drawer).get("/")
    assert r.status_code == 200
    assert "frontend hasn't been built" in r.text


def test_pages_get_index_html_and_hashed_assets_are_immutable(drawer, static_dir):
    c = client(drawer, static_dir=static_dir)
    for path in ("/", "/bins/W1", "/levels/2"):
        r = c.get(path)
        assert r.status_code == 200 and "<title>app</title>" in r.text
        assert r.headers["cache-control"] == "no-cache"
    asset = c.get("/assets/index-abc123.js")
    assert asset.status_code == 200
    assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert c.get("/favicon.svg").text == "<svg/>"


def test_unknown_api_paths_are_404_not_the_app(drawer, static_dir):
    r = client(drawer, static_dir=static_dir).get("/api/nope")
    assert r.status_code == 404
    assert r.json() == {"detail": "Not Found"}


def test_files_outside_the_build_are_never_served(drawer, static_dir):
    c = client(drawer, static_dir=static_dir)
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
        r = c.get(path)
        assert "outside" not in r.text, path
