# Inventory system: web app spec

A web app for a stacked Gridfinity drawer. It answers "where is it and what do I lift to
get it?", and makes adding, moving and reorganising bins quick without ever making the
layout invalid.

One owner, who is also the only user. It runs on their own machine or home server.

## Background

- One drawer, a 20 × 10 Gridfinity grid, 4 height units tall. Bins stack.
- 69 bins today, filling 688 of 800 cube units. Two floor squares are free.
- Bins are grouped into categories (wires, batteries, 3D printing…) and rated by how often
  they're used. Busy bins are at the front and on top.
- The layout and print pack were first built in Claude chats. The owner will keep making
  changes in Claude chats as well as in the app, so both edit the same data file.
- Read `docs/LAYOUT_RULES.md` before writing any placement code.

## Principles

1. **`data/drawer.json` is the source of truth.** No database in v1. The backend reads and
   writes that file. Git provides history.
2. **One implementation of the rules.** Validation, suggestions and edits live in
   `tools/layout/` (Python, standard library only). The backend imports them and the
   frontend calls the backend. Rules are never re-implemented in TypeScript for v1. A
   client-side port for instant drag feedback is a later option, and must then be tested
   against the same fixtures.
3. **The file can change underneath the app.** A Claude chat or a text editor may edit
   `drawer.json` while the app is running. The backend reloads when the file changes and
   rejects stale writes using an ETag. The UI says when the data was reloaded.
4. **Invalid layouts can't be saved.** Every write runs the validator first and is refused
   with readable errors if anything fails.
5. **Stable file format.** Save through `model.save(data, atomic=True)`: 2-space indent,
   bins in code order, UTF-8. Diffs stay small and readable.

## Suggested stack

This is a suggestion; change it if there's a good reason.

- **Backend:** Python 3.11+, FastAPI and uvicorn, importing `tools.layout`.
- **Frontend:** React, TypeScript and Vite. Drawer maps as SVG, one `<g>` per bin, so
  hit-testing and highlighting are simple. Plain CSS or CSS modules; no heavy UI kit is
  needed.
- **Print:** HTML pages with `@page { size: A4 landscape; margin: 0 }`, laid out at
  1123 × 794 px like the reference renders.
- **Run:** one command for development (`make dev` or a `justfile`), and a Dockerfile for
  the home server.

## Features: MVP

### F1. Drawer map (home screen)
- Top view of the drawer, matching `docs/reference/print/Main.png`: category colours,
  bold codes, names, and an "under:" list per bin.
- Column numbers 1–20 along the bottom, row numbers 1–10 up the side, and a "Front of
  drawer" marker at the bottom.
- Free floor squares are drawn dashed. A partly visible bin shows its visible part.
- Clicking a bin opens its detail panel (F3).

### F2. Level view
- A switch for levels 1–4, matching `docs/reference/print/Layer1-4.png`: bins starting on
  that level are solid, taller bins coming up from below are hatched with a dashed outline
  and labelled "from level N".
- Shows a count, e.g. "11 start here, 20 pass through".

### F3. Bin detail panel
- Name, contents, keywords, size, compartments, category, usage, notes, previous codes.
- Location (columns, rows, level, turned or not), what it sits on, what's above it, and
  "How to reach it" (e.g. "Lift W2, then W3").
- Inline editing of the text fields and usage, saved straight away.
- Actions: Move, Remove from drawer (no home), Delete.

### F4. Search
- One search box. Matches code, name, contents and keywords; tolerant of typos.
- Results list each bin with code, name and how to reach it. Choosing a result highlights
  that bin on the map, plus the bins that must be lifted first in a second style.

### F5. Bin list
- A table of all bins, like the claude.ai inventory sheet: sortable, and filterable by
  category, usage, level, "on top" or "buried", and "no home".

### F6. Add a bin
- Form: name, short name (optional, ~15 characters), contents, category, size W × D × H,
  usage, compartments, keywords, notes.
- On submit, call `/api/suggest` and draw the top 5 spots on the map as ghost outlines,
  numbered and with their reasons (e.g. "slide under E5 jumper leads").
- The owner picks a suggestion, or places it by hand: click a cell, choose a level, turn it,
  with live validation messages. He can also save it with no home.
- Show the physical steps to make it real, e.g. "Lift E5 out, drop this in, put E5 back on
  top".

### F7. Move a bin
- Same flow as adding, starting from an existing bin. If bins are on top of it, say which
  ones must move first and offer to move those.

### F8. Renumber codes
- An explicit action with a preview of the old → new mapping. Previous codes are kept.
  Afterwards, offer to open the print pack, because the labels on paper will be stale.

### F9. Print pack
- Pages identical in content and close in look to `docs/reference/print/`: drawer map, A–Z,
  bin contents (as many pages as needed, filled column by column with whole categories),
  and levels 1–4.
- Each page fits one A4 landscape sheet with nothing clipped. A "Print all" button and
  per-page print.

### F10. Health
- If the file on disk fails validation (e.g. after a hand edit), show a banner listing the
  errors. Keep the app usable read-only until they're fixed.

## API sketch

All endpoints are JSON. Writes need `If-Match: <etag>` (a hash of the file) and return
`409` if it's stale. Validation failures return `422` with the issue list from
`validate.check`.

| Method | Path | Does |
|---|---|---|
| GET | `/api/drawer` | The whole document plus derived data: top view, above/below per bin, reach text, free cells, volume used. Returns an ETag |
| GET | `/api/events` | Server-sent events: `changed` when `drawer.json` changes on disk |
| POST | `/api/bins` | Add a bin (`placement` or `slide_under` optional). `?dry_run=1` checks without saving |
| PATCH | `/api/bins/{code}` | Edit fields other than placement |
| POST | `/api/bins/{code}/move` | Body `{placement}` or `{slide_under: "E5"}` |
| POST | `/api/bins/{code}/unplace` | Keep the bin, clear its placement |
| DELETE | `/api/bins/{code}` | Delete a bin |
| POST | `/api/suggest` | Body `{size, usage, category}` or `{move: code}`; returns ranked spots from `suggest.suggest` |
| POST | `/api/validate` | Validate a document sent in the body; returns the issues |
| POST | `/api/renumber` | `?dry_run=1` returns the mapping; otherwise applies it |

Where possible these should be thin wrappers over `tools/layout/edit.py` logic. Factor
shared functions out of the CLI as needed, but keep the CLI working, because Claude chats
use it.

## Not in v1

- Logins. It runs on localhost or the home LAN. If it's ever exposed further, add auth
  first.
- A database, or more than one user.
- Automatic whole-drawer re-optimisation.

## Later ideas

- More drawers or storage units (the schema already allows `drawers[]`).
- QR or NFC labels per bin (print a sticker sheet; scanning opens the bin's page).
- Photos per bin, quantities and low-stock flags.
- Whole-drawer re-optimiser (CP-SAT) that proposes a reshuffle with a move-by-move plan.
- History and undo through git commits made by the backend.
- A phone-friendly quick find, and adding bins by voice.

## Definition of done for the MVP

- `python -m pytest` passes, including new API tests against fixtures.
- The app loads the current `data/drawer.json`, and its map matches
  `docs/reference/print/Main.png` bin for bin.
- Adding the example bin "USB-C cables, 2×2×1, usage 2, category U" through the UI offers
  valid suggestions, saves to `drawer.json`, and `python -m tools.layout.validate` still
  passes.
- No sequence of UI actions can save an invalid layout. Try overlapping, floating and
  unsupported placements, and moving a bin that supports others.
- Editing `drawer.json` outside the app (e.g. `python -m tools.layout.edit set X1 usage=3`)
  shows up in the app without a restart.
- Every print page fits on one A4 landscape sheet with nothing clipped.
