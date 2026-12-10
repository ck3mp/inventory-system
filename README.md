# inventory-system

> Built with the assistance of [Claude](https://www.anthropic.com/claude), Anthropic's AI
> model: the layout rules, the web app in Claude Code (Claude Opus 5.5), and the review
> and fixes in 1.1.0 (Claude Fable 5.2).

Where everything is in a stacked Gridfinity drawer, and what to lift to get it.

Bins in a Gridfinity drawer stack up to four high, so finding something often means
lifting other bins first, and a drawer that isn't arranged well buries the things you use
most. This web app keeps a record of every bin: what's in it, its size, how often it's
used and exactly where it sits (column, row and level). It keeps the layout within the
stacking rules, finds the best home for each bin (busy bins at the front and on top,
categories together), points out moves that would improve the layout, and tells you what
to lift to reach any bin.

**Status:** the drawer rules, the command-line tools and the web app's [API](#api) are
done, and the app runs in Docker, in light and dark, on desktop and on the iPhone, where
it can be added to the home screen. It shows the drawer map from above and level by
level, each bin's details with what to lift to reach it, search that forgives typos, and
a list of every bin to sort and filter. Bins can be edited, added and moved, with the
best spots suggested on the map or a spot chosen by hand, and the app says what to do in
the real drawer. Improve lists the moves that would make the layout better, and codes can
be renumbered front to back. It says when the drawer file has a problem (and then changes
nothing until it's fixed), and updates by itself when the drawer changes. End-to-end
tests in desktop Chrome and in Safari's engine on an iPhone check all of this against
the real backend. See [docs/SPEC.md](docs/SPEC.md) for the plan and what comes later.

## Quick start

You need Docker on a machine on your home network (a NAS, a home server) and your
`drawer.json` (see [The drawer file](#the-drawer-file)). On the NAS, as your own account
(not with `sudo`, so the folder is yours):

```sh
mkdir -p inventory-system/data
cd inventory-system
cp /path/to/drawer.json data/
curl -fsSLO https://raw.githubusercontent.com/ck3mp/inventory-system/main/docker-compose.yml
id                                          # your uid and gid
```

Set `user:` in `docker-compose.yml` to the uid and gid that `id` printed. The file says
`1026:100`, which suits a [Synology NAS](#synology-nas). Then:

```sh
docker compose up -d
docker compose logs -f
```

The log should show the version, and the file being found and checked:

```
INFO    main      logging to /data/logs, one file per day, keeping 28 days
INFO    main      inventory-system X.Y.Z
INFO    main      drawer file /data/drawer.json: ok, 36 bins, 0 errors, 1 warning
INFO    main      backups in /data/backups, kept 365 days
INFO    main      frontend: /app/static
INFO    main      listening on http://0.0.0.0:8000
```

Open `http://<host>:8420` in a browser. On an iPhone, open it in Safari and choose
Share › Add to Home Screen: it then opens full screen, like an app. To update later, see
[Updating](#updating).

## Running it with Docker

Every push to `main` builds a multi-arch image (amd64 and arm64) and publishes it to
GitHub Container Registry as `ghcr.io/ck3mp/inventory-system:latest`; version tags
publish `:x.y.z` and `:x.y` as well (see
[.github/workflows/publish.yml](.github/workflows/publish.yml)). The image holds no data,
runs as an unprivileged user, and has a `HEALTHCHECK` that asks the app's `/api/health`.

- **The user.** [docker-compose.yml](docker-compose.yml) runs the app as your NAS account
  (`user:`), so the files it writes are yours: you can read the logs and restore a backup
  over SMB. Change `user:` and recreate the container with
  `docker compose up -d`; a restart keeps the old user. Without `user:`, the image runs
  as uid 1000.
- **The data folder.** The compose file mounts `./data` as `/data`. It holds
  `drawer.json`, its [backups](#backups) (`data/backups`) and the daily logs
  (`data/logs`), and must be writable by the account in `user:`. Mount the folder, never the file on its own: saving writes a new file and
  renames it over `drawer.json`, which a single-file mount doesn't allow.
- **If the log says `file logging off: cannot write to /data/logs`,** the app can't write
  to `data/`. `docker exec inventory-system id` shows who it runs as, and `ls -lnd data`
  who owns the folder and whether the owner can write (`drwx…`). Give the folder to that
  account and let it write with `sudo chown -R <uid>:<gid> data && sudo chmod -R u+w data`,
  then `docker restart inventory-system`. On a Synology, see
  [Synology NAS](#synology-nas).
- **Changing the drawer.** Only the app changes `drawer.json`. If you replace the file
  yourself, for example to restore a backup, reload the page: the app checks the file
  whenever a page reads or changes the drawer, never in the background and not for its
  health check, so an idle app leaves the NAS alone. It keeps a backup of the version it
  replaced.
- **Port.** The app listens on 8000 inside the container, published as 8420.
- **Host names.** Set `ALLOWED_HOSTS` to the names you reach the app by (for example
  `nas.local,192.168.1.10`) to block DNS-rebinding attacks from other websites. Blank
  allows any. `localhost` always works, so the health check does too.
- **The tools in the container.** `docker compose exec inventory inventory validate`
  checks the live file, `suggest` ranks places for a bin and `improve` lists better
  spots. They only read it.

There are no logins yet: keep the app on your home network. HTTPS comes with a reverse
proxy later.

## Updating

In the folder holding `docker-compose.yml`:

```sh
docker compose pull && docker compose up -d
docker compose logs -f                      # the version, and the drawer file checked
```

An update replaces the container, not `data/`: the drawer, its backups and the logs stay
as they are. The version is at the foot of the sidebar on desktop, and in
`curl -s http://localhost:8420/api/health`.

- **Which version.** `latest` is the newest build of `main`. To stay on releases, set
  `image:` to a release, such as `ghcr.io/ck3mp/inventory-system:1.0` (the newest 1.0.x)
  or `:1.0.0` (exactly that one); the releases are listed in
  [CHANGELOG.md](CHANGELOG.md).
- **Going back.** Set `image:` to the version you had and run
  `docker compose up -d`. A release that changes the drawer file's structure says so in
  the changelog; to go back past one of those, restore the last backup taken before the
  update as well (see [Backups](#backups)).
- **Is it healthy?** `docker ps` shows `(healthy)` once `/api/health` has answered, about
  half a minute after the container starts. The log's first lines name the version and
  say whether the drawer file was found and passed its checks.

## Synology NAS

Notes from running the app under Container Manager on a Synology NAS. Nothing else in
this README is specific to Synology.

- **Where it goes.** Container Manager creates a `docker` shared folder; the deployment
  lives in `/volume1/docker/inventory-system`, with the drawer in its `data/` folder.
  Mount the share on the Mac (`smb://<nas>.local/docker`) to read the logs or restore a
  backup: the data folder is at `/Volumes/docker/inventory-system/data`.
- **The account.** The first user account on a Synology has uid 1026 and is in the
  `users` group (gid 100), which is what `user:` in `docker-compose.yml` says. Check
  yours with `id` over SSH.
- **Root over SSH.** `docker` and `synoacltool` need root: run them after `sudo -i`.
- **Put `data/` in Linux mode.** Each file and folder on a Synology has either a
  Synology access list (*ACL mode*, inherited from the shared folder; what Finder and
  File Station give you) or plain Unix permissions (*Linux mode*). SMB goes by the access
  list. The container also needs the owner's write bit, which a folder made over SMB can
  lack: `ls -ldn data` shows `dr-xr-xr-x+`, and the log starts with `file logging off:
  cannot write to /data/logs: [Errno 13] Permission denied`. Owning the folder doesn't
  help, and nor does adding a write entry with `synoacltool -add`, because neither sets
  that bit. `chmod` sets it, and switches the item to Linux mode, dropping its access list.
  So once `data/` exists, however it was made, give it to your account in Linux mode:

  ```sh
  cd /volume1/docker/inventory-system
  chown -R 1026:100 data                      # your uid and gid
  chmod -R u+rwX data
  synoacltool -get data                       # "It's Linux mode"
  ls -ldn data                                # drwxr-xr-x, owned by 1026 100
  docker exec inventory-system sh -c 'touch /data/.probe && rm /data/.probe && echo writable'
  docker restart inventory-system             # file logging starts at start-up
  ```

  Your account then owns everything in it, so both SMB from the Mac and the container can
  read and write. Other accounts can read at most. Only `data/` needs this; the rest of
  the deployment folder can keep the share's access list.
- **Updating.** Over SSH, as root (`sudo -i`):

  ```sh
  cd /volume1/docker/inventory-system
  docker compose pull && docker compose up -d
  docker image prune -f                       # optional: drops untagged images, like the one replaced
  ```

  The new container runs as the same `user:`, so `data/` stays in Linux mode and
  writable; there is nothing to redo after an update.
- **Restoring a backup from the Mac.** With the share mounted, copy a file from
  `/Volumes/docker/inventory-system/data/backups` over `data/drawer.json` in Finder and
  reload the page. The app saves by writing a new file and renaming it over the old one,
  so it can carry on saving whatever access list the copied file has.

## Configuration

All settings are environment variables. Blank means "use the default". The compose file
sets the ones you're likely to change; the image sets the paths.

| Variable | Default | Meaning |
|---|---|---|
| `ALLOWED_HOSTS` | any | Host names the app answers to, comma-separated |
| `TZ` | UTC | Time zone for log timestamps, backup names and the drawer's `updated` date |
| `LOG_LEVEL` | INFO | DEBUG, INFO, WARNING or ERROR. DEBUG adds one line per request |
| `LOG_RETENTION_DAYS` | 28 | Daily log files kept, today included (minimum 1) |
| `LOG_DIR` | `DATA_DIR`/logs | Daily log files, `inventory-YYYY-MM-DD.log`; none without `DATA_DIR` |
| `DATA_DIR` | /data (image) | Folder holding `drawer.json` and the logs |
| `DRAWER_FILE` | `DATA_DIR`/drawer.json | The drawer file; overrides `DATA_DIR` |
| `BACKUP_DIR` | `DATA_DIR`/backups | Dated backups; without `DATA_DIR`, a `backups` folder beside the drawer file |
| `BACKUP_RETENTION_DAYS` | 365 | Backups older than this are deleted (minimum 1) |
| `STATIC_DIR` | /app/static (image) | The built frontend; from source, `frontend/dist` if built |
| `HOST` | 0.0.0.0 (image) | Address to listen on; 127.0.0.1 from source |
| `PORT` | 8000 | Port to listen on |

## The drawer file

Everything about the drawer lives in one JSON file, `drawer.json`, checked against
[schema/drawer.schema.json](schema/drawer.schema.json) (generated from
[inventory/layout/document.py](inventory/layout/document.py)) and the rules in
[docs/LAYOUT_RULES.md](docs/LAYOUT_RULES.md). It is data, not code, so it is not in this
repository. The app and the tools look for it in this order:

1. a path given to the tool (`inventory validate PATH`, `inventory suggest --file PATH`)
2. the `DRAWER_FILE` environment variable
3. `drawer.json` in `DATA_DIR` (`/data` in the image)
4. `data/drawer.json` in the checkout (ignored by git)

To try everything without a drawer of your own, use the made-up sample:
`DRAWER_FILE=tests/fixtures/sample-drawer.json`. Copy it somewhere first if you'll change
anything, because the app writes to the file.

## Backups

Before every change it makes, and whenever it notices the file was replaced, the app
copies the previous version to `data/backups`, named by the local time:
`drawer-2026-12-09T18-41-05.json`. They are the only history, so include `data/` in the
NAS's own backups. Backups older than `BACKUP_RETENTION_DAYS` (365) are deleted.

To go back to one, copy it over `drawer.json` and reload the page. The app picks it up
and keeps the version it replaced as a backup, so nothing is lost.

## Command-line tools

```sh
uv run inventory validate                                   # check the drawer (exit 1 on errors)
uv run inventory suggest --size 2x2x1 --usage 2 --category U
uv run inventory suggest --move X4
uv run inventory improve                                    # moves that would make the layout better
```

`validate` checks the file against the rules. `suggest` ranks every valid spot for a new
or moving bin: on the floor, on top of a stack, or slid under a busier bin. Busy bins go
at the front and on top. `improve` gives the drawer a score and lists single moves that
would lower it, biggest gain first. They only read the drawer; changes go through the app.

Each reads the app's drawer file, or another one with `--file PATH`. `validate` exits 1
when the drawer has errors or the file can't be read. `suggest` and `improve` exit 2,
saying why, when they have nothing to go on: a file that can't be read or breaks the
rules, a bin that doesn't exist or has others on top, or a size, usage or category the
drawer doesn't have.

## API

The app's JSON API is under `/api`; open `/api/docs` on a running app to try it. It is
how the app's pages read and change the drawer, and the only way to change it: any
other client, such as a future Claude integration, uses it too.

| Endpoint | Does |
|---|---|
| `GET /api/health` | Version, and the drawer as last read (it doesn't check the file) |
| `GET /api/drawer` | The drawer, its issues and everything worked out from it (what to lift, level views, free squares) |
| `GET /api/events` | Live updates: `changed` when the app changes the drawer |
| `POST /api/bins` | Add a bin |
| `PATCH /api/bins/{code}` | Edit a bin's name, contents, keywords, usage, category, size and so on |
| `POST /api/bins/{code}/move` | Move a bin, or slide it under a top bin |
| `POST /api/bins/{code}/unplace` | Take a bin out, keeping it with no home |
| `DELETE /api/bins/{code}` | Delete a bin |
| `POST /api/renumber` | Renumber codes front to back |
| `POST /api/suggest` | Ranked places for a new or moving bin |
| `GET /api/improve` | The drawer's score and the moves that would lower it |
| `POST /api/validate` | Check a document without saving it |

Changes send JSON and an `If-Match` header with the drawer's ETag from `GET /api/drawer`,
so a change made from an out-of-date page is refused (409) instead of overwriting newer
edits. Add `?dry_run=1` to check a change without saving it. A change that would break the
rules is refused (422) with the reasons, and while the file on disk breaks the rules the
app is read-only (423). [docs/SPEC.md](docs/SPEC.md#api) has the details.

## Grid

Columns run left to right, rows run back from the front, and levels run up from the
drawer floor, all starting at 1. The front of the drawer is at the bottom of every map.

## Running from source

The backend is managed with [uv](https://docs.astral.sh/uv/) and the frontend with npm
(Node version in `frontend/.nvmrc`). Run the two dev servers side by side:

```sh
uv sync
mkdir -p /tmp/inventory && cp tests/fixtures/sample-drawer.json /tmp/inventory/drawer.json
export DRAWER_FILE=/tmp/inventory/drawer.json   # changes and backups go there
uv run inventory serve --reload             # backend on http://127.0.0.1:8000

cd frontend && npm ci && npm run dev        # frontend on http://localhost:5173
```

Vite proxies `/api` to the backend; set `INVENTORY_BACKEND` to point it elsewhere. Once
`npm run build` has filled `frontend/dist`, the backend serves the built frontend too.

For settings in a file, `cp .env.example .env`, fill it in, and run
`uv run inventory --env-file .env serve`. Variables already exported win over the file.

To build and run the image locally, with `.env` and a data folder of your choice:

```sh
HOST_DATA_DIR=./data docker compose -f docker-compose.dev.yml up -d --build
```

## Development

```sh
uv sync
uv lock --check
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
cd frontend && npm run check                # lint, type check, tests and build
cd frontend && npm run e2e                  # end-to-end tests (see below)
```

The end-to-end tests ([frontend/e2e](frontend/e2e)) build the app, start the backend on
port 8765 with a copy of the sample drawer in `frontend/e2e/.data`, and run in desktop
Chrome and in WebKit (Safari's engine) as an iPhone. They cover the definition of done in
the spec: adding a bin from the suggestions, placing by hand, the server refusing
overlapping, floating and tipping placements and moves of buried bins (from a page
tampered with to send them), applying an Improve move, restoring a backup, and Find, the
map and a bin's details on the phone. They also cover editing a bin, renumbering, and
live updates between two pages. One more test walks every screen as an iPhone and as an
iPad and checks that whatever can be tapped is at least 44 px each way. Install the
browsers once with
`npx playwright install chromium webkit`.

After changing the API, update the frontend's copy of its description and the types made
from it, and commit both; pytest and `npm run check` fail until they match. The first
command also writes the sample drawer as the API serves it, which the frontend's tests
use, so run it after changing the rules or the sample fixture too:

```sh
uv run python -m inventory.api.openapi      # writes frontend/openapi.json and src/test/sample-view.json
cd frontend && npm run api-types            # writes frontend/src/api-types.ts
```

The app's PNG icons are made from `frontend/public/favicon.svg` and
`frontend/icons/full-bleed.svg` by `frontend/icons/make.sh`, which needs Inkscape. Run it
after changing either SVG, and commit the PNGs.

The structure of `drawer.json` is described once, by the models in
[inventory/layout/document.py](inventory/layout/document.py). After changing them,
regenerate the JSON Schema (pytest fails until it matches), and the API files above:

```sh
uv run python -m inventory.layout.document  # writes schema/drawer.schema.json
```

CI runs the same checks, the end-to-end tests included, on `main` and on version tags,
on the Python version in `.python-version` and the Node version in `frontend/.nvmrc`,
then builds and publishes the image. It doesn't run on pull requests, so run the checks before opening one.

Tests use small hand-built drawers and the made-up sample drawer; nothing in the test
suite reads a real `drawer.json`. Notable changes are recorded in
[CHANGELOG.md](CHANGELOG.md). Add an entry under *Unreleased* with each change, and move
it under a version heading when tagging. The version lives only in `pyproject.toml`; the
app reads it at runtime. The release steps are in [CLAUDE.md](CLAUDE.md), and CI refuses
a `v*` tag that doesn't match `pyproject.toml`.

Dependencies are locked in `uv.lock` and `frontend/package-lock.json`; the Dockerfile
installs from both. Dependabot proposes weekly updates for them, the SHA-pinned GitHub
Actions and the digest-pinned base images.

`main` is protected against deletion and force-pushes; every change goes through a pull
request.
