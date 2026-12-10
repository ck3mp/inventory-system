"""Command line: run the web app, check its health, or use the layout tools.

    inventory serve [--reload]   run the web app until SIGTERM/SIGINT
    inventory --healthcheck      exit 0 if the running app answers /api/health
    inventory validate [FILE]    check the drawer (exit 1 on errors)
    inventory suggest ...        suggest homes for a bin (see `inventory suggest --help`)
    inventory improve [--json]   moves that would make the layout better

The layout tools only read the drawer. They use the app's drawer file (DRAWER_FILE, else
DATA_DIR/drawer.json) unless given one. Changes go through the app. Put `--env-file PATH`
first to read settings from a file.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import urllib.request
from collections.abc import Callable, MutableMapping

from . import __version__
from .config import Config, ConfigError
from .logfile import DailyFileHandler

LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)-9s %(message)s"
LOG_DATEFMT = "%Y-%m-%d %H:%M:%S"
HEALTHCHECK_TIMEOUT_S = 4.0  # the image's HEALTHCHECK allows 5 s
# On SIGTERM, wait this long for open requests, then close the rest. `docker stop`
# allows 10 s. Live-update streams end at once (see api/server.py); with --reload they
# are cut off when this runs out.
SHUTDOWN_GRACE_S = 3

# The layout tools, and what each is for. They're imported when one runs, not here: the
# image's health check starts this module every 30 seconds and needs none of them.
TOOLS = {
    "validate": "check the drawer against the rules",
    "suggest": "suggest homes for a new or moved bin",
    "improve": "list moves that would make the layout better",
}

_logging_configured = False


def load_env_file(path: str, environ: MutableMapping[str, str] | None = None) -> int:
    """Load `KEY=VALUE` lines the way `docker run --env-file` does: the value
    is everything after the first `=`, verbatim (no quote stripping); blank
    lines and `#` comments are skipped; variables already in the environment
    win. Returns how many variables were set."""
    env = os.environ if environ is None else environ
    count = 0
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            if key and key not in env:
                env[key] = value.strip()
                count += 1
    return count


def setup_logging(cfg: Config) -> None:
    """stdout, plus one file per day under LOG_DIR. Safe to call twice (the
    reloader's worker process calls it again from create_app)."""
    global _logging_configured
    if _logging_configured:
        return
    _logging_configured = True
    level = getattr(logging, cfg.log_level, logging.INFO)
    logging.basicConfig(level=level, format=LOG_FORMAT, datefmt=LOG_DATEFMT, stream=sys.stdout)
    logging.getLogger("uvicorn.access").setLevel(access_log_level(level))
    _add_file_log(cfg, logging.getLogger("main"))


def access_log_level(level: int) -> int:
    """uvicorn logs each request at INFO. Show them only at DEBUG: at INFO the
    healthcheck alone would add a line every 30 s."""
    return logging.INFO if level <= logging.DEBUG else logging.WARNING


def _add_file_log(cfg: Config, log: logging.Logger) -> DailyFileHandler | None:
    """Also write the log to one file per day under LOG_DIR, so it survives
    the container being recreated. A directory that can't be written is
    reported and skipped; stdout logging carries on."""
    if not cfg.log_dir:
        return None
    try:
        handler = DailyFileHandler(cfg.log_dir, cfg.log_retention_days)
    except OSError as e:
        log.warning("file logging off: cannot write to %s: %s", cfg.log_dir, e)
        return None
    handler.setFormatter(logging.Formatter(LOG_FORMAT, LOG_DATEFMT))
    logging.getLogger().addHandler(handler)
    log.info(
        "logging to %s, one file per day, keeping %d days%s",
        cfg.log_dir,
        cfg.log_retention_days,
        f" (removed {len(handler.pruned)} older)" if handler.pruned else "",
    )
    return handler


def _healthcheck() -> int:
    try:
        cfg = Config.from_env()
    except ConfigError:
        return 1
    host = "127.0.0.1" if cfg.host in ("0.0.0.0", "::", "") else cfg.host
    if ":" in host:
        host = f"[{host}]"
    try:
        with urllib.request.urlopen(
            f"http://{host}:{cfg.port}/api/health", timeout=HEALTHCHECK_TIMEOUT_S
        ) as response:
            return 0 if response.status == 200 else 1
    except (OSError, ValueError):  # URLError is an OSError
        return 1


def _run_tool(name: str, args: list[str]) -> int:
    """Run a layout tool against the app's drawer file unless one is given."""
    from .layout import improve, suggest, validate

    try:
        drawer = str(Config.from_env().drawer_file)
    except ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 1
    # Each takes the command as typed and the drawer file to use when none is given.
    tools: dict[str, Callable[[list[str], str], int]] = {
        "validate": validate.main,
        "suggest": suggest.main,
        "improve": improve.main,
    }
    return tools[name]([f"inventory {name}", *args], drawer)


def _serve(cfg: Config, reload: bool) -> int:
    import uvicorn

    from .api.app import create_app
    from .api.drawer import read_drawer
    from .api.server import Server

    setup_logging(cfg)
    log = logging.getLogger("main")
    log.info("inventory-system %s", __version__)
    log.info("drawer file %s: %s", cfg.drawer_file, read_drawer(cfg.drawer_file).describe())
    log.info("backups in %s, kept %d days", cfg.backups, cfg.backup_retention_days)
    log.info("frontend: %s", cfg.static_dir or "not built, serving the API only")
    if cfg.allowed_hosts != ("*",):
        log.info("allowed hosts: %s", ", ".join(cfg.allowed_hosts))
    log.info("listening on http://%s:%d", cfg.host, cfg.port)
    if reload:
        # The reloader imports the app in a worker process, which reads the
        # (inherited) environment itself.
        uvicorn.run(
            "inventory.api.app:create_app",
            factory=True,
            reload=True,
            reload_dirs=[os.path.dirname(__file__)],
            host=cfg.host,
            port=cfg.port,
            log_config=None,
            timeout_graceful_shutdown=SHUTDOWN_GRACE_S,
        )
    else:
        app = create_app(cfg)
        config = uvicorn.Config(
            app,
            host=cfg.host,
            port=cfg.port,
            log_config=None,
            timeout_graceful_shutdown=SHUTDOWN_GRACE_S,
        )
        Server(config, on_exit=app.state.store.close).run()
    return 0


def _split_env_file(argv: list[str]) -> tuple[str | None, list[str]]:
    if len(argv) >= 2 and argv[0] == "--env-file":
        return argv[1], argv[2:]
    if argv and argv[0].startswith("--env-file="):
        return argv[0].partition("=")[2], argv[1:]
    return None, argv


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    env_file, rest = _split_env_file(argv)
    if env_file:
        try:
            load_env_file(env_file)
        except OSError as e:
            print(f"config error: cannot read {env_file}: {e.strerror}", file=sys.stderr)
            return 1

    # The layout tools parse their own arguments.
    if rest and rest[0] in TOOLS:
        return _run_tool(rest[0], rest[1:])

    ap = argparse.ArgumentParser(
        prog="inventory",
        description="Where everything is in a stacked Gridfinity drawer. Configure with env "
        "vars; see README.",
    )
    ap.add_argument(
        "--env-file",
        metavar="PATH",
        help="load KEY=VALUE settings from this file first; must come first (Docker "
        "--env-file syntax; variables already set in the environment win)",
    )
    ap.add_argument(
        "--healthcheck",
        action="store_true",
        help="exit 0 if the running app answers /api/health (Docker HEALTHCHECK)",
    )
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", metavar="COMMAND")
    serve = sub.add_parser("serve", help="run the web app")
    serve.add_argument("--reload", action="store_true", help="restart on code changes (dev)")
    for name, what in TOOLS.items():
        sub.add_parser(name, help=what, add_help=False)
    args = ap.parse_args(rest)

    if args.healthcheck:
        return _healthcheck()
    if args.command != "serve":
        ap.print_help()
        return 2

    try:
        cfg = Config.from_env()
    except ConfigError as e:
        print(f"config error: {e}", file=sys.stderr)
        return 1
    return _serve(cfg, args.reload)
