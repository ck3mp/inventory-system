# CLAUDE.md

Checks: `uv lock --check`, `uv run pytest -q`, `uv run ruff check .`,
`uv run ruff format --check .`, `uv run mypy`, and `npm run check` in `frontend/` (lint,
type check, tests and build).

Inventory system for a stacked Gridfinity drawer: a web app being built in this repo and
deployed with Docker to the owner's NAS. The layout rules are done. `docs/SPEC.md` has
what to build, the decisions behind it and the phase plan.

## Read first
- `docs/SPEC.md`: what to build, the API, the design and iPhone requirements, the plan and
  the definition of done.
- `docs/LAYOUT_RULES.md`: coordinates, stacking rules, placement scoring and codes.
- `docs/reference/print/*.png`: how the maps and print pages should look. These are local
  only (they show the real drawer, so git ignores them); a fresh clone doesn't have them.
- README, "Synology NAS": the NAS is a Synology, and folder permissions there need care.
  Keep Synology-specific notes in that section, not in the general ones.

## The drawer file is data
The repo is public, and the live `drawer.json` never goes into it:
- Never commit `drawer.json`, or anything made from it (renders, screenshots, copied
  test data). Tests and demos use the made-up `tests/fixtures/sample-drawer.json`.
- **Where it lives:** `/data/drawer.json` in the container on the NAS, which is
  `inventory-system/data/drawer.json` in the NAS's `docker` share. That is the only live
  copy. Never edit a copy on the Mac.
- **How tools find it:** `--file`, else the `DRAWER_FILE` environment variable, else
  `data/drawer.json` in the checkout.
- **Claude chats** edit the NAS copy over SMB, with the `docker` share mounted on the Mac:
  `DRAWER_FILE=/Volumes/docker/inventory-system/data/drawer.json python3 -m inventory.layout.edit …`.
- Never change its structure without bumping `schema_version` and updating the schema, the
  tools and the tests together.
- Save it only through `inventory.layout.model.save`, so the formatting stays stable.
- Never save a `drawer.json` that fails `python -m inventory.layout.validate`.

## Commands
```bash
uv sync                                                    # dev environment in .venv
uv run python -m inventory.layout.validate                 # check the drawer (exit 1 on errors)
uv run python -m inventory.layout.suggest --size 2x2x1 --usage 2 --category U
uv run python -m inventory.layout.suggest --move X4
uv run python -m inventory.layout.edit --dry-run add --name "USB-C cables" --category U --size 2x2x1 --usage 2 --at 10,5,4
uv run python -m inventory.layout.edit move X4 --slide-under E5
uv run python -m inventory.layout.edit renumber
uv run python -m tools.claude.render_canvas /tmp/print --plain   # old print pages, until F9 ships
uv run pytest

uv run inventory serve --reload                            # backend on http://127.0.0.1:8000
cd frontend && npm run dev                                 # frontend on :5173, proxies /api
uv run inventory validate                                  # the tools, with the app's settings
uv run inventory --env-file .env serve                     # settings from .env (see .env.example)
docker compose -f docker-compose.dev.yml up -d --build     # the image, on http://localhost:8420
uv run python -m inventory.api.openapi && (cd frontend && npm run api-types)   # after an API change
```
Add `DRAWER_FILE=tests/fixtures/sample-drawer.json` to try them on the sample drawer. The
app and `edit` write to that file, so give `serve` a copy (see README, "Running from
source").

`inventory/layout` must stay standard-library only. `python3 -m inventory.layout.<tool>`
must keep working from a plain checkout with nothing installed, because Claude chats run
it that way. So `inventory/__init__.py` must stay standard-library only as well.

## Conventions
- Columns run left to right from 1, rows from the front from 1, and levels from the floor
  from 1. The front of the drawer is at the bottom of every map. Never assume the grid is
  20 × 10; read it from the data.
- Say "level" for height. Avoid "layer" in the UI except for "Level map".
- British English in the UI.
- Every change to the drawer goes through `inventory.layout.ops`, which checks the result
  against the rules. The command line and the API are thin wrappers over it; in the app,
  `DrawerStore.apply` runs it, checks the ETag, takes the backup and saves.
- After changing the API, regenerate `frontend/openapi.json` and
  `frontend/src/api-types.ts` (see Commands) and commit both. pytest and `npm run check`
  fail until they match.
- The backend imports `inventory.layout` and never copies the rules. If the frontend needs
  rule logic, it calls the API.
- iPhone Safari is a first-class target: follow "Design and devices" in the spec.
- For any rule or placement change, add tests with small hand-built drawers
  (`tests/drawers.py::tiny`). Use the sample fixture for whole-drawer behaviour.
- The sample fixture is written by `model.save`, and
  `test_save_keeps_the_stable_format` compares it byte for byte. Change it only on
  purpose, and keep it valid and made-up.
- Record notable changes in `CHANGELOG.md` under `[Unreleased]`.

## Layout of the repo
```
inventory/layout/           model, validate, derive, ops (changes), suggest, edit (CLI); stdlib only
inventory/api/              FastAPI app: store.py (the file in memory, watcher, backups),
                            routes.py, schemas.py (the API's models), errors.py, server.py
inventory/cli.py            the `inventory` command: serve, healthcheck, the layout tools
inventory/config.py         settings from environment variables
frontend/                   React, TypeScript and Vite; Node pinned in .nvmrc
frontend/codegen/           openapi-typescript, with its own TypeScript 5 (see the spec)
schema/drawer.schema.json   JSON Schema for drawer.json
tests/                      pytest; drawers.py builds tiny drawers; fixtures/sample-drawer.json is made-up
tools/claude/               old Claude-chat helpers (claude.ai sheet, print canvas); delete with F9
docs/                       spec, layout rules; reference/print/ is local only
Dockerfile                  frontend build, uv builder, slim runtime (uid 1000 unless compose sets user:)
.github/                    publish workflow (CI and GHCR) and Dependabot
```

## Versioning and releases

The version lives only in `pyproject.toml` (`version = ...`). The app reads it at runtime
through `importlib.metadata`; never hard-code it anywhere else, including
`frontend/package.json`. Bump it with `uv version`, which also updates `uv.lock`, so
`uv lock --check` stays green. Use semantic versioning: new features are minor; fixes are
patches.

`main` has the "No pushes to main" ruleset (no deletion, no force-push). Every change goes
through a branch and a pull request.

1. `git checkout -b release-X.Y.Z` from an up-to-date `main` (release commits can ride on
   the same branch as the changes they ship).
2. `uv version --bump minor` (or `patch` / `major`, or `uv version X.Y.Z`).
3. In `CHANGELOG.md`:
   - rename `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD`;
   - add a fresh, empty `## [Unreleased]` above it;
   - update the compare links at the bottom: `[Unreleased]` becomes `vX.Y.Z...HEAD`, and
     a new `[X.Y.Z]` link is `vPREV...vX.Y.Z`.
4. Run the checks, then:
   - commit as `Release X.Y.Z`;
   - `git push -u origin release-X.Y.Z`;
   - `gh pr create`, then `gh pr merge --merge --delete-branch`.

   CI does not run on PRs, so the local checks are the gate.
5. `git checkout main && git pull`, then tag the merge commit and push only the tag:
   `git tag -a vX.Y.Z -m "Release X.Y.Z" && git push origin vX.Y.Z`.
   CI checks that the tag equals `uv version --short` and publishes the image to
   `ghcr.io/ck3mp/inventory-system` as `:X.Y.Z`, `:X.Y` and `:latest`. Confirm with
   `gh run list`.
