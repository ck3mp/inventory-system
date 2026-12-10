"""How well the drawer is laid out, and single moves that would make it better.

Usage:
    inventory improve
    inventory improve --json

It reads --file, else the app's drawer file (see inventory.config). It exits 2, saying
why, when the file can't be read or breaks the rules.

`score(data)` is the drawer's total, the sum of the same parts suggest.py ranks spots by,
for every placed bin. Lower is better:
  * front   usage weight x distance from the front, in rows
  * hidden  8 x usage weight if anything is on top of it
  * apart   0.6 x distance to the nearest other bin in its category
  * height  0.1 per level up

suggest.py's "buried" part, the cost of covering bins that were on top, shows here as
those bins' "hidden".

`improve(data)` takes each bin with nothing on top, tries the best few spots suggest.py
finds for it, and keeps the one that lowers the total the most. A move's gain is exactly
how much the total falls, so applying it always lowers the total. Moves gaining less than
MIN_GAIN aren't worth lifting anything for and are left out. The best move for one bin can
take the spot another bin wants, so after a move the list is worked out again. Bins with
others on top aren't listed: where they could go depends on where those bins go, so they
show up once the bins on top have moved.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass, field

from . import derive, model, ops, suggest, validate

PARTS = ("front", "hidden", "apart", "height")
HIDDEN = 8.0
APART = 0.6
HEIGHT = 0.1
MIN_GAIN = 1.0  # a rarely used bin two rows nearer the front
TRIES = 5  # spots tried per bin, best first by suggest's score


@dataclass
class Score:
    total: float
    parts: dict[str, float]  # each part, summed over the bins
    bins: dict[str, dict[str, float]]  # each bin's parts
    hidden: set[str]  # bins with something on top


@dataclass
class Move:
    code: str
    spot: suggest.Spot
    gain: float  # how much the drawer's total falls
    total: float  # the total afterwards
    parts: dict[str, float]  # how much each part falls; negative if it rises
    why: list[str]  # what gets better, biggest first, e.g. "3 rows nearer the front"
    change: ops.Change = field(repr=False)  # the move, checked: summary and steps

    def to_dict(self, dr: model.Drawer) -> dict:
        return {
            "code": self.code,
            "gain": round(self.gain, 2),
            "total": round(self.total, 2),
            "parts": {k: round(v, 2) for k, v in self.parts.items()},
            "why": self.why,
            "spot": self.spot.to_dict(dr),
            "summary": self.change.summary,
            "steps": self.change.steps,
        }


def to_dict(total: Score, moves: list[Move], dr: model.Drawer) -> dict:
    """improve()'s answer as plain data: what `inventory improve --json` prints and the
    API sends."""
    return {
        "total": round(total.total, 2),
        "parts": {k: round(v, 2) for k, v in total.parts.items()},
        "moves": [m.to_dict(dr) for m in moves],
    }


def score(data: dict, drawer_id: str | None = None) -> Score:
    """The drawer's total and its parts; see the module doc. Lower is better."""
    return _score(model.Drawer(data, drawer_id))


def _score(dr: model.Drawer) -> Score:
    top = dr.top_view()
    hidden = {c for c, p in dr.placed.items() if any(top.get(cell) != c for cell in p.cells())}
    groups: dict[str, list[model.Placed]] = defaultdict(list)
    for c, p in dr.placed.items():
        groups[dr.bins[c]["category"]].append(p)
    bins: dict[str, dict[str, float]] = {}
    for c, p in dr.placed.items():
        w = suggest.usage_weight(dr, dr.bins[c].get("usage"))
        cx, cy = p.x + p.w / 2, p.y + p.d / 2
        others = [o for o in groups[dr.bins[c]["category"]] if o.code != c]
        nearest = min(
            (abs(cx - (o.x + o.w / 2)) + abs(cy - (o.y + o.d / 2)) for o in others), default=0.0
        )
        bins[c] = {
            "front": w * cy,
            "hidden": HIDDEN * w if c in hidden else 0.0,
            "apart": APART * nearest,
            "height": HEIGHT * p.z,
        }
    parts = {k: sum(b[k] for b in bins.values()) for k in PARTS}
    return Score(sum(parts.values()), parts, bins, hidden)


def improve(data: dict, drawer_id: str | None = None) -> tuple[Score, list[Move]]:
    """The drawer's score, and the moves that would lower it most, biggest gain first.
    The drawer must pass the rules; otherwise ValueError says why."""
    bad = [i for i in validate.check(data) if i.level == "error"]
    if bad:
        raise ValueError("Fix the drawer data first:\n" + "\n".join(str(i) for i in bad))
    dr = model.Drawer(data, drawer_id)
    before = _score(dr)
    moves: list[Move] = []
    for code, p in dr.placed.items():
        if derive.lift_order(dr, code):
            continue
        b = dr.bins[code]
        s = b["size"]
        size = (s["width"], s["depth"], s["height"])
        best: tuple[float, suggest.Spot, Score] | None = None
        for spot in suggest.ranked(dr, size, b.get("usage"), b["category"], move=code)[:TRIES]:
            after = _score(model.Drawer(_moved(data, code, spot, s["height"]), dr.id))
            gain = before.total - after.total
            if best is None or gain > best[0]:
                best = (gain, spot, after)
        if best is None or best[0] < MIN_GAIN:
            continue
        gain, spot, after = best
        if spot.kind == "slide_under":
            change = ops.move_bin(data, code, slide_under=spot.lifts)
        else:
            placement = {"col": spot.col, "row": spot.row, "level": spot.level}
            change = ops.move_bin(data, code, placement={**placement, "rotated": spot.rotated})
        parts = {k: before.parts[k] - after.parts[k] for k in PARTS}
        why = _why(dr, code, p, spot, before, after, parts)
        moves.append(Move(code, spot, gain, after.total, parts, why, change))
    moves.sort(key=lambda m: (-m.gain, derive.code_order(data)(m.code)))
    return before, moves


def _moved(data: dict, code: str, spot: suggest.Spot, height: int) -> dict:
    """A shallow copy of the drawer with the bin at the spot: enough to score it."""
    bins = []
    for b in data["bins"]:
        if b["code"] == code:
            placement = {
                **(b["placement"] or {}),
                "col": spot.col,
                "row": spot.row,
                "level": spot.level,
                "rotated": spot.rotated,
            }
            b = {**b, "placement": placement}
        elif spot.kind == "slide_under" and b["code"] == spot.lifts:
            b = {**b, "placement": {**b["placement"], "level": b["placement"]["level"] + height}}
        bins.append(b)
    return {**data, "bins": bins}


def _why(
    dr: model.Drawer,
    code: str,
    p: model.Placed,
    spot: suggest.Spot,
    before: Score,
    after: Score,
    parts: dict[str, float],
) -> list[str]:
    """What gets better, biggest first."""
    reasons: list[tuple[float, str]] = []
    if parts["front"] > 0:
        rows = (p.y + p.d / 2) - (spot.row - 1 + spot.d / 2)
        n = round(rows)
        text = f"{n} row{'s' if n != 1 else ''} nearer the front" if n >= 1 else "nearer the front"
        reasons.append((parts["front"], text))
    if parts["hidden"] > 0:
        uncovered = sorted(before.hidden - after.hidden, key=derive.code_order(dr.data))
        if uncovered:
            reasons.append((parts["hidden"], f"uncovers {derive.and_list(uncovered)}"))
    if parts["apart"] > 0:
        category = dr.categories.get(dr.bins[code]["category"], {}).get("name")
        text = f"closer to the rest of {category}" if category else "closer to its category"
        reasons.append((parts["apart"], text))
    if parts["height"] > 0:
        reasons.append((parts["height"], "a lower stack"))
    return [text for _, text in sorted(reasons, key=lambda r: -r[0])]


def main(argv: list[str], drawer: str) -> int:
    """`argv` is the command as typed (argv[0] names it in the help); `drawer` is the
    file to read when --file isn't given."""
    ap = argparse.ArgumentParser(
        prog=argv[0], description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--file", default=drawer, help="drawer.json to read (default: the app's)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv[1:])
    try:
        data = model.load(a.file)
    except model.LoadError as e:
        print(e)
        return 2
    try:
        total, moves = improve(data)
    except ValueError as e:
        print(e)
        return 2
    dr = model.Drawer(data)
    if a.json:
        print(json.dumps(to_dict(total, moves, dr), indent=2, ensure_ascii=False))
        return 0
    print(f"Drawer total {total.total:.1f} (lower is better)")
    if not moves:
        print("No move would make it better.")
    for n, m in enumerate(moves, 1):
        why = f" ({', '.join(m.why)})" if m.why else ""
        print(f"{n}. {m.code} to {m.spot.describe(dr)}  [-{m.gain:.1f}]{why}")
    return 0
