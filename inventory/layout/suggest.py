"""Suggest good homes for a new bin, or for moving an existing one.

Usage:
    inventory suggest --size 2x2x1 --usage 2 --category U
    inventory suggest --move X4
    inventory suggest --size 4x2x1 --usage 4 --category X --top 3 --json

It reads --file, else the app's drawer file (see inventory.config). It exits 2, saying
why, when it can't suggest anything: the file can't be read or breaks the rules, there is
no such bin, or the bin has others on top of it.

Every suggestion obeys the stacking rules in docs/LAYOUT_RULES.md. A bin being moved is
scored as if it had already gone, and isn't offered the spot it's in. Two kinds of spot
are considered:
  * place:       on the drawer floor or on top of an existing stack
  * slide_under: lift a top bin with the same footprint, put the new bin in its place and
                 put the lifted bin back on top. Good for rarely used bins, because the
                 busier bin stays on top.

Lower scores are better. The score adds up:
  * front    usage weight x distance from the front (busy bins belong at the front)
  * buried   8 x usage weight of any visible bin the new one would cover
  * hidden   8 x the new bin's own usage weight if it would end up underneath something
  * apart    0.6 x distance to the nearest bin in the same category (keep groups together)
  * height   0.1 per level up (break ties towards lower, steadier stacks)
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from typing import cast

from . import derive, model, ops, validate

EMPTY_WEIGHT = 0.2


@dataclass
class Spot:
    kind: str  # "place" or "slide_under"
    col: int  # 1-based, as written in drawer.json
    row: int
    level: int
    rotated: bool
    w: int
    d: int
    score: float
    sits_on: list[str] = field(default_factory=list)
    covers: list[str] = field(default_factory=list)  # visible bins that would be covered
    lifts: str | None = None  # slide_under: the bin that goes back on top
    parts: dict = field(default_factory=dict)

    def where(self) -> str:
        """'cols 9-10, rows 1-2, level 2', with en dashes, and ' (turned 90°)' if so."""
        cols = derive.span("col", self.col, self.col + self.w - 1)
        rows = derive.span("row", self.row, self.row + self.d - 1)
        return f"{cols}, {rows}, level {self.level}" + (" (turned 90°)" if self.rotated else "")

    def how(self, dr: model.Drawer) -> str:
        """What the bin goes on or under there: 'on top of M1 Fuses'."""

        def name(c: str) -> str:
            return f"{c} {dr.bins[c]['name']}"

        if self.kind == "slide_under" and self.lifts:
            lift = self.lifts
            return (
                f"slide it under {name(lift)} "
                f"(lift {lift} out, drop this in, put {lift} back on top)"
            )
        if self.level == 1:
            return "on the drawer floor"
        return "on top of " + ", ".join(name(c) for c in self.sits_on)

    def describe(self, dr: model.Drawer) -> str:
        """One line for a list: 'cols 9-10, rows 1-2, level 2: on top of M1 Fuses;
        covers M1'."""
        covers = f"; covers {', '.join(self.covers)}" if self.covers else ""
        return f"{self.where()}: {self.how(dr)}{covers}"

    def to_dict(self, dr: model.Drawer) -> dict:
        """As `--json` prints it and the API sends it. `reason` is the whole line; `where`
        and `how` are its parts, for showing apart, and `covers` lists what it covers."""
        return {
            "kind": self.kind,
            "placement": {
                "col": self.col,
                "row": self.row,
                "level": self.level,
                "rotated": self.rotated,
            },
            "sits_on": self.sits_on,
            "covers": self.covers,
            "lifts": self.lifts,
            "score": round(self.score, 2),
            "score_parts": {k: round(v, 2) for k, v in self.parts.items()},
            "where": self.where(),
            "how": self.how(dr),
            "reason": self.describe(dr),
        }


def usage_weight(dr: model.Drawer, usage: int | None) -> float:
    """A usage tier's weight in the scores; an empty spare (no usage) weighs EMPTY_WEIGHT."""
    if usage is None or usage not in dr.tiers:
        return EMPTY_WEIGHT
    weight: float = dr.tiers[usage]["weight"]
    return weight


def suggest(
    data: dict,
    size: object = None,
    usage: int | None = None,
    category: str | None = None,
    move: str | None = None,
    top: int | None = 5,
    drawer_id: str | None = None,
) -> list[Spot]:
    """The `top` best spots, best first, or every one when `top` is None: for the bin
    `move`, by its own size, usage and category, or else for a new bin with those given
    (`size` as ops takes it: a triple, a dict or text like "2x2x1").

    The drawer must pass the rules; otherwise ValueError says why. What's asked for is
    checked as a change would be, with ops's errors, which are ValueErrors too: NotFound
    for a bin that doesn't exist, Blocked for one with bins on top of it, and EditError
    for anything else, such as a category the drawer doesn't have.
    """
    bad = [i for i in validate.check(data) if i.level == "error"]
    if bad:
        raise ValueError("Fix the drawer data first:\n" + "\n".join(str(i) for i in bad))
    dr = model.Drawer(data, drawer_id)
    if move is not None:
        b = dr.bins.get(move)
        if b is None:
            raise ops.NotFound(move)
        if move in dr.placed and (rounds := derive.lift_order(dr, move)):
            raise ops.Blocked(f"{move} has bins on top of it: {derive.lift_first(rounds)}.", rounds)
        s, usage, category = b["size"], b.get("usage"), b["category"]
    else:
        if size is None or category is None:
            raise ops.EditError("Give a size and a category, or move with a bin's code.")
        s = cast(dict, ops.clean(data, "size", size))
        category = cast(str, ops.clean(data, "category", category))
        usage = cast("int | None", ops.clean(data, "usage", usage))
    return ranked(dr, (s["width"], s["depth"], s["height"]), usage, category, move)[:top]


def ranked(
    dr: model.Drawer,
    size: tuple[int, int, int],
    usage: int | None,
    category: str | None,
    move: str | None = None,
) -> list[Spot]:
    """Every valid spot, best first, without checking the drawer or what's asked for:
    suggest() does that. The bin `move` is scored as if it had already gone, and isn't
    offered the spot it's in."""
    skip = {move} if move else set()
    occ = dr.occupancy(skip=skip)
    w_new = usage_weight(dr, usage)
    # what you'd see from above with the moving bin gone: bins it covered count again
    top_view = dr.top_view(skip=skip)
    same_cat = [
        p for c, p in dr.placed.items() if c not in skip and dr.bins[c]["category"] == category
    ]
    # where the moving bin is now: its footprint and level, whichever way round it's stored
    now = dr.placed.get(move) if move else None
    here = (now.x, now.y, now.z, now.w, now.d) if now else None

    def wt(c: str) -> float:
        return usage_weight(dr, dr.bins[c].get("usage"))

    def apart(x: int, y: int, w: int, d: int) -> float:
        if not same_cat:
            return 0.0
        cx, cy = x + w / 2, y + d / 2
        return min(abs(cx - (p.x + p.w / 2)) + abs(cy - (p.y + p.d / 2)) for p in same_cat)

    W, D, H = size
    shapes = {(W, D, False)}
    if W != D:
        shapes.add((D, W, True))
    spots: list[Spot] = []

    # 1. Place on the floor or on top of a stack
    for w, d, rot in shapes:
        for x in range(dr.cols - w + 1):
            for y in range(dr.rows - d + 1):
                cells = [(i, j) for i in range(x, x + w) for j in range(y, y + d)]
                # the only possible level is just above the tallest thing under the footprint
                z = 0
                for i, j in cells:
                    for k in range(dr.levels - 1, -1, -1):
                        if (i, j, k) in occ:
                            z = max(z, k + 1)
                            break
                if z + H > dr.levels or (x, y, z, w, d) == here:
                    continue
                if z > 0:
                    rest = validate.support(occ, dr.placed, cells, z)
                    if not rest.ok:
                        continue
                    sits = sorted(rest.under)
                else:
                    sits = []
                covers = sorted({top_view[c] for c in cells if c in top_view})
                parts = {
                    "front": w_new * (y + d / 2),
                    "buried": 8 * sum(wt(c) for c in covers),
                    "hidden": 0.0,
                    "apart": 0.6 * apart(x, y, w, d),
                    "height": 0.1 * z,
                }
                spots.append(
                    Spot(
                        "place",
                        x + 1,
                        y + 1,
                        z + 1,
                        rot,
                        w,
                        d,
                        sum(parts.values()),
                        sits,
                        covers,
                        None,
                        parts,
                    )
                )

    # 2. Slide under a top bin with the same footprint
    for c, p in dr.placed.items():
        if c in skip or any(o not in skip for o in dr.above(c)):
            continue
        for w, d, rot in shapes:
            if (w, d) != (p.w, p.d) or p.z + H + p.h > dr.levels:
                continue
            parts = {
                "front": w_new * (p.y + p.d / 2),
                "buried": 0.0,
                "hidden": 8 * w_new,
                "apart": 0.6 * apart(p.x, p.y, w, d),
                "height": 0.1 * p.z,
            }
            spots.append(
                Spot(
                    "slide_under",
                    p.x + 1,
                    p.y + 1,
                    p.z + 1,
                    rot,
                    w,
                    d,
                    sum(parts.values()),
                    dr.sits_on(c),
                    [],
                    c,
                    parts,
                )
            )

    spots.sort(key=lambda s: (s.score, s.row, s.col, s.level))
    return spots


def main(argv: list[str], drawer: str) -> int:
    """`argv` is the command as typed (argv[0] names it in the help); `drawer` is the
    file to read when --file isn't given."""
    ap = argparse.ArgumentParser(
        prog=argv[0], description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--file", default=drawer, help="drawer.json to read (default: the app's)")
    ap.add_argument("--size", help="width x depth x height in grid units, e.g. 2x2x1")
    ap.add_argument("--usage", type=int, help="1 most used, 2 regular, 3 occasional, 4 rarely")
    ap.add_argument("--category", help="category letter, e.g. U")
    ap.add_argument("--move", help="code of an existing bin to find a new spot for")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv[1:])
    if not a.move and not (a.size and a.category):
        ap.error("give --size and --category, or --move CODE")
    try:
        data = model.load(a.file)
    except model.LoadError as e:
        print(e)
        return 2
    try:
        size = None if a.move else model.parse_size(a.size)
        spots = suggest(data, size, a.usage, a.category, move=a.move, top=a.top)
    except ValueError as e:
        print(e)
        return 2
    dr = model.Drawer(data)
    if a.json:
        print(json.dumps([s.to_dict(dr) for s in spots], indent=2, ensure_ascii=False))
    else:
        if not spots:
            print(
                "No valid spot. The drawer may be full for this size; "
                "try another size or move something."
            )
        for n, s in enumerate(spots, 1):
            print(f"{n}. {s.describe(dr)}  [score {s.score:.1f}]")
    return 0
