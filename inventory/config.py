"""Environment-driven configuration for the web app.

Everything is a plain env var so the same settings work for `docker run -e`,
compose `environment:`/`env_file`, and a bare-metal shell. The image sets
DATA_DIR=/data, HOST=0.0.0.0 and STATIC_DIR=/app/static; outside the image
the defaults suit development: the checkout's data/drawer.json, localhost,
and frontend/dist if it has been built.

Backups always go somewhere: BACKUP_DIR, else DATA_DIR/backups, else a
`backups` folder beside the drawer file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .layout import model

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")

# The healthcheck and a browser on the host itself always get through,
# whatever ALLOWED_HOSTS says.
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")

__all__ = ["LOCAL_HOSTS", "LOG_LEVELS", "Config", "ConfigError", "parse_allowed_hosts"]


class ConfigError(ValueError):
    pass


# ---------------------------------------------------------------------------
# env helpers (the same rules as smartthings-pushover: blank means default)
# ---------------------------------------------------------------------------
def _env(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    if v is None:
        return default
    v = v.strip()
    return v if v != "" else default


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as e:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from e


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError as e:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from e


def _env_port(name: str, default: int) -> int:
    port = _env_int(name, default)
    if not (1 <= port <= 65535):
        raise ConfigError(f"{name} out of range: {port}")
    return port


def parse_allowed_hosts(raw: str | None) -> tuple[str, ...]:
    """`nas.local, 192.168.1.10` -> those names plus the local ones. Blank or
    `*` allows any host name."""
    names = [h.strip().lower() for h in (raw or "").split(",") if h.strip()]
    if not names or "*" in names:
        return ("*",)
    return tuple(dict.fromkeys([*names, *LOCAL_HOSTS]))


@dataclass(frozen=True)
class Config:
    drawer_file: Path
    data_dir: Path | None = None
    static_dir: Path | None = None  # built frontend; None serves the API only
    host: str = "127.0.0.1"
    port: int = 8000
    allowed_hosts: tuple[str, ...] = ("*",)
    log_level: str = "INFO"
    log_dir: Path | None = None  # daily log files; None disables
    log_retention_days: int = 28
    backup_dir: Path | None = None  # None: a backups folder beside the drawer file
    backup_retention_days: int = 365
    watch_interval_s: float = 1.0  # how often the drawer file is checked for outside edits

    @property
    def backups(self) -> Path:
        """Where dated backups of the drawer file go."""
        return self.backup_dir or self.drawer_file.parent / "backups"

    @classmethod
    def from_env(cls) -> Config:
        data_raw = _env("DATA_DIR")
        data_dir = Path(data_raw).expanduser() if data_raw else None

        drawer_raw = _env("DRAWER_FILE")
        if drawer_raw:
            drawer_file = Path(drawer_raw).expanduser()
        elif data_dir is not None:
            drawer_file = data_dir / "drawer.json"
        else:
            drawer_file = model.DEFAULT_PATH

        static_raw = _env("STATIC_DIR")
        if static_raw:
            static_dir: Path | None = Path(static_raw).expanduser()
        else:
            built = model.REPO_ROOT / "frontend" / "dist"
            static_dir = built if (built / "index.html").is_file() else None

        log_level = (_env("LOG_LEVEL") or "INFO").upper()
        if log_level not in LOG_LEVELS:
            raise ConfigError(f"LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}")

        log_raw = _env("LOG_DIR")
        if log_raw:
            log_dir: Path | None = Path(log_raw).expanduser()
        else:
            log_dir = data_dir / "logs" if data_dir is not None else None
        log_retention_days = _env_int("LOG_RETENTION_DAYS", 28)
        if log_retention_days < 1:
            raise ConfigError(f"LOG_RETENTION_DAYS must be at least 1, got {log_retention_days}")

        backup_raw = _env("BACKUP_DIR")
        if backup_raw:
            backup_dir: Path | None = Path(backup_raw).expanduser()
        else:
            backup_dir = data_dir / "backups" if data_dir is not None else None
        backup_retention_days = _env_int("BACKUP_RETENTION_DAYS", 365)
        if backup_retention_days < 1:
            raise ConfigError(
                f"BACKUP_RETENTION_DAYS must be at least 1, got {backup_retention_days}"
            )
        watch_interval_s = _env_float("WATCH_INTERVAL_S", 1.0)
        if not 0 < watch_interval_s <= 60:
            raise ConfigError(
                f"WATCH_INTERVAL_S must be more than 0 and at most 60, got {watch_interval_s:g}"
            )

        return cls(
            drawer_file=drawer_file,
            data_dir=data_dir,
            static_dir=static_dir,
            host=_env("HOST") or "127.0.0.1",
            port=_env_port("PORT", 8000),
            allowed_hosts=parse_allowed_hosts(_env("ALLOWED_HOSTS")),
            log_level=log_level,
            log_dir=log_dir,
            log_retention_days=log_retention_days,
            backup_dir=backup_dir,
            backup_retention_days=backup_retention_days,
            watch_interval_s=watch_interval_s,
        )
