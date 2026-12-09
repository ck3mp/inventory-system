import os
from pathlib import Path

import pytest

from inventory.config import Config, ConfigError, parse_allowed_hosts
from inventory.layout import model

VARS = (
    "DATA_DIR",
    "DRAWER_FILE",
    "STATIC_DIR",
    "HOST",
    "PORT",
    "ALLOWED_HOSTS",
    "LOG_LEVEL",
    "LOG_DIR",
    "LOG_RETENTION_DAYS",
    "BACKUP_DIR",
    "BACKUP_RETENTION_DAYS",
    "WATCH_INTERVAL_S",
)


@pytest.fixture
def env(monkeypatch):
    for k in list(os.environ):
        if k in VARS:
            monkeypatch.delenv(k, raising=False)
    return monkeypatch


def test_defaults_suit_development(env):
    cfg = Config.from_env()
    assert cfg.drawer_file == model.DEFAULT_PATH
    assert cfg.data_dir is None
    assert cfg.host == "127.0.0.1" and cfg.port == 8000
    assert cfg.allowed_hosts == ("*",)
    assert cfg.log_level == "INFO"
    assert cfg.log_dir is None and cfg.log_retention_days == 28


def test_data_dir_holds_the_drawer_and_the_logs(env):
    env.setenv("DATA_DIR", "/data")
    cfg = Config.from_env()
    assert cfg.drawer_file == Path("/data/drawer.json")
    assert cfg.log_dir == Path("/data/logs")


def test_drawer_file_and_log_dir_win_over_data_dir(env):
    env.setenv("DATA_DIR", "/data")
    env.setenv("DRAWER_FILE", "/elsewhere/drawer.json")
    env.setenv("LOG_DIR", "/var/log/inventory")
    cfg = Config.from_env()
    assert cfg.drawer_file == Path("/elsewhere/drawer.json")
    assert cfg.log_dir == Path("/var/log/inventory")


def test_blank_values_mean_default(env):
    env.setenv("PORT", "")
    env.setenv("LOG_LEVEL", "  ")
    env.setenv("ALLOWED_HOSTS", "")
    cfg = Config.from_env()
    assert cfg.port == 8000 and cfg.log_level == "INFO" and cfg.allowed_hosts == ("*",)


def test_static_dir_from_env(env, tmp_path):
    env.setenv("STATIC_DIR", str(tmp_path))
    assert Config.from_env().static_dir == tmp_path


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("PORT", "eighty", "PORT must be an integer"),
        ("PORT", "70000", "PORT out of range"),
        ("LOG_LEVEL", "LOUD", "LOG_LEVEL must be one of"),
        ("LOG_RETENTION_DAYS", "0", "LOG_RETENTION_DAYS must be at least 1"),
    ],
)
def test_bad_values_are_reported(env, name, value, message):
    env.setenv(name, value)
    with pytest.raises(ConfigError, match=message):
        Config.from_env()


def test_allowed_hosts_always_include_the_local_ones():
    assert parse_allowed_hosts("NAS.local, 192.168.1.10") == (
        "nas.local",
        "192.168.1.10",
        "localhost",
        "127.0.0.1",
        "::1",
    )
    assert parse_allowed_hosts("nas.local,*") == ("*",)
    assert parse_allowed_hosts(None) == ("*",)


def test_backups_go_beside_the_drawer_file_without_data_dir(env):
    env.setenv("DRAWER_FILE", "/somewhere/drawer.json")
    cfg = Config.from_env()
    assert cfg.backup_dir is None
    assert cfg.backups == Path("/somewhere/backups")
    assert cfg.backup_retention_days == 365
    assert cfg.watch_interval_s == 1.0


def test_data_dir_holds_the_backups_and_backup_dir_wins(env):
    env.setenv("DATA_DIR", "/data")
    assert Config.from_env().backups == Path("/data/backups")
    env.setenv("BACKUP_DIR", "/archive")
    assert Config.from_env().backups == Path("/archive")


def test_backup_and_watch_settings_are_checked(env):
    env.setenv("BACKUP_RETENTION_DAYS", "30")
    env.setenv("WATCH_INTERVAL_S", "0.5")
    cfg = Config.from_env()
    assert (cfg.backup_retention_days, cfg.watch_interval_s) == (30, 0.5)
    for name, value, message in [
        ("BACKUP_RETENTION_DAYS", "0", "at least 1"),
        ("BACKUP_RETENTION_DAYS", "a year", "must be an integer"),
        ("WATCH_INTERVAL_S", "0", "more than 0"),
        ("WATCH_INTERVAL_S", "soon", "must be a number"),
    ]:
        env.setenv(name, value)
        with pytest.raises(ConfigError, match=message):
            Config.from_env()
        env.delenv(name)
