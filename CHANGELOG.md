# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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

[Unreleased]: https://github.com/ck3mp/inventory-system/commits/main
