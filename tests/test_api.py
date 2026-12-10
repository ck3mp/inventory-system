"""The HTTP API, against copies of the made-up sample drawer and tiny hand-built ones."""

import copy
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from inventory import __version__
from inventory.api import openapi
from inventory.api.app import create_app
from inventory.config import Config, parse_allowed_hosts
from inventory.layout import improve, model
from tests.drawers import FIXTURE, bin_, edit_outside, tiny


def client(drawer: Path, **overrides) -> TestClient:
    cfg = Config(drawer_file=drawer, **overrides)
    return TestClient(create_app(cfg))


def etag_of(c: TestClient) -> str:
    return c.get("/api/drawer").headers["etag"]


def tiny_file(tmp_path: Path, bins, **kw) -> Path:
    p = tmp_path / "drawer.json"
    model.save(tiny(bins, **kw), p)
    return p


def backups_of(drawer: Path) -> list[Path]:
    folder = drawer.parent / "backups"
    return sorted(folder.iterdir()) if folder.exists() else []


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


def test_health_reports_the_drawer_as_last_read_without_checking_the_file(drawer):
    """Docker asks for /api/health every 30 seconds; that mustn't keep the NAS busy."""
    c = client(drawer)
    edit_outside(drawer, lambda d: bin_(d, "B1").update(usage=2))
    drawer.unlink()
    assert c.get("/api/health").json()["drawer"]["state"] == "ok"
    assert c.get("/api/drawer").status_code == 503  # reading the drawer checks the file
    assert c.get("/api/health").json()["drawer"]["state"] == "missing"


def test_missing_file_is_reported_but_the_app_stays_healthy(tmp_path):
    c = client(tmp_path / "nope.json")
    health = c.get("/api/health")
    assert health.status_code == 200
    assert health.json()["drawer"]["state"] == "missing"
    r = c.get("/api/drawer")
    assert r.status_code == 503
    body = r.json()
    assert body["error"] == "unavailable"
    assert body["status"]["state"] == "missing"
    assert "No drawer file" in body["detail"]


def test_half_written_or_broken_json_is_unreadable(drawer):
    drawer.write_text(FIXTURE.read_text()[:500], encoding="utf-8")
    r = client(drawer).get("/api/drawer")
    assert r.status_code == 503
    assert r.json()["status"]["state"] == "unreadable"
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
    (root / "assets" / "inter-latin-abc123.woff2").write_bytes(b"wOF2")
    (root / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (root / "manifest.webmanifest").write_text("{}", encoding="utf-8")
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


def test_the_font_and_the_manifest_have_their_types(drawer, static_dir):
    c = client(drawer, static_dir=static_dir)
    assert c.get("/assets/inter-latin-abc123.woff2").headers["content-type"] == "font/woff2"
    manifest = c.get("/manifest.webmanifest")
    assert manifest.headers["content-type"] == "application/manifest+json"


def test_unknown_api_paths_are_404_not_the_app(drawer, static_dir):
    r = client(drawer, static_dir=static_dir).get("/api/nope")
    assert r.status_code == 404
    assert r.json() == {"detail": "Not Found"}


def test_files_outside_the_build_are_never_served(drawer, static_dir):
    c = client(drawer, static_dir=static_dir)
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
        r = c.get(path)
        assert "outside" not in r.text, path


@pytest.mark.parametrize(
    "path",
    [
        "/%00",  # a null byte, which no file name can hold
        "/bins/%00/x",
        "/" + "a" * 300,  # longer than a file name can be
        "/" + "/".join(["a" * 200] * 30),  # longer than a path can be
    ],
)
def test_a_path_no_file_could_have_is_a_page_like_any_other(drawer, static_dir, path):
    r = client(drawer, static_dir=static_dir).get(path)
    assert r.status_code == 200 and "<title>app</title>" in r.text


# ---- compression --------------------------------------------------------------------------

PLAIN = {"Accept-Encoding": "identity"}  # the test client asks for gzip unless told not to


def test_the_drawer_is_sent_compressed_to_a_browser_that_takes_gzip(drawer):
    c = client(drawer)
    plain = c.get("/api/drawer", headers=PLAIN)
    assert "content-encoding" not in plain.headers
    packed = c.get("/api/drawer")
    assert packed.headers["content-encoding"] == "gzip"
    assert "Accept-Encoding" in packed.headers["vary"]  # so a cache keeps the two apart
    assert int(packed.headers["content-length"]) < len(plain.content) / 3
    assert packed.json() == plain.json()
    # the ETag is the file's, whichever way it's sent, so If-None-Match still works
    assert packed.headers["etag"] == plain.headers["etag"]
    assert (
        c.get("/api/drawer", headers={"If-None-Match": packed.headers["etag"]}).status_code == 304
    )


def test_small_answers_are_sent_as_they_are(drawer):
    r = client(drawer).get("/api/health")
    assert r.status_code == 200 and "content-encoding" not in r.headers


def test_the_built_app_is_sent_compressed_but_not_its_fonts(drawer, static_dir):
    script = "console.log('the app');\n" * 200
    (static_dir / "assets" / "index-def456.js").write_text(script, encoding="utf-8")
    page = "<!doctype html><title>app</title>" + "<p>a page of the app</p>" * 100
    (static_dir / "index.html").write_text(page, encoding="utf-8")
    font = bytes(range(256)) * 16  # a real one is compressed already
    (static_dir / "assets" / "inter-latin-def456.woff2").write_bytes(font)
    c = client(drawer, static_dir=static_dir)
    js = c.get("/assets/index-def456.js")
    assert js.headers["content-encoding"] == "gzip" and js.text == script
    assert js.headers["cache-control"] == "public, max-age=31536000, immutable"
    for path in ("/", "/bins/W1"):
        r = c.get(path)
        assert r.headers["content-encoding"] == "gzip" and r.text == page
    woff = c.get("/assets/inter-latin-def456.woff2")
    assert "content-encoding" not in woff.headers and woff.content == font


# ---- derived data -------------------------------------------------------------------------


def test_the_drawer_comes_with_what_is_derived_from_it(drawer):
    d = client(drawer).get("/api/drawer").json()["derived"]
    assert d["drawer"] == {
        "id": "main",
        "name": "Sample drawer",
        "cols": 12,
        "rows": 8,
        "levels": 4,
    }
    assert d["counts"] == {"bins": 36, "placed": 35, "unplaced": 1, "on_top": 22, "buried": 13}
    assert d["spares_category"] == "Z"  # the app offers "Empty spare" for these bins only
    m1 = d["bins"]["M1"]
    assert m1["placed"] and m1["carries"] == ["U1"] and m1["reach"] == "Lift U1"
    assert d["bins"]["X6"] == {"code": "X6", "placed": False, "lift": [], "reach": "No home yet"}
    assert [level["level"] for level in d["levels"]] == [1, 2, 3, 4]


# ---- changes ------------------------------------------------------------------------------

SMALL = {"width": 2, "depth": 2, "height": 1}


def test_add_a_bin(drawer):
    c = client(drawer)
    etag = etag_of(c)
    new = {
        "name": "USB-C cables",
        "category": "U",
        "size": SMALL,
        "usage": 2,
        "keywords": ["usb-c"],
        "placement": {"col": 9, "row": 1, "level": 2},
    }
    r = c.post("/api/bins", json=new, headers={"If-Match": etag})
    assert r.status_code == 200
    body = r.json()
    assert body["saved"] and not body["dry_run"]
    assert body["code"] == "U5"
    assert body["summary"] == "added U5 USB-C cables at cols 9\u201310, rows 1\u20132, level 2"
    assert body["steps"] == ["Put U5 on top of M1"]
    assert body["bin"]["placement"] == {
        "drawer": "main",
        "col": 9,
        "row": 1,
        "level": 2,
        "rotated": False,
    }
    assert r.headers["etag"] == f'"{body["etag"]}"' != etag
    assert etag_of(c) == r.headers["etag"]
    assert bin_(model.load(drawer), "U5")["keywords"] == ["usb-c"]
    assert len(backups_of(drawer)) == 1


def test_changes_need_if_match_but_dry_runs_dont(drawer):
    c = client(drawer)
    new = {"name": "Tape", "category": "X", "size": SMALL, "usage": 3}
    r = c.post("/api/bins", json=new)
    assert r.status_code == 428 and r.json()["error"] == "precondition_required"
    for method, url in (
        ("DELETE", "/api/bins/X6"),
        ("POST", "/api/renumber"),
        ("POST", "/api/bins/X3/unplace"),
    ):
        assert c.request(method, url).status_code == 428, url
    r = c.post("/api/bins?dry_run=1", json=new)
    assert r.status_code == 200
    assert r.json()["dry_run"] and not r.json()["saved"]
    assert r.json()["summary"] == "added X7 Tape, with no home yet"
    assert drawer.read_bytes() == FIXTURE.read_bytes()
    assert backups_of(drawer) == []


def test_a_stale_etag_gets_409_with_the_current_one(drawer):
    c = client(drawer)
    first = etag_of(c)
    ok = c.patch("/api/bins/B1", json={"usage": 2}, headers={"If-Match": first})
    assert ok.status_code == 200
    r = c.patch("/api/bins/B1", json={"usage": 3}, headers={"If-Match": first})
    assert r.status_code == 409
    assert r.json() == {
        "error": "stale",
        "detail": "The drawer has changed since you loaded it. Reload and try again.",
        "etag": ok.json()["etag"],
    }


def test_an_outside_edit_after_loading_makes_a_change_stale(drawer):
    c = client(drawer)
    seen = etag_of(c)
    edit_outside(drawer, lambda data: bin_(data, "B1").update(usage=2))
    r = c.patch("/api/bins/B1", json={"usage": 3}, headers={"If-Match": seen})
    assert r.status_code == 409
    assert bin_(model.load(drawer), "B1")["usage"] == 2  # the outside edit stands


def test_an_etag_can_be_quoted_weak_bare_or_a_star(drawer):
    c = client(drawer)
    for n, form in enumerate((lambda t: t, lambda t: f"W/{t}", lambda t: t.strip('"'), str)):
        tag = form(etag_of(c)) if n < 3 else "*"
        r = c.patch("/api/bins/B1", json={"usage": 1 + n % 2}, headers={"If-Match": tag})
        assert r.status_code == 200, tag


def test_bodies_must_be_json(drawer):
    c = client(drawer)
    r = c.post("/api/suggest", content='{"move": "X3"}', headers={"Content-Type": "text/plain"})
    assert r.status_code == 415 and r.json()["error"] == "unsupported_media_type"
    r = c.patch("/api/bins/B1", content=b'{"usage": 2}', headers={"If-Match": etag_of(c)})
    assert r.status_code == 415


def test_a_new_bin_cant_choose_its_code(drawer):
    """The code is always the next one in the category, so it starts with the category's
    letter and is never one an old label might still carry."""
    c = client(drawer)
    body = {"name": "x", "category": "U", "size": SMALL, "usage": 2, "code": "W9"}
    for url in ("/api/bins", "/api/bins?dry_run=1"):
        r = c.post(url, json=body, headers={"If-Match": etag_of(c)})
        assert r.status_code == 422 and r.json()["error"] == "bad_input"
        assert [(i["code"], i["message"]) for i in r.json()["issues"]] == [
            ("code", "Extra inputs are not permitted")
        ]
    assert drawer.read_bytes() == FIXTURE.read_bytes()


def test_a_request_that_doesnt_make_sense_is_422_with_the_reasons(drawer):
    c = client(drawer)
    etag = etag_of(c)
    for body, where, message in [
        ({"usage": "2"}, "usage", "valid integer"),
        ({"name": None}, "name", "valid string"),
        ({"colour": "red"}, "colour", "Extra inputs are not permitted"),
        ({"size": {"width": 0, "depth": 1, "height": 1}}, "size.width", "greater than or equal"),
    ]:
        r = c.patch("/api/bins/B1", json=body, headers={"If-Match": etag})
        assert r.status_code == 422, body
        assert r.json()["error"] == "bad_input"
        assert any(i["code"] == where and message in i["message"] for i in r.json()["issues"])
    r = c.patch("/api/bins/B1", json={"usage": 9}, headers={"If-Match": etag})
    assert r.status_code == 422
    assert r.json() == {"error": "bad_input", "detail": "usage must be one of 1, 2, 3, 4."}
    r = c.patch("/api/bins/B1", json={}, headers={"If-Match": etag})
    assert r.json() == {"error": "bad_input", "detail": "Nothing to change."}


def test_edit_a_bin_and_give_it_a_new_category(drawer):
    c = client(drawer)
    body = {"name": "Fridge magnets", "category": "U"}
    r = c.patch("/api/bins/X3", json=body, headers={"If-Match": etag_of(c)})
    assert r.status_code == 200
    out = r.json()
    assert out["renamed"] == {"X3": "U5"} and out["code"] == "U5"
    assert out["bin"]["name"] == "Fridge magnets" and "X3" in out["bin"]["previous_codes"]
    assert out["steps"] == ["Relabel X3 as U5"]
    assert out["summary"] == "updated X3: name, category (now U5)"


def test_move_a_bin_to_a_suggested_spot(drawer):
    c = client(drawer)
    spots = c.post("/api/suggest", json={"move": "X3", "all": True}).json()["spots"]
    spot = next(s["placement"] for s in spots if s["kind"] == "place")
    r = c.post("/api/bins/X3/move", json={"placement": spot}, headers={"If-Match": etag_of(c)})
    assert r.status_code == 200
    assert r.json()["bin"]["placement"] == {"drawer": "main", **spot}
    assert r.json()["summary"].startswith("moved X3 to ")


def test_a_bin_that_moves_is_not_offered_the_spot_it_is_in(drawer):
    c = client(drawer)
    now = bin_(model.load(drawer), "X3")["placement"]  # on top of X2
    assert (now["col"], now["row"], now["level"]) == (9, 7, 2)
    spots = c.post("/api/suggest", json={"move": "X3", "all": True}).json()["spots"]
    there = [s for s in spots if (s["placement"]["col"], s["placement"]["row"]) == (9, 7)]
    # only the swap with X2, which is a real change
    assert [(s["kind"], s["placement"]["level"], s["lifts"]) for s in there] == [
        ("slide_under", 1, "X2")
    ]


def test_moving_a_bin_to_where_it_is_saves_nothing(drawer):
    c = client(drawer)
    etag = etag_of(c)
    now = bin_(model.load(drawer), "X3")["placement"]
    r = c.post("/api/bins/X3/move", json={"placement": now}, headers={"If-Match": etag})
    assert r.status_code == 200
    out = r.json()
    assert (out["saved"], out["summary"], out["steps"]) == (False, "no change to X3", [])
    assert r.headers["ETag"] == etag  # the drawer is as it was
    assert drawer.read_bytes() == FIXTURE.read_bytes() and backups_of(drawer) == []


def test_slide_a_bin_under_a_top_bin(tmp_path):
    drawer = tiny_file(tmp_path, [("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 3, 1, 1)])
    c = client(drawer)
    r = c.post("/api/bins/A2/move", json={"slide_under": "A1"}, headers={"If-Match": etag_of(c)})
    assert r.status_code == 200
    assert r.json()["steps"] == [
        "Take A2 out",
        "Lift A1 out",
        "Put A2 in its place",
        "Put A1 back on top",
    ]
    assert bin_(model.load(drawer), "A1")["placement"]["level"] == 2


@pytest.mark.parametrize(
    ("placement", "message"),
    [
        ({"col": 1, "row": 1, "level": 1}, "overlaps A1"),
        ({"col": 3, "row": 3, "level": 2}, "not supported at col 3, row 3"),
        ({"col": 1, "row": 1, "level": 2}, "sits on part of A1"),  # could tip into it
        ({"col": 4, "row": 4, "level": 5}, "outside the drawer"),
    ],
)
def test_a_move_that_breaks_the_rules_is_422_with_the_issues(tmp_path, placement, message):
    drawer = tiny_file(tmp_path, [("A1", 2, 2, 1, 1, 1, 1), ("A2", 1, 1, 1, 4, 4, 1)])
    c = client(drawer)
    before = drawer.read_bytes()
    body = {"placement": placement}
    r = c.post("/api/bins/A2/move", json=body, headers={"If-Match": etag_of(c)})
    assert r.status_code == 422
    out = r.json()
    assert out["error"] == "invalid" and out["detail"] == "That would break the drawer rules:"
    assert any(i["code"] == "A2" and message in i["message"] for i in out["issues"]), out
    assert drawer.read_bytes() == before and backups_of(drawer) == []


def test_a_bin_with_bins_on_top_cant_move_and_says_what_to_lift(drawer):
    c = client(drawer)
    body = {"placement": {"col": 1, "row": 1, "level": 1}}
    r = c.post("/api/bins/M1/move", json=body, headers={"If-Match": etag_of(c)})
    assert r.status_code == 422
    assert r.json() == {
        "error": "blocked",
        "detail": "Can't move M1 while bins are on top: lift U1 first.",
        "lift": [["U1"]],
    }


def test_take_a_bin_out_then_delete_it(drawer):
    c = client(drawer)
    r = c.post("/api/bins/X3/unplace", headers={"If-Match": etag_of(c)})
    assert r.status_code == 200 and r.json()["bin"]["placement"] is None
    assert r.json()["steps"] == ["Take X3 out"]
    r = c.delete("/api/bins/X3", headers={"If-Match": r.headers["etag"]})
    assert r.status_code == 200
    out = r.json()
    assert (out["code"], out["bin"], out["steps"]) == (None, None, [])
    assert "X3" not in {b["code"] for b in model.load(drawer)["bins"]}
    assert len(backups_of(drawer)) == 2


def test_an_unknown_bin_is_404(drawer):
    c = client(drawer)
    etag = etag_of(c)
    for method, url, body in [
        ("PATCH", "/api/bins/Q9", {"notes": "x"}),
        ("POST", "/api/bins/Q9/move", {"slide_under": "W1"}),
        ("POST", "/api/bins/Q9/unplace", None),
        ("DELETE", "/api/bins/Q9", None),
    ]:
        r = c.request(method, url, json=body, headers={"If-Match": etag})
        assert r.status_code == 404, url
        assert r.json() == {"error": "not_found", "detail": "There is no bin Q9."}


def test_renumber_shows_the_mapping_first_then_applies_it(drawer):
    c = client(drawer)
    preview = c.post("/api/renumber?dry_run=1").json()
    assert preview["renamed"] == {"E3": "E2", "E2": "E3", "T3": "T2", "T4": "T3"}
    assert not preview["saved"] and drawer.read_bytes() == FIXTURE.read_bytes()
    r = c.post("/api/renumber", headers={"If-Match": etag_of(c)})
    assert r.json()["saved"] and r.json()["renamed"] == preview["renamed"]
    assert bin_(model.load(drawer), "E2")["previous_codes"][-1] == "E3"


# ---- questions ----------------------------------------------------------------------------


def test_suggest_homes_for_a_new_bin_and_every_one_is_valid(drawer):
    c = client(drawer)
    new = {"size": SMALL, "usage": 2, "category": "U"}
    spots = c.post("/api/suggest", json=new).json()["spots"]
    assert len(spots) == 5
    assert [s["score"] for s in spots] == sorted(s["score"] for s in spots)
    # where it is and how the bin gets there, apart and as one line
    assert spots[0]["where"] == "cols 9\u201310, rows 1\u20132, level 2"
    assert spots[0]["how"] == "on top of M1 Fuses & plug tops"
    assert spots[0]["reason"] == f"{spots[0]['where']}: {spots[0]['how']}; covers M1"
    assert all(s["reason"].startswith(f"{s['where']}: {s['how']}") for s in spots)
    every = c.post("/api/suggest", json={**new, "all": True}).json()["spots"]
    assert len(every) > 5 and every[:5] == spots
    for s in every:  # placing the bin at any of them passes the rules
        where = (
            {"slide_under": s["lifts"]}
            if s["kind"] == "slide_under"
            else {"placement": s["placement"]}
        )
        bin_body = {"name": "x", "category": "U", "size": SMALL, "usage": 2, **where}
        r = c.post("/api/bins?dry_run=1", json=bin_body)
        assert r.status_code == 200, (s, r.json())


def test_suggest_for_a_bin_that_moves(drawer):
    c = client(drawer)
    r = c.post("/api/suggest", json={"move": "M1"})
    assert r.status_code == 422
    assert r.json() == {
        "error": "blocked",
        "detail": "M1 has bins on top of it: lift U1 first.",
        "lift": [["U1"]],
    }
    assert c.post("/api/suggest", json={"move": "Q9"}).status_code == 404
    assert len(c.post("/api/suggest", json={"move": "X3", "top": 2}).json()["spots"]) == 2


def test_suggest_needs_a_size_and_a_category_or_a_bin(drawer):
    c = client(drawer)
    for body, detail in [
        ({}, "Give a size and a category, or move with a bin's code."),
        ({"size": SMALL, "category": "Q"}, "Unknown category 'Q'"),
        ({"size": SMALL, "category": "U", "usage": 9}, "usage must be one of 1, 2, 3, 4."),
    ]:
        r = c.post("/api/suggest", json=body)
        assert r.status_code == 422 and detail in r.json()["detail"], body


def test_validate_a_document_without_saving_it(drawer):
    c = client(drawer)
    good = model.load(FIXTURE)
    assert c.post("/api/validate", json=good).json() == {
        "valid": True,
        "issues": [
            {"level": "warning", "code": "X6", "message": "no home yet (placement is null)"}
        ],
    }
    bad = copy.deepcopy(good)
    bin_(bad, "B1")["placement"]["level"] = 4
    out = c.post("/api/validate", json=bad).json()
    assert not out["valid"] and any(i["code"] == "B1" for i in out["issues"])
    issues = c.post("/api/validate", json=[1, 2]).json()["issues"]
    assert issues[0]["message"] == "the file must hold a JSON object"
    assert drawer.read_bytes() == FIXTURE.read_bytes()


def test_improve_lists_moves_and_applying_one_lowers_the_total(drawer):
    c = client(drawer)
    r = c.get("/api/improve")
    assert r.status_code == 200
    body = r.json()
    assert body["etag"] == etag_of(c).strip('"')
    assert body["total"] == pytest.approx(511.75)
    assert set(body["parts"]) == {"front", "hidden", "apart", "height"}
    first = body["moves"][0]
    assert first["code"] == "U3" and first["gain"] == pytest.approx(41.6)
    assert first["why"][0] == "4 rows nearer the front"
    assert first["spot"]["where"] == "cols 9\u201310, rows 1\u20132, level 2"
    assert first["spot"]["how"] == "on top of M1 Fuses & plug tops"
    assert first["spot"]["covers"] == ["M1"]
    assert first["steps"] == ["Take U3 out", "Put U3 on top of M1"]
    r = c.post(
        "/api/bins/U3/move",
        json={"placement": first["spot"]["placement"]},
        headers={"If-Match": body["etag"]},
    )
    assert r.status_code == 200 and r.json()["summary"] == first["summary"]
    after = c.get("/api/improve").json()
    assert after["total"] == pytest.approx(first["total"])
    assert after["total"] < body["total"]
    assert "U3" not in [m["code"] for m in after["moves"]]


def test_improve_is_worked_out_again_only_when_the_drawer_changes(drawer, monkeypatch):
    calls = []
    real = improve.improve
    monkeypatch.setattr(improve, "improve", lambda data: calls.append(1) or real(data))
    c = client(drawer)
    first = c.get("/api/improve").json()
    assert c.get("/api/improve").json() == first and len(calls) == 1
    r = c.patch("/api/bins/B1", json={"usage": 2}, headers={"If-Match": first["etag"]})
    assert r.status_code == 200
    after = c.get("/api/improve").json()
    assert after["etag"] == r.json()["etag"] != first["etag"] and len(calls) == 2


# ---- read-only and missing ------------------------------------------------------------------


def test_a_drawer_that_breaks_the_rules_is_read_only(drawer):
    data = model.load(drawer)
    bin_(data, "B1")["placement"]["level"] = 4  # floating
    model.save(data, drawer)
    c = client(drawer)
    assert c.get("/api/drawer").json()["state"] == "invalid"  # still readable
    r = c.patch("/api/bins/X6", json={"notes": "x"}, headers={"If-Match": etag_of(c)})
    assert r.status_code == 423
    assert r.json()["error"] == "read_only"
    assert any(i["code"] == "B1" for i in r.json()["issues"])
    assert c.post("/api/suggest", json={"move": "X3"}).status_code == 423
    assert c.post("/api/renumber?dry_run=1").status_code == 423
    assert c.get("/api/improve").status_code == 423


def test_changes_to_a_missing_file_are_503(tmp_path):
    c = client(tmp_path / "nope.json")
    r = c.post("/api/renumber", headers={"If-Match": "*"})
    assert r.status_code == 503
    assert c.get("/api/improve").status_code == 503
    assert r.json()["error"] == "unavailable" and r.json()["status"]["state"] == "missing"


# ---- the API description ----------------------------------------------------------------------


def test_the_frontends_copy_of_the_api_description_is_up_to_date():
    assert openapi.DEFAULT_PATH.read_text(encoding="utf-8") == openapi.text(), (
        "Run `uv run python -m inventory.api.openapi`, then `npm run api-types` in frontend/."
    )


def test_the_frontends_sample_drawer_is_up_to_date():
    # The frontend's tests use the sample drawer as the API serves it, with real facts.
    assert openapi.SAMPLE_VIEW_PATH.read_text(encoding="utf-8") == openapi.sample_view_text(), (
        "Run `uv run python -m inventory.api.openapi`."
    )
