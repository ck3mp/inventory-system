import json
import logging
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from inventory import __version__, cli

FIXTURE = Path(__file__).parent / "fixtures" / "sample-drawer.json"


@pytest.fixture
def drawer(tmp_path, monkeypatch) -> Path:
    p = tmp_path / "drawer.json"
    shutil.copy(FIXTURE, p)
    monkeypatch.delenv("DRAWER_FILE", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    return p


def test_load_env_file_docker_semantics(tmp_path):
    f = tmp_path / ".env"
    f.write_text(
        "# comment\n"
        "\n"
        "ALLOWED_HOSTS=nas.local,192.168.1.10\n"
        'QUOTED="keep quotes"\n'
        "EXISTING=from-file\n"
        "  SPACED = padded \n"
        "garbage line without equals\n"
    )
    env = {"EXISTING": "from-env"}
    assert cli.load_env_file(str(f), env) == 3
    assert env == {
        "EXISTING": "from-env",
        "ALLOWED_HOSTS": "nas.local,192.168.1.10",
        "QUOTED": '"keep quotes"',
        "SPACED": "padded",
    }


@pytest.mark.parametrize(
    ("level", "access"),
    [
        (logging.DEBUG, logging.INFO),  # one line per request
        (logging.INFO, logging.WARNING),
        (logging.WARNING, logging.WARNING),
        (logging.ERROR, logging.WARNING),
    ],
)
def test_request_lines_only_at_debug(level, access):
    assert cli.access_log_level(level) == access


def test_version(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == __version__


def test_no_command_prints_help(capsys):
    assert cli.main([]) == 2
    assert "serve" in capsys.readouterr().out


class _Health(BaseHTTPRequestHandler):
    status = 200

    def do_GET(self):
        self.send_response(self.status if self.path == "/api/health" else 404)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


def test_healthcheck_asks_the_running_app(monkeypatch):
    server = HTTPServer(("127.0.0.1", 0), _Health)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setenv("HOST", "0.0.0.0")
        monkeypatch.setenv("PORT", str(server.server_address[1]))
        assert cli.main(["--healthcheck"]) == 0
        _Health.status = 500
        assert cli.main(["--healthcheck"]) == 1
    finally:
        _Health.status = 200
        server.shutdown()
    assert cli.main(["--healthcheck"]) == 1  # nothing listening any more


def test_the_health_check_starts_without_the_rules_library():
    """Docker runs it every 30 seconds, and it needs none of the layout tools or the
    models behind them. In a new process, because these tests have loaded them all."""
    code = (
        "import sys, inventory.cli\n"
        "print(sorted(m for m in sys.modules if m.startswith(('inventory.layout', 'pydantic'))))"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "[]"


def test_suggest_as_json_has_each_spots_text_in_two_parts(drawer, capsys):
    assert cli.main(["suggest", "--move", "X3", "--top", "1", "--json"]) == 0
    [spot] = json.loads(capsys.readouterr().out)
    assert spot["where"] == "cols 6\u20137, rows 3\u20134, level 2"
    assert spot["how"].startswith("slide it under N2 RJ45 crimper (lift N2 out, ")
    assert spot["reason"] == f"{spot['where']}: {spot['how']}"  # it covers nothing


def test_tools_use_the_apps_drawer_file(drawer, capsys):
    assert cli.main(["validate"]) == 0
    assert "36 bins" in capsys.readouterr().out
    assert cli.main(["suggest", "--size", "2x2x1", "--usage", "2", "--category", "U"]) == 0
    assert capsys.readouterr().out.startswith("1. cols 9\u201310, rows 1\u20132, level 2")
    assert cli.main(["improve"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Drawer total 511.8 (lower is better)\n1. U3 to cols 9\u201310")


def test_tools_take_another_file(drawer, tmp_path, capsys):
    other = tmp_path / "other.json"
    other.write_text("{}")
    for args in (["validate", str(other)], ["validate", "--file", str(other)]):
        assert cli.main(args) == 1
        assert "schema_version" in capsys.readouterr().out
    assert cli.main(["suggest", "--file", str(other), "--move", "X3"]) == 2
    assert cli.main(["improve", "--file", str(other)]) == 2
    with pytest.raises(SystemExit) as stopped:
        cli.main(["validate", str(drawer), "--file", str(other)])
    assert stopped.value.code == 2
    assert "give the drawer file once" in capsys.readouterr().err


@pytest.mark.parametrize("tool", ["validate", "suggest", "improve"])
def test_help_shows_the_command_as_typed(tool, capsys):
    with pytest.raises(SystemExit) as stopped:
        cli.main([tool, "--help"])
    assert stopped.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith(f"usage: inventory {tool} [-h]")
    assert "[--file FILE]" in out


@pytest.mark.parametrize(
    ("content", "says"),
    [
        (None, "No drawer file at "),
        (b"{not json", " is not valid JSON: "),
        (b"\xff\xfe", " is not valid JSON: "),  # not UTF-8 either
        (b"", " is not valid JSON: "),
        (b"{}", "schema_version"),
        (b"[1, 2]", "the file must hold a JSON object"),
        (b"null", "the file must hold a JSON object"),
    ],
)
def test_a_file_that_cant_be_used_gets_a_message_from_every_tool(drawer, capsys, content, says):
    if content is None:
        drawer.unlink()
    else:
        drawer.write_bytes(content)
    for args, code in (
        (["validate"], 1),
        (["suggest", "--move", "X3"], 2),
        (["suggest", "--size", "2x2x1", "--category", "U"], 2),
        (["improve"], 2),
    ):
        assert cli.main(args) == code, args
        assert says in capsys.readouterr().out, args


def test_a_folder_in_place_of_the_file_gets_a_message(drawer, capsys):
    drawer.unlink()
    drawer.mkdir()
    assert cli.main(["validate"]) == 1
    assert capsys.readouterr().out.startswith(f"Cannot read {drawer}: ")


def test_validate_reports_a_badly_shaped_file_without_running_the_rules(drawer, capsys):
    data = json.loads(drawer.read_text(encoding="utf-8"))
    data["bins"][0]["size"] = "2x2x1"
    del data["bins"][1]["placement"]
    drawer.write_text(json.dumps(data), encoding="utf-8")
    assert cli.main(["validate"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3 and all(line.startswith("ERROR ") for line in lines[:2])
    assert lines[2] == "2 errors: the drawer rules are checked once the file's shape is right"


def test_validate_fails_on_a_broken_rule(drawer, capsys):
    data = json.loads(drawer.read_text(encoding="utf-8"))
    next(b for b in data["bins"] if b["code"] == "X3")["placement"]["level"] = 3  # in mid-air
    drawer.write_text(json.dumps(data), encoding="utf-8")
    assert cli.main(["validate"]) == 1
    out = capsys.readouterr().out
    assert "ERROR   X3    not supported at col " in out
    assert out.splitlines()[-1].endswith("1 errors, 1 warnings")


@pytest.mark.parametrize(
    ("args", "says"),
    [
        (["--move", "NOPE"], "There is no bin NOPE."),
        (["--move", "M1"], "M1 has bins on top of it: lift U1 first."),
        (["--size", "2x2", "--category", "U"], "size must be width x depth x height"),
        (
            ["--size", "2x2x0", "--category", "U"],
            "size must be width, depth and height as positive",
        ),
        (["--size", "2x2x1", "--category", "Q"], "Unknown category 'Q'; use one of W, B, "),
        (
            ["--size", "2x2x1", "--category", "U", "--usage", "9"],
            "usage must be one of 1, 2, 3, 4.",
        ),
    ],
)
def test_suggest_says_why_it_cant_help(drawer, capsys, args, says):
    assert cli.main(["suggest", *args]) == 2
    assert says in capsys.readouterr().out


@pytest.mark.parametrize("args", [[], ["--size", "2x2x1"], ["--category", "U", "--usage", "2"]])
def test_suggest_needs_a_size_and_a_category_or_a_bin(drawer, capsys, args):
    with pytest.raises(SystemExit) as stopped:
        cli.main(["suggest", *args])
    assert stopped.value.code == 2
    assert "give --size and --category, or --move CODE" in capsys.readouterr().err


def test_suggest_does_not_offer_a_bin_the_spot_it_is_in(drawer, capsys):
    assert cli.main(["suggest", "--move", "X3", "--top", "500"]) == 0
    out = capsys.readouterr().out
    assert "cols 9\u201310, rows 7\u20138, level 2:" not in out  # where X3 is, on X2
    assert "cols 9\u201310, rows 7\u20138, level 1: slide it under X2 " in out  # a swap


def test_there_is_no_edit_command(capsys):
    """Changes go through the app, so the drawer is backed up, logged and announced."""
    with pytest.raises(SystemExit) as stopped:
        cli.main(["edit", "set", "B1", "usage=2"])
    assert stopped.value.code == 2
    assert "invalid choice: 'edit'" in capsys.readouterr().err


def test_env_file_is_read_before_the_command(drawer, tmp_path, monkeypatch, capsys):
    other = tmp_path / "other.json"
    shutil.copy(FIXTURE, other)
    env_file = tmp_path / ".env"
    env_file.write_text(f"DRAWER_FILE={other}\n")
    monkeypatch.delenv("DRAWER_FILE", raising=False)
    assert cli.main(["--env-file", str(env_file), "validate"]) == 0
    monkeypatch.delenv("DRAWER_FILE", raising=False)  # load_env_file set it for real
    assert "36 bins" in capsys.readouterr().out
