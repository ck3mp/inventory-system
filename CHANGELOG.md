# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.1.0] - 2026-12-10

### Added

- The app sends its pages, scripts, styles and the drawer's JSON gzipped. On the sample
  drawer the first load falls from about 515 kB to about 155 kB, and the drawer, fetched
  again after every change, from 24 kB to 4 kB. Live updates and fonts go as they are.
- Each suggested spot says `where` it is and `how` the bin goes there (on what, or under
  what) as separate fields, in the API and in `inventory suggest --json`. `reason` is
  still the whole line.
- The drawer's derived data names the category for empty spares (`spares_category`).

### Changed

- Improve is worked out once per version of the drawer, not on every request: about
  30 ms the first time on the sample drawer and 1 ms after that.
- The health check, which runs every 30 seconds, no longer loads the rules library. It
  starts in a little over half the time: 39 ms against 71 ms on a Mac.
- A bin being moved is no longer offered the spot it's already in, in the app, the API or
  `inventory suggest`. Turning it where it stands and swapping it with the bin under it
  are still offered.
- Moving a bin to where it already is says "no change" and saves nothing; it used to take
  a backup and log a move.
- An empty spare (category Z) that has a usage needs one of the drawer's tiers, like any
  other bin. Before, any number passed the check.
- `inventory suggest` for a new bin needs `--category` as well as `--size`, and checks
  the size, usage and category exactly as the app does.
- A new bin's default short name is the first 15 characters of its name, not 16, to
  match the form's hint.
- The rules library refuses to change a drawer that already breaks the rules, as the app
  always has. The "Drawer file has errors" banner now says what to do, restore a backup
  and reload the page, and no longer suggests correcting the file by hand.
- In a bin's editor the arrow keys only move between the "How often it's used" choices,
  and Space, Enter or a tap chooses one. Each arrow press used to save the choice it
  landed on, with a backup and a log line for every one passed over.
- "Empty spare" is offered only for a bin in the spares category, in the editor and when
  adding a bin. The server refuses it for any other.
- Renumber says that every bin whose code changes needs a new label, because one bin's
  old code can become another's new one. It used to say old labels still find their
  bins, as did `docs/LAYOUT_RULES.md`.
- The editor limits a short name to 24 characters, as the Add form does.

### Removed

- `code` in `POST /api/bins`. It let a new bin take a code from another category, or one
  an old label still carries. A new bin's code is always the next one in its category;
  the app never sent the field.

### Fixed

- Everything that can be tapped is at least 44 px each way on a touch screen, as the spec
  requires. On the iPhone the map's view switch, the Bins "Show" buttons, the usage and
  "How to choose" controls, Find's clear button and the handle of a bin's details were
  28 to 40 px. On an iPad, which has the desktop layout, the sidebar, the search box, the
  view switch, the Bins filters and the table's headings were 32 to 40 px, and text
  fields were under the 16 px at which Safari stops zooming in on them. With a mouse the
  desktop layout looks as it did.
- A page no longer announces its own changes back to itself, such as "Updated W1: notes"
  after each field edited, or fetches the drawer twice for each one. The live update for
  a save arrives before the save's answer, when the page couldn't yet tell it was its
  own. Changes from other devices are announced as before.
- In the editor, why a change was refused stays under its field until that field changes.
  Saving another field used to clear it and show "Saved" while the refused value was
  still in its box.
- Escape in the editor's size boxes puts the size back. It used to close the panel.
- Improve could save a move from a list worked out before the last change, if "Apply
  this move" was pressed before the new list arrived. The button now waits for the list,
  and the server refuses a move from an older one.
- Placing a bin by hand, Enter no longer saves a spot the server has refused, or saves
  twice when pressed twice. Keys with Command, Control or Option held are left to the
  browser: Command-R used to turn the bin and not reload the page.
- Choosing another bin while editing one ends the edit. Coming back to the first used to
  open its editor again.
- A page address with a null byte, or one longer than a file name can be, gets the app
  like any other address. It used to answer 500 and log a traceback.
- `inventory validate`, `suggest` and `improve` say what's wrong, instead of ending in a
  traceback, when the drawer file is missing, isn't JSON or has the wrong shape. So does
  `suggest` for a bin that doesn't exist, a size like `2x2`, or a usage or category the
  drawer doesn't have.
- The tools' `--help` names the command as typed (`inventory suggest`, not a file path),
  and `inventory validate` takes `--file` like the other two.

## [1.0.0] - 2026-12-10

### Added

- End-to-end tests for the definition of done, in desktop Chrome and in WebKit as an
  iPhone, against the real backend: adding the example bin from the suggestions, placing
  by hand, the server refusing overlapping, floating and tipping placements and moves of
  buried bins, applying an Improve move, restoring a backup, and Find, the map and a
  bin's details on the phone. CI runs them before publishing an image.
- The README says how to update on the NAS, stay on a release, go back to an earlier
  version and check the app is healthy, with the Synology commands.

## [0.3.0] - 2026-12-10

### Added

- Editing a bin, from its details: name, short name, category, usage, size,
  compartments, contents, keywords and notes. Each field saves when you leave it, and a
  change the rules don't allow is refused with the reasons. A new category gives the bin
  a new code: the app asks first, names the code, and says to relabel the bin; the old
  code still finds it.
- Remove from drawer (keep the bin with no home) and Delete, each asking first. A bin
  with others on top says what to lift first instead.
- Add a bin: the details, then the five best spots on the map, numbered, with their
  reasons and what each would cover. Or place it by hand: tap, click or drag and it snaps
  to the nearest spot where it fits, with buttons (and arrow keys) to step it along and
  turn it, and hatching where it can't go. Or save it with no home. Before and after
  saving, the app lists the steps to do in the real drawer.
- Move a bin, the same way. A bin with others on top says which to move first, and comes
  back to it afterwards.
- Improve: the drawer's score and the single moves that would lower it, biggest gain
  first, each drawn on the map with why it's better and the steps. Apply one and the list
  is worked out again. Also `GET /api/improve` and `inventory improve`.
- Renumber codes front to back from the Bins screen, with a preview, then the list of
  bins to relabel. On the iPhone, Improve is on the Bins screen too.
- A notice for each change made here, saying what it did.

### Changed

- While the drawer file has errors, the banner lists them, and the app is read-only:
  editing and the actions are off, and Add, Move and Improve say why.
- A bin that isn't an empty spare must have a usage; the message now says so.

## [0.2.1] - 2026-12-10

### Fixed

- The map's top view looked like a single level, so a bin at the bottom of a deep gap
  seemed to float at the top. It's now called "From above" ("Above" on the iPhone) and
  says what it shows: what you see looking down, each square showing the highest bin
  there, at whatever level. Bins are shaded darker the deeper they are and show the level
  they sit on (e.g. "L1"), with a key under the map.

## [0.2.0] - 2026-12-10

### Added

- The drawer map, the desktop's home screen. The top view shows the drawer as you see it
  when you open it: category colours, codes, names and what's under each bin, with a
  partly covered bin drawn as the part you can see, free squares dashed, row and column
  numbers and the front of the drawer at the bottom. Each level can be seen on its own
  ("Level 2 of 4", "9 start here, 5 pass through"), with taller bins coming up from below
  hatched and labelled "from level 1".
- A bin's details, beside the map on desktop and in a bottom sheet on the iPhone that
  pulls up to full height (a panel on the right when the phone is turned sideways):
  contents, keywords, size, compartments, category, usage, notes, previous codes, where it
  is, what it sits on, what's above it, and how to reach it step by step (lift, take out,
  put back). Choosing a bin highlights it, marks the bins to lift first in amber and
  outlines it when it's hidden. The chosen bin is in the address (`?bin=M2`), so a reload
  or a bookmark keeps it. Read-only for now; editing comes in the next release.
- Find: one search box that matches codes, previous codes, names, contents and keywords,
  and forgives typos. On the iPhone it's the home screen, with the most used bins and the
  categories; choosing a result opens the map zoomed in on the bin, with what to lift
  first. On desktop it's in the top bar (⌘K or /), and the map fades the bins that don't
  match as you type.
- The bin list: on desktop, a table sorted by any column and filtered by on top, buried,
  no home, category, usage and level, with the chosen bin's details beside it; on the
  iPhone, a compact list that opens each bin on the map. The filters are in the address.
- On the iPhone the map fits the screen width and shows codes; pinch to zoom for names,
  or choose a bin and the map zooms to it.
- The frontend's tests run against the sample drawer as the API serves it
  (`frontend/src/test/sample-view.json`), written by `uv run python -m inventory.api.openapi`
  along with the API description. pytest fails if it's out of date.
- The app's design and frame, from the approved mock-up. On desktop and iPad: a sidebar
  (Map, Levels, Bins, Add, Improve) and a top bar with the drawer's totals. On the
  iPhone: a tab bar (Find, Map, Bins, Add), large titles, and room for the notch and the
  home indicator; it opens on Find. Light and dark themes follow the system, with darker
  category colours made from each category's ink colour. The Inter font is served by the
  app. Add and Improve say what they will do; they come in the next release.
- Add to Home Screen on the iPhone: a web app manifest and icons, so the app opens full
  screen like an app.
- A banner when the server can't be reached or the drawer file is missing, unreadable or
  breaks the rules, and a notice saying what changed when the drawer changes from another
  device or tab. Coming back to the app refetches the drawer, because iOS drops the live
  connection in the background.
- The whole API, as the spec lists it: add, edit, move, unplace and delete bins, renumber,
  suggest and validate, alongside the drawer and health. Changes need `If-Match` with the
  drawer's ETag, so one made from an out-of-date page is refused (409) instead of
  overwriting a newer edit. `?dry_run=1` checks a change without saving it. Every error
  has the same shape, `{"error", "detail"}` plus the issues, the bins to lift or the
  current ETag where they apply. The interactive docs are at `/api/docs`.
- `GET /api/drawer` includes everything derived from the drawer: per bin what it sits on,
  what's above and below it, what to lift to reach it and how much shows from above; level
  views, free squares, volume and counts.
- Live updates at `/api/events`: a `changed` event whenever the app changes the drawer,
  so open pages update by themselves and say what changed.
- The app keeps the drawer in memory and checks the file on every request that reads or
  changes the drawer, and never in the background or for the health check, so an idle app
  leaves the NAS alone. A file replaced by hand, such as a restored backup, shows on the
  next page load. The app waits up to a second for a file caught half-written, and goes
  read-only (423) while the file breaks the rules.
- Backups: before every change the app makes, and whenever it notices the file was
  replaced, the previous version is copied to `data/backups/drawer-YYYY-MM-DDTHH-MM-SS.json`.
  They're kept for `BACKUP_RETENTION_DAYS` (365). `BACKUP_DIR` moves them.
- One log line per change, e.g. `updated B1: usage`, and one when a replaced file is
  picked up.
- The frontend's API types are generated from the API's OpenAPI description
  (`frontend/openapi.json`, `npm run api-types`). pytest and `npm run check` fail if
  either is out of date, and CI checks the types.
- `inventory/layout/ops.py`: every change to the drawer (add, edit, move, slide under,
  unplace, delete, renumber) as one library for the app. Each change
  works on a copy, is checked against the rules, and comes with a summary and the steps to
  do it by hand. Errors are typed and say what's in the way: `NotFound`, `Blocked` (the
  bins to lift, in order), `Invalid` (the issues) and `EditError` for bad input.
- `inventory/layout/derive.py`: what the app needs to know about each
  bin (what it sits on and carries, what's above and below it, what to lift to reach it,
  how much of it shows from above, its headroom), plus level views, free cells, volume
  and counts.
- The validator checks the file's shape before the rules, so a hand-edited file gets a
  list of problems instead of a crash. `/api/drawer` lists those
  problems (e.g. "size must be width, depth and height as positive whole numbers")
  instead of only saying the file couldn't be read.
- A "Synology NAS" section in the README: where the deployment lives, the account in
  `user:`, and the data folder's permissions. A folder made over SMB isn't writable by
  the container; the fix is to give `data/` to your account in Linux mode
  (`chown -R 1026:100 data && chmod -R u+rwX data`), which drops the Synology access
  list. Synology notes are kept out of the general sections.

### Changed

- A change of direction: this is a standalone app for keeping the drawer well organised,
  and the app is the only way to change the drawer. Claude chats no longer edit
  `drawer.json`; Claude may come back later as a client of the API, like any other. The
  print pack is dropped. The spec adds Improve, a list of moves that would make the
  layout better, and a clean-up phase for what's left of the chat era. The README's
  Claude-chat section is gone, and its command-line section covers only the read-only
  tools.
- `GET /api/health` reports the drawer as last read and no longer checks the file, so
  Docker's health check every 30 seconds leaves the NAS alone. The app's pages read
  `GET /api/drawer`, which does check it.
- A `503` from `GET /api/drawer` now has the shared error shape, with the file's state
  under `status`.
- On `docker stop`, open live-update connections end at once, so the app stops in well
  under a second instead of waiting for them.
- The structure of `drawer.json` is described once, by Pydantic models in
  `inventory/layout/document.py`. The validator checks a file's shape with them, with the
  same readable messages; the API uses them; and `schema/drawer.schema.json` is
  generated from them (`uv run python -m inventory.layout.document`). The API
  description is more precise as a result: patterns, minimums, and fields that may be
  left out but not set to null. Pydantic is now a direct dependency.
- Only the editable fields of a bin can be changed (name, short_name, contents, keywords,
  compartments, usage, notes, category and size), each value is checked, and a new
  category gives the bin a new code, keeping the old one in `previous_codes`.
- The command-line tools run as `inventory validate` and `inventory suggest`, and only
  read the drawer. They use the app's settings to find the file.
- Reach texts say "Lift A2 and A3" for bins that come off together, and
  "Lift A4, then A3" only when one is under the other.
- New codes skip numbers still listed in `previous_codes`, so an old label never matches
  a different bin.
- `docker-compose.yml` runs the app as your NAS account (`user: "1026:100"`, the first
  account on a Synology NAS), so the files it writes, such as the daily logs, stay
  editable over SMB and the other way round. The README no longer says to `chown` the
  data folder to uid 1000, and explains how to check who the app runs as.

### Removed

- What was left of the Claude-chat era: `tools/claude` (the claude.ai sheet and the
  print canvas), the `edit` command line (`inventory edit`,
  `python -m inventory.layout.edit`), the in-place save that chat sandboxes needed, and
  the rule that `inventory/layout` uses only the standard library, so
  `python -m inventory.layout.<tool>` no longer runs on its own. Changes go through the
  app or its API.

### Fixed

- The app serves its font as `font/woff2`; Python's own table of file types lacks it.
- A local `docker build` after a code change could install the previous code: uv's cache
  keys our own package on `pyproject.toml`, not on the code. The Dockerfile now rebuilds
  the package every time. Images built by CI weren't affected, because CI starts with an
  empty cache.
- What to lift first now includes a bin on the far end of a long bin lying across the
  one you want.
- Saving keeps the file's permissions (0644 for a new file), syncs it to disk before
  renaming, and no longer leaves its temporary file behind on error.
- Suggestions for moving a bin count the bins it was covering, so covering them again
  costs points.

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

[Unreleased]: https://github.com/ck3mp/inventory-system/compare/v1.1.0...HEAD
[1.1.0]: https://github.com/ck3mp/inventory-system/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/ck3mp/inventory-system/compare/v0.3.0...v1.0.0
[0.3.0]: https://github.com/ck3mp/inventory-system/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/ck3mp/inventory-system/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/ck3mp/inventory-system/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/ck3mp/inventory-system/releases/tag/v0.1.0
