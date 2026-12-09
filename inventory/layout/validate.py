"""Check drawer.json against the drawer rules.

Usage:
    python -m inventory.layout.validate [path/to/drawer.json]

Without a path it checks DRAWER_FILE, or data/drawer.json in the checkout.

Exits 0 when the layout is valid, 1 when there are errors. Warnings (such as
bins with no home yet) never fail the check.

First the file's shape is checked against schema/drawer.schema.json (by hand, so this
stays standard-library only): the right fields, of the right types. A file that fails
that is reported without running the rules, so a hand edit gets errors, never a crash.

The rules are written up in docs/LAYOUT_RULES.md. In short:
  1. Every code is unique and every bin has a known category, a size and a usage tier.
  2. A placed bin lies inside the drawer, including its height.
  3. No two bins share a cell.
  4. A raised bin is fully supported: every cell under it is the top of another bin.
  5. A raised bin bridges each bin under it: their overlap runs the full width or the
     full depth of the lower bin, so the upper bin rests on two opposite edges of that
     bin's stacking lip instead of hanging into its hollow middle.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from dataclasses import dataclass

from . import model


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
        if b.get("usage") not in tiers and b.get("category") != "Z":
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


# ---------------------------------------------------------------------------
# shape: the same constraints as schema/drawer.schema.json, without jsonschema
# ---------------------------------------------------------------------------
CODE_RE = re.compile(r"^[A-Z][0-9]+$")
CATEGORY_RE = re.compile(r"^[A-Z]$")
COLOUR_RE = re.compile(r"^#[0-9a-f]{6}$")
DRAWER_ID_RE = re.compile(r"^[a-z0-9-]+$")

Check = Callable[[object], bool]
Fields = dict[str, tuple[bool, Check, str]]


def _int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _positive_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def _not_negative(v: object) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and v >= 0


def _text(v: object) -> bool:
    return isinstance(v, str)


def _matches(pattern: re.Pattern[str]) -> Check:
    return lambda v: isinstance(v, str) and bool(pattern.match(v))


def _text_list(v: object) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _nullable(check: Check) -> Check:
    return lambda v: v is None or check(v)


def _object(fields: Fields) -> Check:
    """An object with exactly these fields (required flag, check, description)."""

    def ok(v: object) -> bool:
        return isinstance(v, dict) and not _field_problems(v, fields)

    return ok


def _field_problems(obj: dict, fields: Fields) -> list[str]:
    out = []
    for name, (required, check, desc) in fields.items():
        if name not in obj:
            if required:
                out.append(f"missing {name}")
        elif not check(obj[name]):
            out.append(f"{name} must be {desc}")
    out += [f"unknown field {k!r}" for k in obj if k not in fields]
    return out


SIZE_FIELDS: Fields = {
    k: (True, _positive_int, "a positive whole number") for k in ("width", "depth", "height")
}
PLACEMENT_FIELDS: Fields = {
    "drawer": (False, _text, "text"),
    "col": (True, _positive_int, "a positive whole number"),
    "row": (True, _positive_int, "a positive whole number"),
    "level": (True, _positive_int, "a positive whole number"),
    "rotated": (True, lambda v: isinstance(v, bool), "true or false"),
}
BIN_FIELDS: Fields = {
    "code": (True, _matches(CODE_RE), "a category letter and a number, like W3"),
    "name": (True, _text, "text"),
    "short_name": (False, _text, "text"),
    "contents": (False, _text, "text"),
    "category": (True, _matches(CATEGORY_RE), "a single capital letter"),
    "usage": (False, _nullable(_int), "a whole number, or null for an empty spare"),
    "size": (True, _object(SIZE_FIELDS), "width, depth and height as positive whole numbers"),
    "compartments": (False, _nullable(_positive_int), "a positive whole number or null"),
    "keywords": (False, _text_list, "a list of text"),
    "placement": (
        True,
        _nullable(_object(PLACEMENT_FIELDS)),
        "null, or col, row and level as positive whole numbers and rotated as true or false",
    ),
    "notes": (False, _text, "text"),
    "previous_codes": (False, _text_list, "a list of text"),
}
GRID_FIELDS: Fields = {
    k: (True, _positive_int, "a positive whole number") for k in ("cols", "rows", "levels")
}
DRAWER_FIELDS: Fields = {
    "id": (True, _matches(DRAWER_ID_RE), "lower-case letters, digits and dashes"),
    "name": (True, _text, "text"),
    "grid": (True, _object(GRID_FIELDS), "cols, rows and levels as positive whole numbers"),
    "notes": (False, _text, "text"),
}
CATEGORY_FIELDS: Fields = {
    "id": (True, _matches(CATEGORY_RE), "a single capital letter"),
    "name": (True, _text, "text"),
    "fill": (True, _matches(COLOUR_RE), "a colour like #a1b2c3"),
    "ink": (False, _matches(COLOUR_RE), "a colour like #a1b2c3"),
}
TIER_FIELDS: Fields = {
    "tier": (True, _positive_int, "a positive whole number"),
    "name": (True, _text, "text"),
    "weight": (True, _not_negative, "a number, 0 or more"),
}
LISTS = {  # top-level list -> (its items' fields, label for issues, at least one item)
    "drawers": (DRAWER_FIELDS, "drawer", True),
    "categories": (CATEGORY_FIELDS, "category", False),
    "usage_tiers": (TIER_FIELDS, "tier", False),
    "bins": (BIN_FIELDS, "bin", False),
}
TOP_FIELDS = {"schema_version", "updated", *LISTS}


def check_shape(data: object) -> list[Issue]:
    """Problems with the document's structure; empty when it matches the schema."""
    if not isinstance(data, dict):
        return [Issue("error", "file", "the file must hold a JSON object")]
    out: list[Issue] = []

    def err(where: str, message: str) -> None:
        out.append(Issue("error", where, message))

    if data.get("schema_version") != 1:
        err("file", "schema_version must be 1")
    if "updated" in data and not isinstance(data["updated"], str):
        err("file", "updated must be a date as text, e.g. 2026-12-09")
    for k in data:
        if k not in TOP_FIELDS:
            err("file", f"unknown field {k!r}")
    for key, (fields, label, need_one) in LISTS.items():
        items = data.get(key)
        if not isinstance(items, list):
            err("file", f"{key} must be a list")
            continue
        if need_one and not items:
            err("file", f"{key} needs at least one {label}")
        for n, item in enumerate(items, 1):
            where = f"{label} {n}"
            if key == "bins" and isinstance(item, dict) and isinstance(item.get("code"), str):
                where = item["code"]
            if not isinstance(item, dict):
                err(where, f"each {label} must be an object")
                continue
            for problem in _field_problems(item, fields):
                err(where, problem)
    return out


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
        under: set[str] = set()
        for i, j in p.cells():
            u = occ.get((i, j, p.z - 1))
            if u is None:
                issues.append(
                    Issue(
                        "error",
                        c,
                        f"not supported at col {i + 1}, row {j + 1} (nothing directly below)",
                    )
                )
                break
            under.add(u)
        for u in sorted(under):
            lb = dr.placed[u]
            ov = p.cells() & lb.cells()
            spans_w = len({i for i, _ in ov}) == lb.w
            spans_d = len({j for _, j in ov}) == lb.d
            if not (spans_w or spans_d):
                issues.append(
                    Issue(
                        "error",
                        c,
                        f"sits on part of {u} without spanning it edge to edge, "
                        f"so it could tip into {u}",
                    )
                )
    return issues


def main(argv: list[str]) -> int:
    data = model.load(argv[1] if len(argv) > 1 else None)
    issues = check(data)
    for i in issues:
        print(i)
    errors = [i for i in issues if i.level == "error"]
    dr = model.Drawer(data)
    total = dr.cols * dr.rows * dr.levels
    print(
        f"{len(data['bins'])} bins, {len(dr.placed)} placed, {len(dr.unplaced)} without a home; "
        f"{dr.volume_used()}/{total} cube units used; "
        f"{len(errors)} errors, {len(issues) - len(errors)} warnings"
    )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
