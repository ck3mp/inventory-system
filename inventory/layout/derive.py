"""Facts worked out from the drawer: what rests on what, what to lift to reach a bin, what
you see from above and what each level holds.

The app's API and the command-line tools both use this module, so "what to lift" is
worked out in one place. The rules themselves are in validate.py.

`derive(data)` returns everything as plain JSON-ready values, with 1-based columns, rows
and levels as in drawer.json:

    {
      "drawer":     {"id", "name", "cols", "rows", "levels"},
      "bins":       {code: facts, ...}  (see bin_facts)
      "levels":     [{"level": 1, "start": [codes], "pass": [{"code", "from"}]}, ...],
      "free_cells": [[col, row], ...]   floor squares with nothing on them,
      "spares_category": "Z"            the category whose bins may have no usage,
      "volume":     {"used", "total"}   in cube units,
      "counts":     {"bins", "placed", "unplaced", "on_top", "buried"},
    }

It works on any document that passes validate.check_shape, including one that breaks the
drawer rules, so the app can still draw a drawer whose file needs fixing.
"""

from __future__ import annotations

from collections.abc import Callable

from . import document, model


def code_order(data: dict) -> Callable[[str], tuple[int, int, str]]:
    """Sort key for codes: category order from the file, then number (W2 before W10)."""
    order = {c["id"]: n for n, c in enumerate(data["categories"])}

    def key(code: str) -> tuple[int, int, str]:
        num = int(code[1:]) if code[1:].isdigit() else 10**6
        return (order.get(code[:1], len(order)), num, code)

    return key


def carries(dr: model.Drawer, code: str) -> list[str]:
    """Bins resting directly on this one."""
    p = dr.placed[code]
    found = [c for c, o in dr.placed.items() if o.z == p.top and o.cells() & p.cells()]
    return sorted(found, key=code_order(dr.data))


def lift_order(dr: model.Drawer, code: str) -> list[list[str]]:
    """What has to come off before this bin can be lifted out, in rounds.

    That is everything resting on the bin, everything resting on those, and so on: not
    only the bins over its own squares. A long bin across this one may carry another bin
    beyond this one's edge, and that has to come off first too.

    The first round has nothing on top of it. Each later round is free once the rounds
    before it are off. Bins in the same round can come off in any order. An empty list
    means the bin is on top.
    """
    need: set[str] = set()
    todo = [code]
    while todo:
        for c in carries(dr, todo.pop()):
            if c not in need:
                need.add(c)
                todo.append(c)
    key = code_order(dr.data)
    rounds: list[list[str]] = []
    left = set(need)
    while left:
        free = sorted((c for c in left if not set(carries(dr, c)) & left), key=key)
        rounds.append(free)
        left -= set(free)
    return rounds


def and_list(codes: list[str]) -> str:
    """`["A2"]` -> "A2"; `["A2", "A3", "A4"]` -> "A2, A3 and A4"."""
    return codes[0] if len(codes) == 1 else ", ".join(codes[:-1]) + " and " + codes[-1]


def span(label: str, a: int, b: int) -> str:
    """`("col", 4, 4)` -> "col 4"; `("col", 3, 4)` -> "cols 3-4", with an en dash."""
    return f"{label} {a}" if a == b else f"{label}s {a}\u2013{b}"


def reach_text(rounds: list[list[str]]) -> str:
    """`[["M4"], ["M3"]]` -> "Lift M4, then M3"; `[]` -> "On top"."""
    if not rounds:
        return "On top"
    return "Lift " + ", then ".join(and_list(r) for r in rounds)


def lift_first(rounds: list[list[str]]) -> str:
    """`[["M4"], ["M3"]]` -> "lift M4, then M3 first", for a sentence saying why a bin
    with others on top can't move yet. `rounds` isn't empty."""
    text = reach_text(rounds)
    return f"{text[0].lower()}{text[1:]} first"


def bin_facts(dr: model.Drawer, code: str, top: dict[tuple[int, int], str]) -> dict:
    """Everything about one bin. `top` is dr.top_view().

    A placed bin has: col, row, level (its front-left corner and base), cols, rows and
    levels as [first, last], width and depth as placed (turned bins swap them), height,
    rotated, sits_on, carries, above (over its squares, lowest first), below (under its
    squares, highest first), lift (rounds, see lift_order), reach (lift as a sentence),
    on_top, visible_cells ([col, row] you can see from above), visible ("all", "part" or
    "none") and headroom (free levels above it, 0 unless nothing is over it).

    A bin with no home has placed false, lift [] and reach "No home yet".
    """
    if code not in dr.placed:
        return {"code": code, "placed": False, "lift": [], "reach": "No home yet"}
    p = dr.placed[code]
    rounds = lift_order(dr, code)
    seen = sorted((i + 1, j + 1) for (i, j), c in top.items() if c == code)
    above = dr.above(code)
    return {
        "code": code,
        "placed": True,
        "col": p.x + 1,
        "row": p.y + 1,
        "level": p.z + 1,
        "cols": [p.x + 1, p.x + p.w],
        "rows": [p.y + 1, p.y + p.d],
        "levels": [p.z + 1, p.z + p.h],
        "width": p.w,
        "depth": p.d,
        "height": p.h,
        "rotated": bool(p.bin["placement"].get("rotated")),
        "sits_on": sorted(dr.sits_on(code), key=code_order(dr.data)),
        "carries": carries(dr, code),
        "above": above,
        "below": dr.below(code),
        "lift": rounds,
        "reach": reach_text(rounds),
        "on_top": not rounds,
        "visible_cells": [list(c) for c in seen],
        "visible": "all" if len(seen) == p.w * p.d else "part" if seen else "none",
        "headroom": 0 if above else dr.levels - p.top,
    }


def level_view(dr: model.Drawer, level: int) -> dict:
    """Bins whose base is on this level, and taller bins passing through it from below."""
    z = level - 1
    key = code_order(dr.data)
    start = sorted((c for c, p in dr.placed.items() if p.z == z), key=key)
    passing = sorted((c for c, p in dr.placed.items() if p.z < z < p.top), key=key)
    return {
        "level": level,
        "start": start,
        "pass": [{"code": c, "from": dr.placed[c].z + 1} for c in passing],
    }


def derive(data: dict, drawer_id: str | None = None) -> dict:
    """All the derived facts for one drawer (the first unless named); see the module doc."""
    dr = model.Drawer(data, drawer_id)
    top = dr.top_view()
    key = code_order(data)
    # this drawer's bins and the ones with no home; bins in another drawer are left out
    codes = sorted((c for c, b in dr.bins.items() if c in dr.placed or not b["placement"]), key=key)
    bins = {c: bin_facts(dr, c, top) for c in codes}
    placed = [f for f in bins.values() if f["placed"]]
    return {
        "drawer": {
            "id": dr.id,
            "name": dr.meta["name"],
            "cols": dr.cols,
            "rows": dr.rows,
            "levels": dr.levels,
        },
        "bins": bins,
        "levels": [level_view(dr, n) for n in range(1, dr.levels + 1)],
        "free_cells": sorted([i + 1, j + 1] for i, j in dr.free_cells()),
        "spares_category": document.SPARES,
        "volume": {"used": dr.volume_used(), "total": dr.cols * dr.rows * dr.levels},
        "counts": {
            "bins": len(codes),
            "placed": len(placed),
            "unplaced": len(codes) - len(placed),
            "on_top": sum(1 for f in placed if f["on_top"]),
            "buried": sum(1 for f in placed if not f["on_top"]),
        },
    }
