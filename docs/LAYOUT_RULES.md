# Layout rules

How the drawer is described, what makes a layout valid, and how bins are placed.
The reference implementation is in `inventory/layout/`: `validate.py` checks a drawer,
`ops.py` makes changes, `derive.py` works out how bins relate (what's on top, what to lift)
and `suggest.py` ranks places to put a bin. The web app must follow these rules exactly and
calls that code rather than copying it.

## The drawer

- Each drawer's `grid` gives its size: `cols` units wide, `rows` units deep and `levels`
  height units tall. The real drawer is 20 × 10 × 4 and the made-up sample is 12 × 8 × 4.
  Code reads the size from the data and never assumes it.
- The schema allows more drawers (`drawers[]`); only `main` exists today. A placement with
  no `drawer` is in the first one.
- **Columns** run from 1 at the left to `cols` at the right, as you look down into the
  drawer from the front.
- **Rows** run from 1 at the front (nearest you) to `rows` at the back.
- **Levels** are height units, from 1 to `levels`. Level 1 is the drawer floor. A 2-high bin on the floor
  fills levels 1 and 2, and the next bin on top starts at level 3.
- On every map, the front of the drawer is at the bottom of the page.

The term is always "level", meaning the height a bin's base sits at. Don't use "layer" for a
bin's position in its stack. The printed layer maps are drawn per level.

## Bins

- `size` is `width × depth × height` in grid units, as measured. It never changes when a
  bin is turned.
- `placement.rotated: true` means the bin is turned 90°, so its footprint is `depth × width`.
- `placement.col/row` is the front-left corner of the footprint: the lowest column and
  lowest row it covers.
- `placement: null` means the bin exists but has no home yet. The validator gives a
  warning for this, not an error.
- `usage` is a tier: 1 most used, 2 regular, 3 occasional, 4 rarely. Empty spare bins use
  `null`.
- Codes are a category letter plus a number, e.g. `W3`. See "Codes" below.

## What makes a layout valid

1. **A well-formed file, unique codes and known categories.** The validator first checks
   the file's shape against `schema/drawer.schema.json`: required fields, types, no
   unknown fields, positive whole-number sizes. A hand-edited file with the wrong shape
   gets a list of problems, never a crash, and the other rules are checked once the shape
   is right.
2. **Inside the drawer.** `col + footprint width − 1 ≤ cols`,
   `row + footprint depth − 1 ≤ rows`, `level + height − 1 ≤ levels`.
3. **No overlaps.** No two bins share a cell at any level.
4. **Supported.** A bin above level 1 needs, under every cell of its footprint, the top of
   some bin exactly one level below its base. Nothing hangs in mid-air, and nothing rests
   on a gap.
5. **Bridging.** Gridfinity bins are hollow. A bin on top rests on the stacking lip
   around the edge of each bin below it. For each bin underneath, the overlap must run that
   bin's full width or its full depth. The upper bin then sits on two opposite edges of
   the lower bin's lip and can't tip into it.

```
  OK: same footprint         OK: 4x2 across two 2x2s      OK: 2x2 across a 2x4
  ┌──┐                       ┌──────┐                     ┌──┐
  │B │                       │  C   │                     │B │   B spans A's full width
  │A │                       │A1│A2 │                     │A │
  └──┘                                                    │  │
                                                          └──┘
  NOT OK: 1x1 on the corner of a hollow 2x2
  ┌─┬─┐   B touches A's lip on only two adjacent sides and tips into A
  │B│ │
  ├─┘ │
  │ A │
  └───┘
```

A bin can be partly visible from above, e.g. a 2×2 with a 5×2 bin over half of it. That
is allowed as long as rules 4 and 5 hold for the bin on top.

## Reaching a bin

To get a bin out, first lift everything resting on it, then everything resting on those,
and so on up. That includes a bin on the far end of a long bin that lies across the one
you want: the long bin can't come off while anything is on it.

The bins to lift come in rounds, top first. Each round is the bins with nothing left on
them, so they can come off in any order:

| On the bin | Reach text |
|---|---|
| nothing | On top |
| one stack, A4 on A3 | Lift A4, then A3 |
| A2 and A3 side by side | Lift A2 and A3 |
| A2, A3 and A4 on A1, which is on the bin | Lift A2, A3 and A4, then A1 |

`derive.py` works this out in one place (`lift_order`, `reach_text`) for the app, the print
pages and the tools' messages.

## Moving and removing bins

- A bin with anything on top of it can't be moved, unplaced or deleted until the bins
  above it are moved, because they would lose their support. The tools refuse and list the
  bins in the way, in the order to lift them:
  "Can't move A1 while bins are on top: lift A4, then A3 first."
- **Slide under:** to put a bin underneath an existing top bin X, X must have the same
  footprint, either way round. The new bin takes X's place and X goes back on top, raised
  by the new bin's height. This is the usual way to store something rarely used without
  burying anything busy.

## Changing the drawer

`ops.py` makes every change: add, edit, move, slide under, unplace, delete and renumber.
The command line (`edit.py`) and the app both call it. Each change:

- works on a copy, and never changes the drawer it was given;
- is checked against every rule above, and refused with the problems listed if the result
  breaks one. If the file already broke the rules, a change is accepted only if it leaves
  no errors, so a change that puts things right goes through;
- sets `updated` to today's date;
- comes with a one-line summary and the steps to do it by hand ("Lift A2 out",
  "Put A4 in its place", "Put A2 back on top").

Only these fields are edited directly: `name`, `short_name`, `contents`, `keywords`,
`compartments`, `usage`, `notes`, `category` and `size`. A new size is checked like a
move. A new category gives the bin a new code, the next one in that category, and keeps the
old code in `previous_codes`. Placements change only by moving, sliding under or
unplacing, and codes only by a category change or renumbering.

## Where bins should go

Busy bins belong at the front and on top. Rarely used bins go underneath and towards the
back. Bins in the same category stay close together. `suggest.py` ranks every valid spot
by a score; lower is better:

| Part | Score | Why |
|---|---|---|
| front | usage weight × distance from the front, in rows | busy bins near you |
| buried | 8 × usage weight of each visible bin it would cover | don't bury busy bins |
| hidden | 8 × the bin's own usage weight if it ends up underneath | busy bins stay on top |
| apart | 0.6 × distance to the nearest bin in the same category | keep groups together |
| height | 0.1 × levels up | prefer lower, steadier stacks |

Usage weights are set in `usage_tiers[].weight` (10, 4, 1.5, 0.5). Empty bins weigh 0.2.

When a bin is being moved, spots are scored as if it had already gone: bins it was
covering count as visible, so covering them again costs points.

The first layout was found with a whole-drawer optimiser: OR-Tools CP-SAT, packing
hand-designed stacks into the 20×10 floor and minimising usage-weighted distance from the
front plus same-category spread. It isn't in the repo because day-to-day changes are
incremental (`suggest.py`). If a full reshuffle is ever wanted, rebuild it as a separate
tool that writes a new `drawer.json` for review. Never apply its output automatically.

## Codes

- A code is the category letter plus a number: `W` wires, `B` batteries, `U` USB/data/AV,
  `P` 3D printing, `E` electronics and soldering, `N` networking, `M` mains and chargers,
  `T` tools and fixings, `X` misc, `Z` empty spares.
- A new code is one more than the highest number the category has ever used, counting
  `previous_codes`, so an old printed label never matches a different bin. Gaps aren't
  reused.
- `renumber` (`ops.renumber`, or `edit renumber` on the command line) numbers each
  category front to back: by row,
  then column, then level. Bins with no home come last. A bin's old code is added to
  `previous_codes` so printed labels can still be matched up.

## Printing

The print pack is a set of A4 landscape pages (1123 × 794 px at 96 dpi):

1. Drawer map: the top view, with each top bin's name and what's under it
2. Find it, A–Z: names and keywords, each with its code and what to lift first
3. Bin contents: by category, with a description, location and how to reach each bin
4. Level maps 1–4: bins starting on that level drawn solid, taller bins coming up from
   below drawn hatched with a dashed outline

Reference renders are in `docs/reference/print/`. They show the real drawer, so they are kept
locally and git ignores them; a fresh clone doesn't have them. Once the app's print pack
exists, renders of the made-up sample drawer replace them in the repo.
