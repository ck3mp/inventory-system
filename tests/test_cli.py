import logging
import shutil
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


def test_tools_use_the_apps_drawer_file(drawer, capsys):
    assert cli.main(["validate"]) == 0
    assert "36 bins" in capsys.readouterr().out
    assert cli.main(["suggest", "--size", "2x2x1", "--usage", "2", "--category", "U"]) == 0
    assert capsys.readouterr().out.startswith("1. cols 9\u201310, rows 1\u20132, level 2")
    assert cli.main(["improve"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Drawer total 511.8 (lower is better)\n1. U3 to cols 9\u201310")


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
