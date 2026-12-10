# Inventory system: web app spec

A standalone web app that keeps a stacked Gridfinity drawer well organised. It finds the
best spot for every bin (busy bins at the front and on top, categories together), points
out moves that would make the layout better, and answers "where is it and what do I lift
to get it?". Every change is checked, so the layout can never become invalid.

One owner, who is also the only user. The app runs in Docker on the owner's NAS, on the
home network, and is developed on a Mac. It is used from a desktop browser and from an
iPhone: web first, but the phone must work properly.

## Background

- One drawer, a 20 × 10 Gridfinity grid, 4 height units tall. Bins stack.
- Bins are grouped into categories (wires, batteries, 3D printing…) and rated by how often
  they're used. Busy bins are at the front and on top.
- The layout was first worked out in Claude chats, which also produced printed maps. The
  app replaces both: it is the only way the drawer is changed, and nothing is printed.
  Claude may help again later, as a client of the app's API like any other (see "Later
  ideas").
- Read `docs/LAYOUT_RULES.md` before writing any placement code.

## Principles

1. **The live `drawer.json` is the source of truth, and it is data, not code.** It lives
   on the NAS and is never committed to git. A JSON document suits the job: the drawer is
   small, it has one writer, and every change is checked against the whole drawer at
   once. No database. History comes from dated backups (see "Data, editing and history").
2. **The app is the only way to change the drawer.** The app's pages and any future
   client, Claude included, go through the API, so every change is checked, backed up
   and logged, and open pages hear about it. Nothing else writes the file.
3. **One implementation of the rules.** Validation, suggestions and edits live in
   `inventory/layout/`. The backend imports them and the frontend calls the backend. Rules
   are never re-implemented in TypeScript. Instant feedback while placing a bin comes from
   the API's list of every valid spot (see F6). `inventory/layout` holds no web code, but
   may use libraries, e.g. a solver for a whole-drawer optimiser.
4. **Safe against hand edits.** If the file is replaced by hand, e.g. to restore a backup,
   the app notices on the next request that reads or changes the drawer. It never checks
   in the background, so an idle app leaves the NAS alone. It reloads the file, backs up
   the version it replaced and refuses stale writes using an ETag.
5. **Invalid layouts can't be saved.** Every write is checked against the JSON schema and
   the layout rules first, and is refused with readable errors if anything fails.
6. **Stable file format.** Save through `model.save(data, path)`, which saves atomically: 2-space indent,
   bins in code order, UTF-8. Diffs between backups stay small and readable.
7. **Built and shipped like smartthings-pushover.** Same tooling, Docker image, CI,
   release flow and repo rules. Differences are listed under "Delivery".

## Data, editing and history

- **Live file:** `/data/drawer.json` inside the container. `/data` is a NAS folder
  bind-mounted into the container. Mount the folder, never the single file: the atomic
  save renames a temporary file over `drawer.json`, which fails on a bind-mounted file.
- **Changing it:** only through the app and its API. The command line's tools only read
  it. The NAS folder is shared over SMB, which is handy for reading the logs and
  restoring a backup; a file replaced that way is picked up on the next page load.
- **Backups:** before every app write, and whenever the app notices the file was replaced,
  the previous version is saved as `/data/backups/drawer-YYYY-MM-DDTHH-MM-SS.json`.
  Backups are kept for `BACKUP_RETENTION_DAYS` (365). They are the only history, so the
  NAS's own backups should include `/data`.
- **Switchover:** done on 2026-12-09 with 0.1.0. The file was copied from the Mac to the
  NAS, and only the NAS copy is edited now.
- **Missing file:** the app shows a clear "no drawer file" state rather than crashing.
- **Test and demo data:** `tests/fixtures/sample-drawer.json`, a made-up 12 × 8 × 4
  drawer. Nothing from the real drawer (data, renders, screenshots) goes into the repo,
  which is public.
- **Claude, later:** through the API like any other client, perhaps with an MCP server on
  top (see "Later ideas"). Never by editing the file.

## Stack

**Backend**
- Python 3.12 (`.python-version`), managed with uv. `pyproject.toml` is the only place the
  version lives; the app reads it at runtime. Dependencies are locked in `uv.lock`.
- FastAPI and uvicorn, **one worker only**: the drawer is held in memory with a write lock
  and live-update subscribers.
- Pydantic request and response models; ruff, mypy and pytest. The file's structure is
  described once, by the Pydantic models in `inventory/layout/document.py`. The
  validator checks a file's shape with them, the API's OpenAPI description (and so the
  frontend's types) uses them, and `schema/drawer.schema.json` is generated from them
  (`python -m inventory.layout.document`). pytest fails if the schema file is out of
  date, and checks that the models and the schema agree on broken files.
- The command line, `inventory` (`serve [--reload]`, `validate`, `suggest`, `improve`,
  `--healthcheck`, `--version`), reads the same settings as the app, so `inventory
  validate` in the container checks the live file. Its tools only read the drawer.

**Frontend**
- React, TypeScript and Vite, with npm and a lock file. Node is pinned in
  `frontend/.nvmrc`, as Python is in `.python-version`.
- TanStack Query for fetching and refreshing data, React Router for pages.
- CSS Modules with CSS custom properties for design tokens. No UI kit.
- The browser's own `<dialog>` and `<select>` for dialogs and pickers. iOS handles native
  controls best (its own picker wheel, focus kept inside a modal dialog), so the app needs
  no headless component library. Where `showModal` is missing, a dialog opens plainly.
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
serves the drawer map, the level view, suggestion outlines and the moves in Improve
(F9). Grid sizes always come from the data; nothing assumes 20 × 10.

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
    files the app writes (the drawer, backups and logs) yours, so you can read them and
    restore a backup over SMB.
  - `docker-compose.dev.yml` builds locally with `.env`.
  - `.env.example` lists every setting.
- **CI:** `.github/workflows/publish.yml` runs for `main`, `v*` tags and manual runs only,
  never for PRs.
  - The test job runs `uv lock --check`, checks that a tag matches the version, then ruff
    (lint and format), mypy and pytest.
  - A frontend job runs `npm ci`, then the frontend's lint, type check, tests and build
    *(new)*.
  - An end-to-end job runs the Playwright tests against the backend serving the built
    app *(new)*. The publish job waits for all three.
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

- **Checking the file:** on every request that reads or changes the drawer, and at no
  other time, the backend checks the file's size, time and inode, and compares a hash
  when they change. Nothing polls the file in the background, and `/api/health` doesn't
  check it either, so an idle app doesn't keep the NAS busy. A file that fails to parse
  is retried for about a second before being reported, because a file copied in by hand
  can be caught half-written.
- **Logging:** stdout plus daily files, as in smartthings-pushover. One line per change,
  e.g. `moved X4 to cols 10–11, rows 7–8, level 2`, and one when a replaced file is
  picked up. Requests are logged only at DEBUG, so the health check adds no lines.
- **Health:** `/api/health` reports the version and the drawer as last read: its state,
  counts and when it was read. It doesn't check the file, so Docker's health check every
  30 seconds leaves the NAS alone. The version also appears in the app's footer.
- **Read-only mode:** when the file on disk fails validation (after a hand edit), pages
  still load, a banner lists the errors, and writes are refused.
- **Security without logins:** the app is for the home network only; add authentication
  before exposing it further.
  - Writes must send JSON and an `If-Match` header. Together these make browsers check
    with the server first (a CORS preflight), and the app allows no other origins, so
    other websites can't quietly send it changes.
  - `ALLOWED_HOSTS` blocks DNS rebinding.
- **Ready for a reverse proxy:** there is no HTTPS yet, but one is planned. The app keeps
  live updates working through a proxy (regular heartbeats, no buffering) and uses
  relative URLs only. It doesn't trust forwarded headers from another container yet;
  nothing needs the scheme or the caller's address until the proxy arrives.

## Design and devices

Looking modern and slick, and working properly on an iPhone, are requirements, not
polish. A clickable mock-up of the map, the bin detail and phone search is approved
before the screens are built. It was approved on 2026-12-10, with: the view from above
showing only the visible part of a partly covered bin, the iPhone opening on Find, and
Improve as a ranked list with each bin's new spot drawn on the map.

The design tokens (colours, type, spacing, corners, shadows and timings, in both themes)
are in `frontend/src/styles/tokens.css`; components use them through CSS Modules.

**Look**
- Clean and light, with generous spacing. The category colours are the main colours.
  Inter, Apple-style greys, blue for selection and links, amber for bins to lift first.
- Rounded corners, light shadows, translucent blurred top and tab bars.
- Loading placeholders rather than spinners.
- Gentle animation (View Transitions), turned off when the system's reduce-motion
  setting is on.
- A notice when the drawer changes from another device or tab, saying what changed.
- Dark mode, with darker category colours derived from each category's `ink` colour.
- On desktop, ⌘K opens search, and common actions have keyboard shortcuts.

**Layouts**
- Phones (narrower than 768 px, or turned sideways) get the iPhone layout; wider screens
  get the desktop one.
- **Desktop and iPad:** a sidebar (Map, Levels, Bins, Add, Improve), the map in the
  middle and bin details on the right.
- **iPhone:** a bottom tab bar (Find, Map, Bins, Add). Improve and Renumber are on the
  Bins screen.
  - Find is the home screen: a large search box. Choosing a result zooms the map to the
    bin, highlights what must be lifted first and says e.g. "Lift W2 and W3".
  - Bin details open as a bottom sheet that can be pulled to half or full height. With
    the phone turned sideways, they open in a panel on the right instead.
  - The map fits the screen width and shows codes only; pinch to zoom for more. In
    landscape there is room for names as well.
- The front of the drawer is at the bottom of every map, on every device.

**iOS requirements**
- `viewport-fit=cover`, with padding for the notch and home indicator (safe-area insets).
- Full-height screens use `100dvh`, not `100vh`.
- Text fields are at least 16 px, or Safari zooms in when you tap them.
- Touch targets are at least 44 pt, and nothing depends on hovering. That holds on an
  iPad too, which gets the desktop layout under a finger: controls that are smaller for
  a mouse grow to 44 pt for a coarse pointer, and text fields are 16 px there as well.
  Two things are exempt: bins and spots on the map, which are the size the drawer's grid
  makes them (the map zooms, and Find and the bin list reach any bin), and links in a
  line of text.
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
JavaScript bundle under about 200 KB gzipped. The app sends it that way: pages, scripts,
styles and the drawer's JSON go out gzipped.

## Features: MVP

### F1. Drawer map (home screen on desktop)
- The drawer from above: what you see looking down, with each square showing the highest
  bin there, at whatever level. Category colours, bold codes, names, and an "under:" list
  per bin.
- It isn't one level, so it shows depth: bins are shaded darker the deeper they are, and
  each shows the level it sits on ("L1"). Otherwise a bin at the bottom of a deep gap
  looks as if it floats at the top.
- Column numbers along the bottom, row numbers up the side, and a "Front of drawer"
  marker at the bottom.
- Free floor squares are drawn dashed. A partly visible bin shows its visible part.
- Clicking or tapping a bin opens its details (F3).

### F2. Level view
- A switch for each level: "Level 2 of 4". Bins starting on that level are solid; taller
  bins coming up from below are hatched with a dashed outline and labelled "from level N".
- Shows a count, e.g. "11 start here, 20 pass through".

### F3. Bin detail
- A side panel on desktop and a bottom sheet on the iPhone.
- Name, contents, keywords, size, compartments, category, usage, notes, previous codes.
- Location (columns, rows, level, turned or not), what it sits on, what's above it, and
  "How to reach it" (e.g. "Lift W2, then W3").
- Inline editing, saved straight away. Editable: name, short name, contents, keywords,
  compartments, usage, notes, category and size.
  - A field saves when you leave it (or press Enter); Escape puts it back. Saves go one
    at a time, each with the latest ETag. A refused one says which rules it breaks, under
    its field, and goes on saying it until that field changes or is saved.
  - Usage saves as soon as it's chosen, so there the arrow keys only move between the
    choices: Space, Enter or a tap chooses one. "Empty spare" is offered only for a bin
    in the spares category, here and when adding a bin.
  - Size changes are checked like any other layout change.
  - **Changing the category gives the bin a new code**, the next one in the new
    category, never one used before. The old code goes into its previous codes. The app
    asks first, naming the new code (from a dry run), and says to relabel the bin.
- Actions: Move, Remove from drawer (keep it with no home), Delete. For a bin with others
  on top, Remove and Delete say what to lift first instead of offering it.

### F4. Find (search)
- One search box. It matches code, name, contents, keywords and previous codes, and
  tolerates typos.
- Results show each bin's code, name and how to reach it. Choosing a result highlights
  that bin on the map, plus the bins that must be lifted first in a second style.
- On the iPhone this is the home screen (see "Design and devices").

### F5. Bin list
- A table of all bins: sortable, and filterable by category, usage, level, "on top" or
  "buried", and "no home". On the iPhone it becomes a compact list.
- A level's filter shows every bin on that level, including taller ones coming up from
  below, as the level view does.

### F6. Add a bin
- Form: name, short name (optional, ~15 characters), contents, category, size W × D × H,
  usage, compartments, keywords, notes.
- On submit, call `/api/suggest` and draw the top 5 spots on the map as ghost outlines,
  numbered and with their reasons (e.g. "slide under E5 jumper leads").
- The owner picks a suggestion, places the bin by hand, or saves it with no home.
  - Hand placement: tap, click or drag on the map, then turn the bin. The frontend asks
    `/api/suggest` for every valid spot (`all: true`) and snaps to the nearest, so
    feedback is instant without copying the rules into TypeScript. Squares no spot
    covers are hatched. Arrow buttons (and the arrow keys) step to the nearest spot in
    that direction, R or "Turn it" turns the bin, and Enter puts it there, as the button
    would. With Command, Control or Option held, the keys are left to the browser.
  - Why that list is complete: the support rule means every empty space in a valid drawer
    is open from above, so each footprint position has exactly one possible level. The
    server still checks the final save.
- Show the physical steps to make it real, e.g. "Lift E5 out, drop this in, put E5 back
  on top". They come from a dry run of the chosen spot, before anything is saved, and
  again once it is. On the iPhone the steps come before the list of spots.

### F7. Move a bin
- Same flow as adding, starting from an existing bin (`/move/W3`; an old code finds it
  too). The spot it's in isn't offered. If bins are on top of it, say which ones must
  move first and offer to move those; once one has moved, the app offers to carry on
  with this bin (`/move/M4?then=M2`).

### F8. Renumber codes
- An explicit action with a preview of the old → new mapping. Previous codes are kept.
  Afterwards, list the bins whose code changed, so their labels can be updated. One
  bin's old code can become another's new one, so the app says that every bin whose code
  changes needs a new label.
- On the Bins screen, next to the way into Improve. The iPhone's tab bar has no Improve
  tab, so on the phone both are reached from there.

### F9. Improve
- A list of moves that would make the layout better, by the same scoring that ranks
  suggestions (see "Where bins should go" in `docs/LAYOUT_RULES.md`). For each bin, the
  app compares its current spot with the best spot it could move to, scored as if it had
  gone, and lists the biggest gains first.
- Each move shows where the bin goes, why (e.g. "4 rows nearer the front, uncovers U2"),
  what it would cover, and the physical steps. It's drawn on the map.
- Only bins with nothing on top are listed: a buried bin can't move until those on top
  do, and once they have, it shows up if it's worth moving. A move must gain at least 1
  point (see `MIN_GAIN` in `inventory/layout/improve.py`).
- Apply a move with one tap: it is an ordinary move, checked and saved like any other.
  The list is worked out again after each move, because several bins can want the same
  spot. A move goes with the ETag of the drawer its list was worked out for, and can't
  be applied while the list is being fetched again, so one from an older list is never
  saved.
- A total for the whole drawer, so each move's effect shows: each move's gain is exactly
  how much the total falls (see "Where bins should go" in `docs/LAYOUT_RULES.md`).
- `GET /api/improve` gives the total and the moves; `inventory improve` prints them. On
  the sample drawer: of 35 placed bins, 13 have something on top, and 13 of the other 22
  could move somewhere better. Working it out takes about 0.03 seconds.

### F10. Health
- If the file on disk fails validation (e.g. after a hand edit), show a banner listing the
  errors, and keep the app usable read-only until they're fixed: Edit is hidden, the
  actions are off, and Add, Move and Improve say why. The server refuses changes too
  (`423 read_only`).

## API

All endpoints are JSON. Writes need `Content-Type: application/json` and
`If-Match: <etag>` (a SHA-256 of the file).

| Method | Path | Does |
|---|---|---|
| GET | `/api/health` | Version, and the drawer as last read; doesn't check the file |
| GET | `/api/drawer` | The whole document plus derived data: each bin's visible parts from above, above/below/sits-on per bin, reach steps, level views, free cells, volume used, the spares category, current issues. Returns an ETag; answers `304` to a matching `If-None-Match` |
| GET | `/api/events` | Server-sent events: `changed` when the drawer changes, plus regular heartbeats |
| GET | `/api/improve` | The drawer's total score and the moves that would lower it, biggest gain first (F9). Worked out once per version of the drawer |
| POST | `/api/bins` | Add a bin (`placement` or `slide_under` optional). Its code is always the next one in its category. `?dry_run=1` checks without saving |
| PATCH | `/api/bins/{code}` | Edit the fields listed in F3 (only those) |
| POST | `/api/bins/{code}/move` | Body `{placement}` or `{slide_under: "E5"}` |
| POST | `/api/bins/{code}/unplace` | Keep the bin, clear its placement |
| DELETE | `/api/bins/{code}` | Delete a bin |
| POST | `/api/suggest` | Body `{size, usage, category}` or `{move: code}`, plus `top` or `all: true`; returns ranked spots from `suggest.suggest`. Each says `where` it is and `how` the bin goes there (on what, or under what), as text |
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
delay), `changed` when the app changes the drawer or a request notices that the file was
replaced by hand (`{etag, state, source, summary, at}`, where `source` is `app` or
`outside`), and a `: ping` comment every 15 seconds. When the app stops, open streams end
at once, and browsers reconnect to the next container.

The server sends `changed` before it answers the request that made the change. A page
therefore holds the updates that arrive while one of its own changes is being sent, and
once that's answered drops the one for the version it saved. Its own changes aren't
announced back to it, and it fetches the drawer once for each.

Answers of 1 KB or more are gzipped for a client that accepts it. Live updates are a
stream and the fonts are compressed already, so those go as they are.

The OpenAPI description is at `/api/openapi.json`, with interactive docs at `/api/docs`.

Endpoints are thin wrappers over library functions in `inventory/layout/` (`ops.py` for
edits, `derive.py` for derived data, `suggest.py` for ranking spots). The command line's
read-only tools use the same functions. A future Claude client uses these endpoints too.

## Testing

- **pytest:**
  - rules on small hand-built drawers (`tiny()`);
  - whole-drawer behaviour on the sample fixture;
  - API tests: stale writes, outside edits, half-written files, invalid writes
    (overlapping, floating, unsupported), moving a bin with others on top, read-only mode
    and backups;
  - live updates through a real server, because the test client can't read a stream
    that never ends.
- **Frontend:** Vitest and Testing Library for components and screens, against the
  sample drawer as the API serves it (`frontend/src/test/sample-view.json`, written with
  the OpenAPI description; pytest checks it's current).
- **End to end:** Playwright on desktop Chromium and on WebKit with an iPhone profile,
  covering the definition of done (`npm run e2e` in `frontend/`). An iPad profile runs
  one test, which the iPhone runs too: it walks every screen and checks the sizes of
  what can be tapped and of text fields. The tests start the
  real backend on a copy of the sample drawer and put the sample back before each test.
  Placing by hand is aimed at a full stack, the edge of a bin a new one could tip into,
  and open floor; the server's own refusals are tested by rewriting the page's requests
  to overlapping, floating and tipping placements, and to moving a bin with others on
  top. Each test that changes the drawer checks the file afterwards with
  `inventory validate`. Beyond the definition of done they cover editing a bin,
  renumbering, Improve waiting for its list after a move, and live updates: with two
  pages open, the one that makes a change isn't told of it and the other is, and a page
  is told when the file is replaced by hand.
- **Before 1.0:** a check on a real iPhone, in Safari and from the home screen.

## Plan

Each phase is a branch and a PR. CI doesn't run on PRs, so the local checks are the gate.

| # | Phase | Contents |
|---|---|---|
| 0 | Import | Done: the repo as the chat produced it, minus the data, renders and owner's name; public repo with the ruleset |
| 1 | Tooling | Done: uv project, `inventory` package, lint cleanup, sample fixture, `DRAWER_FILE`, docs |
| 2 | Pipeline | Done: minimal API (`/api/health`, `/api/drawer`) and placeholder page, `inventory` command line, Dockerfile, compose files, CI, Dependabot, release 0.1.0, deployed to the NAS with the live file switched over |
| 3 | Rules library | Done: `ops.py`, `derive.py` and the fixes listed below, each with tests |
| 4 | API | Done: file store (checked on requests that read or change the drawer, never polled; `/api/health` doesn't touch it), live updates for the app's own changes, ETags, backups, change log, every endpoint, API tests, generated TypeScript types. Also the change of direction: a standalone app for organising the drawer, changed only through its API, with no print pack |
| 5 | Clean-up | Done: removed what was left of the Claude-chat era (see "Clean-up" below) |
| 6 | Design and shell | Done: mock-up approved, design tokens, desktop and iPhone layouts, manifest and icons, dark mode |
| 7 | Read features | Done: F1, F2, F3 (read-only), F4, F5. Release 0.2.0; 0.2.1 shows depth in From above |
| 8 | Edit and improve | Done: F3 editing, F6, F7, F8, F9 (Improve), F10. Release 0.3.0 |
| 9 | 1.0 | This PR: end-to-end tests for the definition of done in CI, NAS docs (updating, versions, going back). The owner checks a real iPhone. Release 1.0.0 |

### Clean-up

The first version was built for Claude chats that edited `drawer.json` directly and
produced a printed pack. The app replaces both, so phase 5 removed what was there for
them:

- `tools/` (the claude.ai sheet and the print canvas), with its ruff exclusion and its
  line in `.dockerignore`.
- The local-only reference renders in `docs/reference/print/` and their `.gitignore`
  line. They showed the real drawer and only ever guided the print pack; the approved
  mock-up is the visual reference from phase 6.
- The `edit` command line (`inventory edit` and `python -m inventory.layout.edit`).
  Changes go through the app or its API. `validate` and `suggest` stay, as read-only
  tools, run as `inventory validate` and `inventory suggest`.
- `model.save`'s in-place mode, kept for chat sandboxes. Only the app saves now, always
  atomically.
- The standard-library-only rule and the promise that `python3 -m
  inventory.layout.<tool>` runs from a plain checkout. With it went `model`'s own lookup
  of the drawer file (`DRAWER_FILE`, else `data/drawer.json`): the settings in
  `inventory.config` are the one place that decides.
- Three descriptions of the file's structure (`schema/drawer.schema.json`, a
  hand-written copy in `validate.check_shape` and the API's Pydantic models) became one:
  the models in `inventory/layout/document.py`, with the schema generated from them.
  Pydantic is now a direct dependency.

Problems found in the rules library, all fixed in phase 3:
- `edit.py` reported errors by exiting (`SystemExit`). `ops.py` raises typed errors
  instead: `NotFound`, `Blocked` (with the bins to lift, in order), `Invalid` (with the
  issues) and `EditError` for bad input. (`edit.py` was later removed in phase 5.)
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
  `derive.reach_text` replace them, for the app and the tools.
- `parse_at` and the print helpers assumed the drawer is called `main` and is 20 × 10.
  They now read both from the data.
- New codes could reuse a number still in `previous_codes`, so an old label could match a
  new bin. New codes now skip every number used before.

## Not in v1

- Logins. The app is for the home network; add authentication before exposing it further.
- A database, or more than one user.
- Whole-drawer re-optimisation. Improve (F9) suggests one move at a time.
- Offline use on the iPhone (needs HTTPS, which comes with the reverse proxy).

## Later ideas

- HTTPS through a reverse proxy, then a service worker for offline use and a full
  home-screen app.
- Claude as a client of the API, e.g. an MCP server over the same endpoints, so Claude's
  changes are checked, backed up and logged like the app's.
- Usage from real use: count how often each bin is looked up or opened in the app, and
  suggest a new usage tier when a bin's use has drifted from its rating. Usage drives all
  the scoring, so suggestions and Improve would work from facts rather than guesses.
  Needs a schema change (a per-bin count, or a log of lookups).
- Undo, using the backups.
- More drawers or storage units (the schema already allows `drawers[]`).
- QR or NFC tags per bin; scanning one opens the bin's page.
- Photos per bin, quantities and low-stock flags.
- A whole-drawer re-optimiser (CP-SAT) that proposes a reshuffle with a move-by-move plan.
  It needs a solver library in `inventory/layout`, which the old standard-library-only
  rule ruled out.
- Adding bins by voice.

## Definition of done for the MVP

- The local checks pass: `uv run pytest`, `uv run ruff check .`, `uv run mypy`, and the
  frontend's lint, type check, tests and build. API tests run against fixtures.
- The image from GHCR runs on the NAS with the published compose file, loads the live
  `drawer.json`, and its map shows every bin where the file puts it.
- Adding the example bin "USB-C cables, 2×2×1, usage 2, category U" through the UI offers
  valid suggestions, saves to `drawer.json`, and `inventory validate` still passes.
- No sequence of UI actions can save an invalid layout. End-to-end tests try overlapping,
  floating and unsupported placements, and moving a bin that supports others.
- Improve lists moves for the live drawer, and applying one through the UI lowers the
  drawer's total and leaves a valid layout.
- A backup copied over `drawer.json` shows up on the next page load, without a restart.
- Find, the map and bin details work on an iPhone, in Safari and from the home screen.
