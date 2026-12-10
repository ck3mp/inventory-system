"""Check drawer.json against the drawer rules.

Usage:
    inventory validate [path/to/drawer.json]
    inventory validate --file path/to/drawer.json

Without a path it checks the app's drawer file (see inventory.config). Exits 0 when the
layout is valid, 1 when there are errors or the file can't be read. Warnings (such as
bins with no home yet) never fail the check.

First the file's shape is checked against the document models in document.py: the right
fields, of the right types. A file that fails that is reported without running the
rules, so a badly edited file gets errors, never a crash.

The rules are written up in docs/LAYOUT_RULES.md. In short:
  1. Every code is unique and every bin has a known category, a size and a usage tier
     (only empty spares, category Z, may have no usage).
  2. A placed bin lies inside the drawer, including its height.
  3. No two bins share a cell.
  4. A raised bin is fully supported: every cell under it is the top of another bin.
  5. A raised bin bridges each bin under it: their overlap runs the full width or the
     full depth of the lower bin, so the upper bin rests on two opposite edges of that
     bin's stacking lip instead of hanging into its hollow middle.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from . import document, model


@dataclass
class Issue:
    level: str  # "error" or "warning"
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper():7} {self.code:5} {self.message}"


def check(data: object) -> list[Issue]:
    """Every problem with the document: its shape first, then the drawer rules."""
    issues = check_shape(data)
    if issues:
        return issues
    assert isinstance(data, dict)
    return check_rules(data)


def check_rules(data: dict) -> list[Issue]:
    """The drawer rules, for a document that has passed check_shape."""
    issues: list[Issue] = []
    cats = {c["id"] for c in data["categories"]}
    tiers = {t["tier"] for t in data["usage_tiers"]}
    drawers = {d["id"] for d in data["drawers"]}
    first = model.default_drawer_id(data)
    seen: set[str] = set()
    for b in data["bins"]:
        c = b.get("code", "?")
        if c in seen:
            issues.append(Issue("error", c, "duplicate code"))
        seen.add(c)
        if b.get("category") not in cats:
            issues.append(Issue("error", c, f"unknown category {b.get('category')!r}"))
        if not c.startswith(str(b.get("category", ""))):
            issues.append(
                Issue(
                    "warning",
                    c,
                    f"code does not start with its category letter {b.get('category')!r}",
                )
            )
        usage = b.get("usage")
        if usage is None:
            if b.get("category") != document.SPARES:
                message = (
                    f"needs a usage, one of {sorted(tiers)}: "
                    f"only empty spares (category {document.SPARES}) have none"
                )
                issues.append(Issue("error", c, message))
        elif usage not in tiers:
            issues.append(Issue("error", c, f"usage must be one of {sorted(tiers)}"))
        p = b.get("placement")
        if not p:
            issues.append(Issue("warning", c, "no home yet (placement is null)"))
        elif p.get("drawer", first) not in drawers:
            issues.append(Issue("error", c, f"unknown drawer {p.get('drawer')!r}"))
    if any(i.level == "error" for i in issues):
        return issues

    for drawer_id in drawers:
        dr = model.Drawer(data, drawer_id)
        issues += check_drawer(dr)
    return issues


# ---- shape: checked with the document models -------------------------------------------


def check_shape(data: object) -> list[Issue]:
    """Problems with the document's structure; empty when it matches the models."""
    if not isinstance(data, dict):
        return [Issue("error", "file", "the file must hold a JSON object")]
    try:
        document.Document.model_validate(data)
    except ValidationError as e:
        out: list[Issue] = []
        for error in e.errors():
            issue = Issue("error", *_describe(data, error["type"], error["loc"]))
            if issue not in out:
                out.append(issue)
        return out
    return []


def _describe(data: dict, kind: str, loc: tuple[Any, ...]) -> tuple[str, str]:
    """Where a problem is (a bin's code, "drawer 1" or "file") and what it is. A problem
    inside a field (a bin's size, say) is reported as that field not being what it
    should, so the message says what's expected."""
    field = loc[0]
    if len(loc) == 1:
        if kind == "missing":
            return "file", f"missing {field}"
        if kind == "extra_forbidden":
            return "file", f"unknown field {field!r}"
        if kind == "too_short":
            return "file", f"{field} needs at least one {document.LISTS[field][1]}"
        return "file", f"{field} must be {document.expect(document.Document, field)}"
    item_model, label = document.LISTS[field]
    n = loc[1]
    item = data[field][n]
    where = f"{label} {n + 1}"
    if field == "bins" and isinstance(item, dict) and isinstance(item.get("code"), str):
        where = item["code"]
    if len(loc) == 2:
        return where, f"each {label} must be an object"
    name = loc[2]
    if len(loc) == 3 and kind == "missing":
        return where, f"missing {name}"
    if len(loc) == 3 and kind == "extra_forbidden":
        return where, f"unknown field {name!r}"
    return where, f"{name} must be {document.expect(item_model, name)}"


def check_drawer(dr: model.Drawer) -> list[Issue]:
    issues: list[Issue] = []
    occ: dict[tuple[int, int, int], str] = {}
    for c, p in dr.placed.items():
        if (
            p.x < 0
            or p.y < 0
            or p.z < 0
            or p.x + p.w > dr.cols
            or p.y + p.d > dr.rows
            or p.z + p.h > dr.levels
        ):
            issues.append(
                Issue("error", c, f"outside the drawer ({dr.cols} x {dr.rows} x {dr.levels})")
            )
            continue
        for v in p.voxels():
            if v in occ:
                issues.append(
                    Issue(
                        "error",
                        c,
                        f"overlaps {occ[v]} at col {v[0] + 1}, row {v[1] + 1}, level {v[2] + 1}",
                    )
                )
                break
            occ[v] = c
    if any(i.level == "error" for i in issues):
        return issues
    for c, p in dr.placed.items():
        if p.z == 0:
            continue
        rest = support(occ, dr.placed, p.cells(), p.z)
        if rest.gap:
            i, j = rest.gap
            issues.append(
                Issue(
                    "error",
                    c,
                    f"not supported at col {i + 1}, row {j + 1} (nothing directly below)",
                )
            )
        for u in rest.tips:
            issues.append(
                Issue(
                    "error",
                    c,
                    f"sits on part of {u} without spanning it edge to edge, "
                    f"so it could tip into {u}",
                )
            )
    return issues


@dataclass
class Support:
    """What a footprint with its base above the floor rests on (rules 4 and 5)."""

    under: set[str]  # the bins directly below it
    gap: tuple[int, int] | None  # a cell with nothing directly below, if there is one
    tips: list[str]  # bins it rests on part of without spanning them, so it could tip in

    @property
    def ok(self) -> bool:
        return self.gap is None and not self.tips


def support(
    occ: dict[tuple[int, int, int], str],
    placed: dict[str, model.Placed],
    cells: Iterable[tuple[int, int]],
    z: int,
) -> Support:
    """What the footprint `cells`, with its base at level index `z` (above the floor),
    rests on. `occ` says which bin fills each cell at each level. The validator and the
    suggestions both use this, so a spot is offered exactly when it would pass.

    Cells are looked at in the order given, and only up to the first gap."""
    cells = list(cells)
    under: set[str] = set()
    gap = None
    for i, j in cells:
        u = occ.get((i, j, z - 1))
        if u is None:
            gap = (i, j)
            break
        under.add(u)
    footprint = set(cells)
    tips = []
    for u in sorted(under):
        lower = placed[u]
        overlap = footprint & lower.cells()
        spans_width = len({i for i, _ in overlap}) == lower.w
        spans_depth = len({j for _, j in overlap}) == lower.d
        if not (spans_width or spans_depth):
            tips.append(u)
    return Support(under, gap, tips)


def main(argv: list[str], drawer: str) -> int:
    """`argv` is the command as typed (argv[0] names it in the help); `drawer` is the
    file to check when none is given."""
    ap = argparse.ArgumentParser(
        prog=argv[0], description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("path", nargs="?", help="drawer.json to check (default: the app's)")
    ap.add_argument("--file", help="the same, as the other tools take it")
    a = ap.parse_args(argv[1:])
    if a.path and a.file:
        ap.error("give the drawer file once: FILE or --file FILE")
    try:
        data = model.load(a.path or a.file or drawer)
    except model.LoadError as e:
        print(e)
        return 1
    shape = check_shape(data)
    issues = shape or check_rules(data)
    for i in issues:
        print(i)
    errors = [i for i in issues if i.level == "error"]
    if shape:
        print(f"{len(errors)} errors: the drawer rules are checked once the file's shape is right")
        return 1
    dr = model.Drawer(data)
    total = dr.cols * dr.rows * dr.levels
    print(
        f"{len(data['bins'])} bins, {len(dr.placed)} placed, {len(dr.unplaced)} without a home; "
        f"{dr.volume_used()}/{total} cube units used; "
        f"{len(errors)} errors, {len(issues) - len(errors)} warnings"
    )
    return 1 if errors else 0
