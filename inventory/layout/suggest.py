"""Suggest good homes for a new bin, or for moving an existing one.

Usage:
    inventory suggest --size 2x2x1 --usage 2 --category U
    inventory suggest --move X4
    inventory suggest --size 4x2x1 --usage 4 --category X --top 3 --json

It reads --file, else the app's drawer file (see inventory.config).

Every suggestion obeys the stacking rules in docs/LAYOUT_RULES.md. Two kinds of spot are
considered:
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

from . import derive, model, validate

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

    def describe(self, dr: model.Drawer) -> str:
        cols = _span("col", self.col, self.col + self.w - 1)
        rows = _span("row", self.row, self.row + self.d - 1)
        where = f"{cols}, {rows}, level {self.level}" + (" (turned 90°)" if self.rotated else "")

        def name(c: str) -> str:
            return f"{c} {dr.bins[c]['name']}"

        if self.kind == "slide_under" and self.lifts:
            lift = self.lifts
            return (
                f"{where}: slide it under {name(lift)} "
                f"(lift {lift} out, drop this in, put {lift} back on top)"
            )
        base = (
            "on the drawer floor"
            if self.level == 1
            else "on top of " + ", ".join(name(c) for c in self.sits_on)
        )
        cov = f"; covers {', '.join(self.covers)}" if self.covers else ""
        return f"{where}: {base}{cov}"

    def to_dict(self) -> dict:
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
        }


parse_size = model.parse_size


def _span(label: str, a: int, b: int) -> str:
    """('col', 4, 4) -> 'col 4'; ('col', 3, 4) -> 'cols 3-4' (with an en dash)."""
    return f"{label} {a}" if a == b else f"{label}s {a}\u2013{b}"


def usage_weight(dr: model.Drawer, usage: int | None) -> float:
    """A usage tier's weight in the scores; an empty spare (no usage) weighs EMPTY_WEIGHT."""
    if usage is None or usage not in dr.tiers:
        return EMPTY_WEIGHT
    weight: float = dr.tiers[usage]["weight"]
    return weight


def suggest(
    data: dict,
    size: tuple[int, int, int],
    usage: int | None,
    category: str | None,
    move: str | None = None,
    top: int = 5,
    drawer_id: str | None = None,
) -> list[Spot]:
    """The `top` best spots, best first. The drawer must pass the rules, and a bin to move
    must have nothing on top of it; otherwise ValueError says why."""
    bad = [i for i in validate.check(data) if i.level == "error"]
    if bad:
        raise ValueError("Fix the drawer data first:\n" + "\n".join(str(i) for i in bad))
    dr = model.Drawer(data, drawer_id)
    if move and move in dr.placed:
        rounds = derive.lift_order(dr, move)
        if rounds:
            text = derive.reach_text(rounds)
            raise ValueError(f"{move} has bins on top of it: {text[0].lower()}{text[1:]} first.")
    return ranked(dr, size, usage, category, move)[:top]


def ranked(
    dr: model.Drawer,
    size: tuple[int, int, int],
    usage: int | None,
    category: str | None,
    move: str | None = None,
) -> list[Spot]:
    """Every valid spot, best first, without checking the drawer: suggest() does that."""
    skip = {move} if move else set()
    occ = dr.occupancy(skip=skip)
    w_new = usage_weight(dr, usage)
    # what you'd see from above with the moving bin gone: bins it covered count again
    top_view = dr.top_view(skip=skip)
    visible = set(top_view.values())
    same_cat = [
        p for c, p in dr.placed.items() if c not in skip and dr.bins[c]["category"] == category
    ]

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
                if z + H > dr.levels:
                    continue
                if z > 0:
                    under = set()
                    ok = True
                    for i, j in cells:
                        u = occ.get((i, j, z - 1))
                        if u is None:
                            ok = False
                            break
                        under.add(u)
                    if not ok:
                        continue
                    fp = set(cells)
                    for u in under:
                        lb = dr.placed[u]
                        ov = fp & lb.cells()
                        if not (len({i for i, _ in ov}) == lb.w or len({j for _, j in ov}) == lb.d):
                            ok = False
                            break
                    if not ok:
                        continue
                    sits = sorted(under)
                else:
                    sits = []
                covers = sorted({top_view[c] for c in cells if c in top_view})
                parts = {
                    "front": w_new * (y + d / 2),
                    "buried": 8 * sum(wt(c) for c in covers if c in visible),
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


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--file", required=True, help="drawer.json to read")
    ap.add_argument("--size", help="width x depth x height in grid units, e.g. 2x2x1")
    ap.add_argument("--usage", type=int, help="1 most used, 2 regular, 3 occasional, 4 rarely")
    ap.add_argument("--category", help="category letter, e.g. U")
    ap.add_argument("--move", help="code of an existing bin to find a new spot for")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv[1:])
    data = model.load(a.file)
    if a.move:
        b = {x["code"]: x for x in data["bins"]}[a.move]
        s = b["size"]
        size, usage, cat = (s["width"], s["depth"], s["height"]), b.get("usage"), b["category"]
    else:
        if not a.size:
            ap.error("give --size, or --move CODE")
        size, usage, cat = parse_size(a.size), a.usage, a.category
    try:
        spots = suggest(data, size, usage, cat, move=a.move, top=a.top)
    except ValueError as e:
        print(e)
        return 2
    dr = model.Drawer(data)
    if a.json:
        print(json.dumps([s.to_dict() for s in spots], indent=2))
    else:
        if not spots:
            print(
                "No valid spot. The drawer may be full for this size; "
                "try another size or move something."
            )
        for n, s in enumerate(spots, 1):
            print(f"{n}. {s.describe(dr)}  [score {s.score:.1f}]")
    return 0
