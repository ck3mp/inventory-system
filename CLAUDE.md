# CLAUDE.md

Checks: `uv lock --check`, `uv run pytest -q`, `uv run ruff check .`,
`uv run ruff format --check .`, `uv run mypy`, `npm run check` in `frontend/` (lint,
type check, tests and build), and `npm run e2e` in `frontend/` (Playwright end to end;
`npx playwright install chromium webkit` once).

A standalone web app that keeps a stacked Gridfinity drawer well organised: where every
bin should go, what to lift to reach it, and moves that would improve the layout. It is
built in this repo and deployed with Docker to the owner's NAS. The layout rules are done.
`docs/SPEC.md` has what to build, the decisions behind it and the phase plan.

The app is the only way the drawer changes. It started as Claude chats that edited
`drawer.json` directly and printed maps; both are gone (see "Clean-up" in the spec).
Don't add anything for printing or for editing the file from outside the app.

## Read first
- `docs/SPEC.md`: what to build, the API, the design and iPhone requirements, the plan and
  the definition of done.
- `docs/LAYOUT_RULES.md`: coordinates, stacking rules, placement scoring and codes.
- README, "Synology NAS": the NAS is a Synology, and folder permissions there need care.
  Keep Synology-specific notes in that section, not in the general ones.

## The drawer file is data
The repo is public, and the live `drawer.json` never goes into it:
- Never commit `drawer.json`, or anything made from it (renders, screenshots, copied
  test data). Tests and demos use the made-up `tests/fixtures/sample-drawer.json`.
- **Where it lives:** `/data/drawer.json` in the container on the NAS, which is
  `inventory-system/data/drawer.json` in the NAS's `docker` share. That is the only live
  copy. Never edit a copy on the Mac.
- **How the app and tools find it** (`inventory.config`): a path given to the tool, else
  the `DRAWER_FILE` environment variable, else `DATA_DIR/drawer.json`, else
  `data/drawer.json` in the checkout.
- **Only the app changes it.** Never edit the live file, from a chat, by hand or over
  the SMB mount (`/Volumes/docker/inventory-system/data`). If asked to change the real
  drawer, use the running app's API (`/api/docs` on the NAS) with `If-Match`, like any
  other client, so the change is checked, backed up and logged. Reading the file is fine.
- Its structure is described once, by the models in `inventory/layout/document.py`.
  Never change it without bumping `schema_version`, regenerating
  `schema/drawer.schema.json` (see Commands) and updating the tools and the tests
  together.
- Save it only through `inventory.layout.model.save`, so the formatting stays stable.
- Never save a `drawer.json` that fails `inventory validate`.

## Commands
```bash
uv sync                                                    # dev environment in .venv
uv run inventory validate                                  # check the drawer (exit 1 on errors)
uv run inventory suggest --size 2x2x1 --usage 2 --category U
uv run inventory suggest --move X4
uv run inventory improve
uv run pytest

uv run inventory serve --reload                            # backend on http://127.0.0.1:8000
cd frontend && npm run dev                                 # frontend on :5173, proxies /api
cd frontend && npm run e2e                                 # end-to-end tests, on a copy of the sample
uv run inventory --env-file .env serve                     # settings from .env (see .env.example)
docker compose -f docker-compose.dev.yml up -d --build     # the image, on http://localhost:8420
uv run python -m inventory.api.openapi && (cd frontend && npm run api-types)   # after an API or rule change
uv run python -m inventory.layout.document                 # after changing document.py
```
Add `DRAWER_FILE=tests/fixtures/sample-drawer.json` to try them on the sample drawer. The
app writes to that file, so give `serve` a copy (see README, "Running from source").

`inventory/layout` holds the rules and no web code: it never imports FastAPI or
`inventory.api`. It may use libraries. The command-line tools (`validate`, `suggest`,
`improve`) only read the drawer; nothing but the app's store writes it.

## Conventions
- Columns run left to right from 1, rows from the front from 1, and levels from the floor
  from 1. The front of the drawer is at the bottom of every map. Never assume the grid is
  20 × 10; read it from the data.
- Say "level" for height. Avoid "layer" in the UI except for "Level map".
- The map's "From above" view is what you see looking down: the highest bin in each
  square, at any level. It isn't the top level, so it always shows each bin's depth; never
  call it the "top view" or "top level".
- British English in the UI.
- Every change to the drawer goes through `inventory.layout.ops`, which checks the result
  against the rules. The API is a thin wrapper over it: `DrawerStore.apply` runs it,
  checks the ETag, takes the backup and saves.
- After changing the API, regenerate `frontend/openapi.json` and
  `frontend/src/api-types.ts` (see Commands) and commit both. pytest and `npm run check`
  fail until they match. The same command writes `frontend/src/test/sample-view.json`, the
  sample drawer as the API serves it, which the frontend's tests use; rerun it after
  changing the rules or the sample fixture too.
- The backend imports `inventory.layout` and never copies the rules. If the frontend needs
  rule logic, it calls the API.
- iPhone Safari is a first-class target: follow "Design and devices" in the spec.
- Colours and animation timings come from `frontend/src/styles/tokens.css`, never
  hard-coded in a component, in CSS or in TypeScript. Spacing, corner radii, type sizes
  and the touch size use a token when one has the value and the meaning. A size that
  belongs to one component and has no token, such as a swatch's or a map label's, is
  written where it's used. Components style themselves with CSS Modules. Anything
  coloured by its category uses `categoryProps` and `--cat-bg`, `--cat-fg` and
  `--cat-edge`. Write CSS without vendor prefixes: the build adds the ones Safari needs,
  and if both are written it drops the standard property, which Chrome needs.
- On a touch screen everything that can be tapped is at least `--touch` each way, and
  text fields are 16 px or more. The iPhone's layout does that by default; a control that
  is smaller in the desktop layout grows under `@media (pointer: coarse)`, because an
  iPad uses that layout. `npm run e2e` checks every screen on both.
- For any rule or placement change, add tests with small hand-built drawers
  (`tests/drawers.py::tiny`). Use the sample fixture for whole-drawer behaviour.
- The sample fixture is written by `model.save`, and
  `test_save_keeps_the_stable_format` compares it byte for byte. Change it only on
  purpose, and keep it valid and made-up.
- Record notable changes in `CHANGELOG.md` under `[Unreleased]`.

## Layout of the repo
```
inventory/layout/           document (the file's structure), model, validate, derive, ops (changes), suggest,
                            improve (the drawer's score and better spots)
inventory/api/              FastAPI app: store.py (the file in memory, backups),
                            routes.py, schemas.py (the API's models), errors.py, server.py
inventory/cli.py            the `inventory` command: serve, healthcheck, the layout tools
inventory/config.py         settings from environment variables
frontend/                   React, TypeScript and Vite; Node pinned in .nvmrc
frontend/e2e/               Playwright tests for the definition of done (real backend, sample copy)
frontend/codegen/           openapi-typescript, with its own TypeScript 5 (see the spec)
schema/drawer.schema.json   JSON Schema for drawer.json, generated from layout/document.py
tests/                      pytest; drawers.py builds tiny drawers; fixtures/sample-drawer.json is made-up
docs/                       spec, layout rules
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
