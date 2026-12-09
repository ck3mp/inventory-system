"""Make a change to drawer.json, check it, and only save it if the drawer is still valid.

Usage (from the repo root):
    python -m inventory.layout.edit add --name "USB-C cables" --short "USB-C cables" \\
        --contents "Short USB-C to USB-C cables" --category U --size 2x2x1 --usage 2 \\
        [--keywords "cables,USB-C"] [--at 7,3,3[,r]] [--slide-under T2] [--code U12]
    python -m inventory.layout.edit move X4 --at 10,7,1   # col,row,level[,r]; r = turned 90°
    python -m inventory.layout.edit move X4 --slide-under E5
    python -m inventory.layout.edit unplace X4            # keep the bin, with no home
    python -m inventory.layout.edit delete X4             # the bin no longer exists
    python -m inventory.layout.edit set X1 usage=3 notes="Moved to a smaller bin"
    python -m inventory.layout.edit set X1 category=U     # new code; X1 kept in previous_codes
    python -m inventory.layout.edit renumber              # old codes kept in previous_codes
    add --dry-run to any command to see the result without saving.

It edits --file, else DRAWER_FILE, else data/drawer.json in the checkout.

set changes name, short_name, contents, keywords (comma-separated), compartments, usage,
notes, category or size (e.g. size=2x2x1). Changing the category gives the bin a new code.

--slide-under CODE: the bin takes CODE's place and CODE goes back on top of it, one bin
height higher. CODE must be a top bin with the same footprint.

The changes themselves are in inventory/layout/ops.py, which the app uses too.
"""

from __future__ import annotations

import argparse
import sys

from . import model, ops

TRUE = ("r", "rot", "rotated", "turned", "1", "true", "yes")


def parse_at(text: str, drawer_id: str) -> dict:
    """`10,7,1` or `10,7,1,r` -> a placement in the given drawer."""
    parts = [p.strip() for p in text.split(",")]
    if len(parts) not in (3, 4):
        raise ops.EditError(f"--at needs col,row,level with an optional ,r; got {text!r}.")
    try:
        col, row, level = (int(v) for v in parts[:3])
    except ValueError:
        raise ops.EditError(
            f"--at needs whole numbers for col, row and level; got {text!r}."
        ) from None
    rotated = len(parts) == 4 and parts[3].lower() in TRUE
    return {"drawer": drawer_id, "col": col, "row": row, "level": level, "rotated": rotated}


def parse_value(field: str, value: str) -> object:
    """`set` values arrive as text; turn them into what the field holds."""
    if field in ("usage", "compartments"):
        if value.strip().lower() in ("", "none", "null"):
            return None
        try:
            return int(value)
        except ValueError:
            raise ops.EditError(f"{field} must be a whole number, or none.") from None
    if field == "keywords":
        return [v.strip() for v in value.split(",") if v.strip()]
    return value  # text fields as they are; size text is parsed by ops


def run(a: argparse.Namespace, data: dict) -> ops.Change:
    drawer_id = model.default_drawer_id(data)
    at = parse_at(a.at, drawer_id) if getattr(a, "at", None) else None
    if a.cmd == "add":
        return ops.add_bin(
            data,
            name=a.name,
            category=a.category,
            size=a.size,
            usage=a.usage,
            short_name=a.short,
            contents=a.contents,
            compartments=a.compartments,
            keywords=a.keywords,
            notes=a.notes,
            code=a.code,
            placement=at,
            slide_under=a.slide_under,
        )
    if a.cmd == "move":
        return ops.move_bin(data, a.code, placement=at, slide_under=a.slide_under)
    if a.cmd == "unplace":
        return ops.unplace_bin(data, a.code)
    if a.cmd == "delete":
        return ops.delete_bin(data, a.code)
    if a.cmd == "set":
        changes = {}
        for pair in a.pairs:
            k, sep, v = pair.partition("=")
            if not sep:
                raise ops.EditError(f"set needs field=value pairs; got {pair!r}.")
            changes[k.strip()] = parse_value(k.strip(), v)
        return ops.update_bin(data, a.code, changes)
    assert a.cmd == "renumber"
    return ops.renumber(data)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--file", help="drawer.json to edit (default: DRAWER_FILE, else data/)")
    ap.add_argument("--dry-run", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    a_add = sub.add_parser("add")
    a_add.add_argument("--code")
    a_add.add_argument("--name", required=True)
    a_add.add_argument(
        "--short", help="short label for small boxes on the map (about 15 characters)"
    )
    a_add.add_argument("--contents", default="")
    a_add.add_argument("--category", required=True)
    a_add.add_argument("--size", required=True, help="width x depth x height, e.g. 2x2x1")
    a_add.add_argument("--usage", type=int, required=True)
    a_add.add_argument("--compartments", type=int)
    a_add.add_argument("--keywords", default="")
    a_add.add_argument("--notes", default="")
    g = a_add.add_mutually_exclusive_group()
    g.add_argument("--at")
    g.add_argument("--slide-under")

    a_mv = sub.add_parser("move")
    a_mv.add_argument("code")
    g = a_mv.add_mutually_exclusive_group(required=True)
    g.add_argument("--at")
    g.add_argument("--slide-under")

    a_un = sub.add_parser("unplace")
    a_un.add_argument("code")
    a_del = sub.add_parser("delete")
    a_del.add_argument("code")
    a_set = sub.add_parser("set")
    a_set.add_argument("code")
    a_set.add_argument("pairs", nargs="+", help="field=value")
    sub.add_parser("renumber")

    a = ap.parse_args(argv[1:])
    data = model.load(a.file)
    try:
        change = run(a, data)
    except ops.EditError as e:
        print(f"Not saved. {e}")
        return 1
    for issue in change.warnings:
        print(issue)
    for n, step in enumerate(change.steps, 1):
        print(f"  {n}. {step}")
    if a.dry_run:
        print(f"Dry run, not saved: {change.summary}")
    else:
        model.save(change.data, a.file)
        print(f"Saved: {change.summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
