# Inventory system: web app spec

A web app for a stacked Gridfinity drawer. It answers "where is it and what do I lift to
get it?", and makes adding, moving and reorganising bins quick without ever making the
layout invalid.

One owner, who is also the only user. The app runs in Docker on the owner's NAS, on the
home network, and is developed on a Mac. It is used from a desktop browser and from an
iPhone: web first, but the phone must work properly.

## Background

- One drawer, a 20 × 10 Gridfinity grid, 4 height units tall. Bins stack.
- Bins are grouped into categories (wires, batteries, 3D printing…) and rated by how often
  they're used. Busy bins are at the front and on top.
- The layout and the first print pack were built in Claude chats. The owner will keep
  making changes from Claude chats as well as in the app, so both edit the same live file.
- Read `docs/LAYOUT_RULES.md` before writing any placement code.

## Principles

1. **The live `drawer.json` is the source of truth, and it is data, not code.** It lives
   on the NAS and is never committed to git. No database in v1. History comes from dated
   backups (see "Data, editing and history").
2. **One implementation of the rules.** Validation, suggestions and edits live in
   `inventory/layout/` (Python, standard library only). The backend imports them and the
   frontend calls the backend. Rules are never re-implemented in TypeScript. Instant
   feedback while placing a bin comes from the API's list of every valid spot (see F6).
3. **The file can change underneath the app.** A Claude chat may edit `drawer.json` while
   the app is running. The backend checks the file on every request (it never polls, so
   an idle app leaves the NAS alone), reloads it when it has changed and rejects stale
   writes using an ETag. Open pages update by themselves after the app's own changes;
   after a chat's edit, the owner reloads the page.
4. **Invalid layouts can't be saved.** Every write is checked against the JSON schema and
   the layout rules first, and is refused with readable errors if anything fails.
5. **Stable file format.** Save through `model.save(data, atomic=True)`: 2-space indent,
   bins in code order, UTF-8. Diffs between backups stay small and readable.
6. **Built and shipped like smartthings-pushover.** Same tooling, Docker image, CI,
   release flow and repo rules. Differences are listed under "Delivery".

## Data, editing and history

- **Live file:** `/data/drawer.json` inside the container. `/data` is a NAS folder
  bind-mounted into the container. Mount the folder, never the single file: the atomic
  save renames a temporary file over `drawer.json`, which fails on a bind-mounted file.
- **Claude chats:** the NAS folder is shared over SMB and mounted on the Mac. Chats run
  the command line with `DRAWER_FILE` set to the mounted path:
  `DRAWER_FILE=/Volumes/docker/inventory-system/data/drawer.json python3 -m inventory.layout.edit …`.
  The app picks the change up on the next request: reload the page.
- **Backups:** before every app write, and whenever the app notices an outside edit, the
  previous version is saved as `/data/backups/drawer-YYYY-MM-DDTHH-MM-SS.json`. Backups
  are kept for `BACKUP_RETENTION_DAYS` (365). They are the only history, so the NAS's own
  backups should include `/data`.
- **Switchover:** done on 2026-12-09 with 0.1.0. The file was copied from the Mac to the
  NAS, and only the NAS copy is edited now.
- **Missing file:** the app shows a clear "no drawer file" state rather than crashing.
- **Test and demo data:** `tests/fixtures/sample-drawer.json`, a made-up 12 × 8 × 4
  drawer. Nothing from the real drawer (data, renders, screenshots) goes into the repo,
  which is public.
- **Later:** an MCP endpoint on the app, so Claude can edit through the checked API
  instead of the file.

## Stack

**Backend**
- Python 3.12 (`.python-version`), managed with uv. `pyproject.toml` is the only place the
  version lives; the app reads it at runtime. Dependencies are locked in `uv.lock`.
- FastAPI and uvicorn, **one worker only**: the drawer is held in memory with a write lock
  and live-update subscribers.
- Pydantic request and response models; ruff, mypy and pytest. The file's shape is
  checked by a standard-library mirror of the schema (`validate.check_shape`), so the
  command line needs nothing installed; the tests use `jsonschema` to keep the two in
  step.
- The command line, `inventory` (`serve [--reload]`, `validate`, `suggest`, `edit`,
  `--healthcheck`, `--version`), reads the same settings as the app, so `inventory
  validate` in the container checks the live file. `python -m inventory.layout.<tool>`
  keeps working from a plain checkout, for Claude chats.

**Frontend**
- React, TypeScript and Vite, with npm and a lock file. Node is pinned in
  `frontend/.nvmrc`, as Python is in `.python-version`.
- TanStack Query for fetching and refreshing data, React Router for pages.
- CSS Modules with CSS custom properties for design tokens. No UI kit.
- React Aria Components (headless, unstyled) for dialogs, menus, sheets and pickers; they
  handle touch and iOS well.
- Fuse.js for typo-tolerant search in the browser.
- The Inter font served by the app itself, with no call to Google Fonts.
- TypeScript types generated from the API's OpenAPI description (`openapi-typescript`) and
  committed, so the frontend can't drift from the API. The description is exported to
  `frontend/openapi.json` (`python -m inventory.api.openapi`) and the types to
  `frontend/src/api-types.ts` (`npm run api-types`). The generator lives in
  `frontend/codegen` with its own TypeScript 5, because it needs TypeScript 5's compiler
  API, which TypeScript 7 doesn't have. pytest and `npm run check` fail if either file is
  out of date.

**Maps:** CSS Grid, not SVG. The drawer is a grid, so a bin is just
`grid-column: 12 / span 3`. Text wraps by itself, container queries show less text in
small boxes, the map scales to any screen, and hatching is a CSS gradient. SVG needs
hand-written text wrapping, and its usual workaround (`foreignObject`) has a history of
rendering bugs in WebKit, the engine behind Safari on the iPhone. One map component
serves the drawer map, the level view, suggestion outlines and the print pages. Grid
sizes always come from the data; nothing assumes 20 × 10.

**Print:** HTML pages with `@page { size: A4 landscape; margin: 0 }`, laid out at
1123 × 794 px like the reference renders.

**Development:** `uv run inventory serve --reload` and `npm run dev` side by side; Vite
proxies `/api` to the backend.

## Delivery

Exactly as smartthings-pushover, except where marked.

- **Docker image:** a multi-stage Dockerfile with base images pinned by digest.
  - A Node stage builds the frontend once on the build machine
    (`FROM --platform=$BUILDPLATFORM`), because its output is plain files. *(new)*
  - A uv builder stage installs the locked dependencies.
  - The `python:3.12-slim` runtime runs as uid 1000 by default, with a `/data` volume.
  - `EXPOSE 8000` *(new)*, with a `HEALTHCHECK` that runs `inventory --healthcheck`, which
    requests `/api/health`. *(changed: smartthings-pushover checks a heartbeat file)*
- **Compose:**
  - `docker-compose.yml` pulls `ghcr.io/ck3mp/inventory-system:latest`, maps port
    `8420:8000` *(changed: no host networking)*, runs as the NAS account
    (`user: "1026:100"`, as in the working smartthings-pushover deployment), mounts
    `./data:/data` and restarts `unless-stopped`. Running as the NAS account keeps the
    files the app writes editable over SMB, and the other way round.
  - `docker-compose.dev.yml` builds locally with `.env`.
  - `.env.example` lists every setting.
- **CI:** `.github/workflows/publish.yml` runs for `main`, `v*` tags and manual runs only,
  never for PRs.
  - The test job runs `uv lock --check`, checks that a tag matches the version, then ruff
    (lint and format), mypy and pytest.
  - A frontend job runs `npm ci`, then the frontend's lint, type check, tests and build
    *(new)*. The publish job waits for both.
  - The publish job builds amd64 and arm64 images and pushes them to GHCR, tagged
    `latest`, `sha-…`, `X.Y.Z` and `X.Y`.
  - Actions are pinned by commit hash.
- **Dependabot:** weekly, for uv, npm in `frontend/` *(new)*, GitHub Actions and Docker.
- **Repo:** public. `main` has the "No pushes to main" ruleset (no deletion, no
  force-push), and every change goes through a branch and a PR. The GHCR package must be
  public; check after the first publish, because GHCR can create it as private.
- **Releases:** semantic versioning, `CHANGELOG.md` in Keep a Changelog format, and a tag
  after the release PR merges (see CLAUDE.md).

## Operations

Settings are environment variables, read by `Config.from_env()` (`inventory/config.py`),
with `--env-file` support as in smartthings-pushover. Blank means the default.

| Variable | Default | Meaning |
|---|---|---|
| `DATA_DIR` | `/data` in the image | Folder holding the drawer, backups and logs |
| `DRAWER_FILE` | `DATA_DIR/drawer.json` | The live drawer file; also read by the command line |
| `BACKUP_DIR` | `DATA_DIR/backups` | Dated backups; without `DATA_DIR`, a `backups` folder beside the drawer file |
| `BACKUP_RETENTION_DAYS` | 365 | Backups older than this are deleted |
| `LOG_DIR` | `DATA_DIR/logs` | Daily log files, `inventory-YYYY-MM-DD.log` |
| `LOG_RETENTION_DAYS` | 28 | Daily log files kept |
| `LOG_LEVEL` | INFO | DEBUG, INFO, WARNING or ERROR |
| `STATIC_DIR` | `/app/static` in the image | The built frontend; outside the image, `frontend/dist` if built |
| `HOST` | `0.0.0.0` in the image | Address to listen on; `127.0.0.1` outside the image |
| `PORT` | 8000 | Port inside the container (published as 8420) |
| `ALLOWED_HOSTS` | `*` | Host names the app answers to, e.g. `nas.local,192.168.1.10`; `localhost` always works |
| `TZ` | UTC | Time zone for log times, backup names and `updated` |

- **Checking the file:** on every request, and at no other time, the backend checks the
  file's size, time and inode, and compares a hash when they change. Nothing polls the
  file in the background, so an idle app doesn't keep the NAS busy. A file that fails to
  parse is retried for about a second before being reported, because the command line
  writes in place and the app may catch it half-written.
- **Logging:** stdout plus daily files, as in smartthings-pushover. One line per change,
  e.g. `moved X4 to cols 10–11, rows 7–8, level 2`, and one when an outside edit is
  picked up.
- **Health:** `/api/health` reports the version, whether the file is valid, and when it
  was last loaded. The version also appears in the app's footer.
- **Read-only mode:** when the file on disk fails validation, pages still load, a banner
  lists the errors, and writes are refused.
- **Security without logins:** the app is for the home network only; add authentication
  before exposing it further.
  - Writes must send JSON and an `If-Match` header. Together these make browsers check
    with the server first (a CORS preflight), and the app allows no other origins, so
    other websites can't quietly send it changes.
  - `ALLOWED_HOSTS` blocks DNS rebinding.
- **Ready for a reverse proxy:** there is no HTTPS yet, but one is planned. The app honours
  forwarded headers, keeps live updates working through a proxy (regular heartbeats, no
  buffering) and uses relative URLs only.

## Design and devices

Looking modern and slick, and working properly on an iPhone, are requirements, not
polish. A clickable mock-up of the map, the bin detail and phone search is approved
before the screens are built.

**Look**
- Clean and light, with generous spacing. The category colours are the main colours.
- Rounded corners, light shadows, translucent blurred top and tab bars.
- Loading placeholders rather than spinners.
- Gentle animation (View Transitions), turned off when the system's reduce-motion
  setting is on.
- A notice when `drawer.json` changed on disk and was reloaded.
- Dark mode, with darker category colours derived from each category's `ink` colour.
- On desktop, ⌘K opens search, and common actions have keyboard shortcuts.

**Layouts**
- **Desktop and iPad:** a sidebar (Map, Levels, Bins, Add, Print), the map in the middle
  and bin details on the right.
- **iPhone:** a bottom tab bar (Find, Map, Bins, Add).
  - Find is the home screen: a large search box. Choosing a result zooms the map to the
    bin, highlights what must be lifted first and says e.g. "Lift W2 and W3".
  - Bin details open as a bottom sheet that can be pulled to half or full height.
  - The map fits the screen width and shows codes only; pinch to zoom for more. In
    landscape the squares are close to print size.
- The front of the drawer is at the bottom of every map, on every device.

**iOS requirements**
- `viewport-fit=cover`, with padding for the notch and home indicator (safe-area insets).
- Full-height screens use `100dvh`, not `100vh`.
- Text fields are at least 16 px, or Safari zooms in when you tap them.
- Touch targets are at least 44 pt, and nothing depends on hovering.
- Dragging uses pointer events; HTML drag-and-drop is unreliable on touch screens.
- `touch-action` is set on the map so panning and zooming behave.
- A web app manifest, an Apple touch icon and standalone display, so the app opens full
  screen from the home screen.
- Data is refetched when the app comes back to the foreground, because iOS drops live
  connections in the background. ETags make that refetch cheap.

**Plain HTTP on the home network:** until there is HTTPS, there is no service worker (so
no offline use), and secure-context browser features (e.g. `crypto.randomUUID`, the
clipboard) aren't available. The app must not rely on them.

**Accessibility:** codes are always shown, so colour is never the only cue. Every bin has
a readable label (e.g. "W2 Wire assortment, on top, cols 12–14, rows 1–3"). Text meets
contrast guidelines in both themes. Everything works from the keyboard on desktop.

**Speed:** the first load over the home network feels instant on the phone. Keep the
JavaScript bundle under about 200 KB gzipped.

## Features: MVP

### F1. Drawer map (home screen on desktop)
- Top view of the drawer, matching the reference drawer map: category colours, bold codes,
  names, and an "under:" list per bin.
- Column numbers along the bottom, row numbers up the side, and a "Front of drawer"
  marker at the bottom.
- Free floor squares are drawn dashed. A partly visible bin shows its visible part.
- Clicking or tapping a bin opens its details (F3).

### F2. Level view
- A switch for each level, matching the reference level maps but worded with "level":
  "Level 2 of 4". Bins starting on that level are solid; taller bins coming up from below
  are hatched with a dashed outline and labelled "from level N".
- Shows a count, e.g. "11 start here, 20 pass through".

### F3. Bin detail
- A side panel on desktop and a bottom sheet on the iPhone.
- Name, contents, keywords, size, compartments, category, usage, notes, previous codes.
- Location (columns, rows, level, turned or not), what it sits on, what's above it, and
  "How to reach it" (e.g. "Lift W2, then W3").
- Inline editing, saved straight away. Editable: name, short name, contents, keywords,
  compartments, usage, notes, category and size.
  - Size changes are checked like any other layout change.
  - **Changing the category gives the bin a new code**, the next one in the new
    category, never one used before. The old code goes into its previous codes.
- Actions: Move, Remove from drawer (keep it with no home), Delete.

### F4. Find (search)
- One search box. It matches code, name, contents, keywords and previous codes, and
  tolerates typos.
- Results show each bin's code, name and how to reach it. Choosing a result highlights
  that bin on the map, plus the bins that must be lifted first in a second style.
- On the iPhone this is the home screen (see "Design and devices").

### F5. Bin list
- A table of all bins: sortable, and filterable by category, usage, level, "on top" or
  "buried", and "no home". On the iPhone it becomes a compact list.

### F6. Add a bin
- Form: name, short name (optional, ~15 characters), contents, category, size W × D × H,
  usage, compartments, keywords, notes.
- On submit, call `/api/suggest` and draw the top 5 spots on the map as ghost outlines,
  numbered and with their reasons (e.g. "slide under E5 jumper leads").
- The owner picks a suggestion, places the bin by hand, or saves it with no home.
  - Hand placement: tap or drag to a spot, then turn the bin. The frontend asks
    `/api/suggest` for every valid spot (`all: true`), highlights them and snaps to them,
    so feedback is instant without copying the rules into TypeScript.
  - Why that list is complete: the support rule means every empty space in a valid drawer
    is open from above, so each footprint position has exactly one possible level. The
    server still checks the final save.
- Show the physical steps to make it real, e.g. "Lift E5 out, drop this in, put E5 back
  on top".

### F7. Move a bin
- Same flow as adding, starting from an existing bin. If bins are on top of it, say which
  ones must move first and offer to move those.

### F8. Renumber codes
- An explicit action with a preview of the old → new mapping. Previous codes are kept.
  Afterwards, offer to open the print pack, because the labels on paper will be stale.

### F9. Print pack
- Pages identical in content and close in look to the reference renders: drawer map, A–Z,
  bin contents (as many pages as needed, filled column by column with whole categories),
  and one page per level. "Level", not "layer".
- Each page fits one A4 landscape sheet with nothing clipped. A "Print all" button and
  per-page print.
- Once this exists, `tools/claude` is deleted, and renders of the sample drawer replace
  the local-only reference renders.

### F10. Health
- If the file on disk fails validation (e.g. after a hand edit), show a banner listing the
  errors, and keep the app usable read-only until they're fixed.

## API

All endpoints are JSON. Writes need `Content-Type: application/json` and
`If-Match: <etag>` (a SHA-256 of the file).

| Method | Path | Does |
|---|---|---|
| GET | `/api/health` | Version, file status, last load time |
| GET | `/api/drawer` | The whole document plus derived data: top view (with visible parts), above/below/sits-on per bin, reach steps, level views, free cells, volume used, current issues. Returns an ETag; answers `304` to a matching `If-None-Match` |
| GET | `/api/events` | Server-sent events: `changed` when the file changes, plus regular heartbeats |
| POST | `/api/bins` | Add a bin (`placement` or `slide_under` optional). `?dry_run=1` checks without saving |
| PATCH | `/api/bins/{code}` | Edit the fields listed in F3 (only those) |
| POST | `/api/bins/{code}/move` | Body `{placement}` or `{slide_under: "E5"}` |
| POST | `/api/bins/{code}/unplace` | Keep the bin, clear its placement |
| DELETE | `/api/bins/{code}` | Delete a bin |
| POST | `/api/suggest` | Body `{size, usage, category}` or `{move: code}`, plus `top` or `all: true`; returns ranked spots from `suggest.suggest` |
| POST | `/api/validate` | Validate a document sent in the body; returns the issues |
| POST | `/api/renumber` | `?dry_run=1` returns the mapping; otherwise applies it |

Every change takes `?dry_run=1`, which checks it and returns the result without saving;
a dry run needs no `If-Match`. A change that changes nothing saves nothing. A change's
response is `{dry_run, saved, summary, steps, renamed, warnings, etag, code, bin}`, with
the new ETag in the `ETag` header as well.

Every error is `{"error", "detail"}`, plus `issues`, `lift`, `etag` or `status` where they
apply:

| Status | `error` | When |
|---|---|---|
| 404 | `not_found` | No bin with that code |
| 409 | `stale` | `If-Match` isn't the current ETag; `etag` is the current one |
| 415 | `unsupported_media_type` | A body that isn't JSON |
| 422 | `bad_input` | A request that doesn't make sense; `issues` names the fields |
| 422 | `invalid` | The change would break the schema or the rules; `issues` lists them |
| 422 | `blocked` | Bins are on top of it; `lift` lists them in rounds, top first |
| 423 | `read_only` | The file on disk is invalid; `issues` lists its errors |
| 428 | `precondition_required` | A change without `If-Match` |
| 500 | `save_failed` | A backup or the file couldn't be written; nothing changed |
| 503 | `unavailable` | The file is missing, unreadable or not JSON; `status` is its state |

`/api/events` sends `ready` on connecting (`{etag, state}`, with a 2-second reconnect
delay), `changed` when the app changes the drawer or a request notices an outside edit
(`{etag, state, source, summary, at}`, where `source` is `app` or `outside`), and a
`: ping` comment every 15 seconds. When the app
stops, open streams end at once, and browsers reconnect to the next container.

The OpenAPI description is at `/api/openapi.json`, with interactive docs at `/api/docs`.

Endpoints are thin wrappers over library functions in `inventory/layout/` (`ops.py` for
edits, `derive.py` for derived data). The command line uses the same
functions and must keep working, because Claude chats use it.

## Testing

- **pytest:**
  - rules on small hand-built drawers (`tiny()`);
  - whole-drawer behaviour on the sample fixture;
  - API tests: stale writes, outside edits, half-written files, invalid writes
    (overlapping, floating, unsupported), moving a bin with others on top, read-only mode
    and backups;
  - live updates through a real server, because the test client can't read a stream
    that never ends.
- **Frontend:** Vitest and Testing Library for components.
- **End to end:** Playwright on desktop Chromium and on WebKit with an iPhone profile,
  covering the definition of done. Each print page is printed to PDF and must come out as
  exactly one A4 page.
- **Before 1.0:** a check on a real iPhone, in Safari and from the home screen.

## Plan

Each phase is a branch and a PR. CI doesn't run on PRs, so the local checks are the gate.

| # | Phase | Contents |
|---|---|---|
| 0 | Import | Done: the repo as the chat produced it, minus the data, renders and owner's name; public repo with the ruleset |
| 1 | Tooling | Done: uv project, `inventory` package, lint cleanup, sample fixture, `DRAWER_FILE`, docs |
| 2 | Pipeline | Done: minimal API (`/api/health`, `/api/drawer`) and placeholder page, `inventory` command line, Dockerfile, compose files, CI, Dependabot, release 0.1.0, deployed to the NAS with the live file switched over |
| 3 | Rules library | Done: `ops.py`, `derive.py` and the fixes listed below, each with tests |
| 4 | API | This PR: file store (checked on each request, never polled), live updates for the app's own changes, ETags, backups, change log, every endpoint, API tests, generated TypeScript types |
| 5 | Design and shell | Mock-up approved, design tokens, desktop and iPhone layouts, manifest and icons, dark mode |
| 6 | Read features | F1, F2, F3 (read-only), F4, F5. Release 0.2.0 |
| 7 | Edit features | F3 editing, F6, F7, F8, F10 |
| 8 | Print | F9, one-page checks, delete `tools/claude` |
| 9 | 1.0 | End-to-end tests for the definition of done, iPhone check, NAS docs. Release 1.0.0 |

Problems found in the rules library, all fixed in phase 3:
- `edit.py` reported errors by exiting (`SystemExit`). `ops.py` raises typed errors
  instead: `NotFound`, `Blocked` (with the bins to lift, in order), `Invalid` (with the
  issues) and `EditError` for bad input. `edit.py` is now a thin command line over it.
- `validate.check` could crash on a hand-edited file (e.g. `size` given as a string). It
  now checks the file's shape first, with a standard-library mirror of the schema, and
  never raises.
- `edit set` wrote any field, as text. It now takes only the F3 fields, checks each value,
  and re-codes the bin on a category change.
- `model.save(atomic=True)` made the file readable only by its owner, didn't flush to disk
  before renaming and left its temporary file behind on error. It now keeps the file's
  permissions (0644 for a new file), syncs before renaming and cleans up.
- When moving a bin that sits on another, `suggest` didn't count the bin it uncovered, so
  covering it again wasn't penalised. It now scores spots as if the bin had gone.
- "What to lift first" existed twice: `model.reach` ("Lift A, then B", even for two bins
  at the same level) and the print renderer ("under W2 + W3"). Both also missed a bin on
  the far end of a long bin lying across the target. `derive.lift_order` and
  `derive.reach_text` replace them, for the app, the print pages and the tools.
- `parse_at` and the print helpers assumed the drawer is called `main` and is 20 × 10.
  They now read both from the data.
- New codes could reuse a number still in `previous_codes`, so an old label could match a
  new bin. New codes now skip every number used before.

## Not in v1

- Logins. The app is for the home network; add authentication before exposing it further.
- A database, or more than one user.
- Automatic whole-drawer re-optimisation.
- Offline use on the iPhone (needs HTTPS, which comes with the reverse proxy).

## Later ideas

- HTTPS through a reverse proxy, then a service worker for offline use and a full
  home-screen app.
- An MCP endpoint, so Claude edits through the checked API.
- Undo, using the backups.
- More drawers or storage units (the schema already allows `drawers[]`).
- QR or NFC labels per bin (print a sticker sheet; scanning opens the bin's page).
- Photos per bin, quantities and low-stock flags.
- A whole-drawer re-optimiser (CP-SAT) that proposes a reshuffle with a move-by-move plan.
- Adding bins by voice.

## Definition of done for the MVP

- The local checks pass: `uv run pytest`, `uv run ruff check .`, `uv run mypy`, and the
  frontend's lint, type check, tests and build. API tests run against fixtures.
- The image from GHCR runs on the NAS with the published compose file, loads the live
  `drawer.json`, and its map matches the reference drawer map bin for bin.
- Adding the example bin "USB-C cables, 2×2×1, usage 2, category U" through the UI offers
  valid suggestions, saves to `drawer.json`, and `python -m inventory.layout.validate`
  still passes.
- No sequence of UI actions can save an invalid layout. End-to-end tests try overlapping,
  floating and unsupported placements, and moving a bin that supports others.
- Editing `drawer.json` outside the app (e.g.
  `python -m inventory.layout.edit set X1 usage=3` over SMB) shows up in the app without a
  restart.
- Every print page fits on one A4 landscape sheet with nothing clipped, checked
  automatically.
- Find, the map and bin details work on an iPhone, in Safari and from the home screen.
