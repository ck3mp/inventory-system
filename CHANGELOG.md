# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- A "Synology NAS" section in the README: where the deployment lives, the account in
  `user:`, and the data folder's permissions. A folder made over SMB isn't writable by
  the container; the fix is to give `data/` to your account in Linux mode
  (`chown -R 1026:100 data && chmod -R u+rwX data`), which drops the Synology access
  list. Synology notes are kept out of the general sections.

### Changed

- `docker-compose.yml` runs the app as your NAS account (`user: "1026:100"`, the first
  account on a Synology NAS), so the files it writes, such as the daily logs, stay
  editable over SMB and the other way round. The README no longer says to `chown` the
  data folder to uid 1000, and explains how to check who the app runs as.
- The docs give the real path for Claude chats:
  `DRAWER_FILE=/Volumes/docker/inventory-system/data/drawer.json`. The switchover to the
  NAS is done.

## [0.1.0] - 2026-12-09

### Added

- The first piece of the web app: a FastAPI backend in `inventory/api` with
  `GET /api/health` and `GET /api/drawer` (the document, its issues and a summary, with an
  ETag and `304` for an unchanged file), and a placeholder page that shows whether the
  drawer file is valid. A missing, unreadable or broken file is reported, not a crash.
- The `inventory` command: `serve` (with `--reload` for development), `--healthcheck`,
  `--version`, and `validate`, `suggest` and `edit` using the app's settings. Settings
  are environment variables, listed in `.env.example`, and can be read with `--env-file`.
- Daily log files, `inventory-YYYY-MM-DD.log`, in `DATA_DIR/logs`, kept for
  `LOG_RETENTION_DAYS` (28).
- The frontend project in `frontend/`: React, TypeScript and Vite, checked with oxlint,
  `tsc` and Vitest. Node is pinned in `frontend/.nvmrc`.
- A Docker image for amd64 and arm64: the frontend built once, the locked Python
  dependencies, running as uid 1000 with a `/data` volume and a health check.
  `docker-compose.yml` runs the published image on port 8420; `docker-compose.dev.yml`
  builds it locally.
- CI on GitHub Actions: on `main` and `v*` tags it runs the checks and publishes the image
  to `ghcr.io/ck3mp/inventory-system`. Dependabot proposes weekly updates for uv, npm,
  the actions and the base images.

### Changed

- The project is managed with uv: `pyproject.toml`, `uv.lock`, and Python 3.12 pinned in
  `.python-version`. `requirements-dev.txt` is gone. The checks are pytest, ruff (lint and
  format) and mypy.
- The layout tools moved from `tools/layout` to the `inventory.layout` package. Run them
  as `python -m inventory.layout.validate` (and `suggest`, `edit`). Claude-chat
  instructions that mention `tools.layout` need the new name.
- `drawer.json` is data and is no longer kept in git. The tools read `--file`, else the
  new `DRAWER_FILE` environment variable, else `data/drawer.json` in the checkout, which
  git ignores.
- Tests use a made-up sample drawer, `tests/fixtures/sample-drawer.json` (12 × 8 × 4,
  36 bins), instead of the real one. The reference print renders are kept locally, not
  in git.
- `docs/SPEC.md` now covers the NAS deployment, the real stack, delivery and operations,
  the design and iPhone requirements, testing and the phase plan. `CLAUDE.md` and
  `README.md` were rewritten to match.

[Unreleased]: https://github.com/ck3mp/inventory-system/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/ck3mp/inventory-system/releases/tag/v0.1.0
