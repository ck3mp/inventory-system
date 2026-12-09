"""Check drawer.json against the drawer rules.

Usage:
    python -m inventory.layout.validate [path/to/drawer.json]

Without a path it checks DRAWER_FILE, or data/drawer.json in the checkout.

Exits 0 when the layout is valid, 1 when there are errors. Warnings (such as
bins with no home yet) never fail the check.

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

import sys
from dataclasses import dataclass

from . import model


@dataclass
class Issue:
    level: str  # "error" or "warning"
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper():7} {self.code:5} {self.message}"


def check(data: dict) -> list[Issue]:
    issues: list[Issue] = []
    cats = {c["id"] for c in data["categories"]}
    tiers = {t["tier"] for t in data["usage_tiers"]}
    drawers = {d["id"] for d in data["drawers"]}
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
        s = b.get("size") or {}
        if not all(_positive_int(s.get(k)) for k in ("width", "depth", "height")):
            issues.append(
                Issue("error", c, "size needs positive whole-number width, depth and height")
            )
            continue
        if b.get("usage") not in tiers and b.get("category") != "Z":
            issues.append(Issue("error", c, f"usage must be one of {sorted(tiers)}"))
        p = b.get("placement")
        if not p:
            issues.append(Issue("warning", c, "no home yet (placement is null)"))
        elif p.get("drawer", "main") not in drawers:
            issues.append(Issue("error", c, f"unknown drawer {p.get('drawer')!r}"))
    if any(i.level == "error" for i in issues):
        return issues

    for drawer_id in drawers:
        dr = model.Drawer(data, drawer_id)
        issues += check_drawer(dr)
    return issues


def _positive_int(v: object) -> bool:
    return isinstance(v, int) and v > 0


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
