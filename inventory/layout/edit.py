"""Make a change to drawer.json, check it, and only save it if the drawer is still valid.

Usage (from the repo root):
    python -m inventory.layout.edit add --name "USB-C cables" --short "USB-C cables" \
        --contents "Short USB-C to USB-C cables" --category U --size 2x2x1 --usage 2 \
        [--keywords "cables,USB-C"] [--at 7,3,3[,r]] [--slide-under T2] [--code U12]
    python -m inventory.layout.edit move X4 --at 10,7,1   # col,row,level[,r]; r = turned 90°
    python -m inventory.layout.edit move X4 --slide-under E5
    python -m inventory.layout.edit unplace X4            # keep the bin, with no home
    python -m inventory.layout.edit delete X4             # the bin no longer exists
    python -m inventory.layout.edit set X1 usage=3 notes="Moved to a smaller bin"
    python -m inventory.layout.edit renumber              # old codes kept in previous_codes
    add --dry-run to any command to see the result without saving.

It edits --file, else DRAWER_FILE, else data/drawer.json in the checkout.

--slide-under CODE: the bin takes CODE's place and CODE goes back on top of it, one bin
height higher. CODE must be a top bin with the same footprint.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys

from . import model, validate


def bins_by_code(data: dict) -> dict:
    return {b["code"]: b for b in data["bins"]}


def next_code(data: dict, cat: str) -> str:
    nums = [
        int(b["code"][1:]) for b in data["bins"] if b["code"][0] == cat and b["code"][1:].isdigit()
    ]
    return f"{cat}{max(nums, default=0) + 1}"


def parse_at(text: str) -> dict:
    parts = text.split(",")
    col, row, level = (int(v) for v in parts[:3])
    rotated = len(parts) > 3 and parts[3].strip().lower() in ("r", "rot", "rotated", "1", "true")
    return {"drawer": "main", "col": col, "row": row, "level": level, "rotated": rotated}


def slide_under(data: dict, code: str, target: str) -> None:
    """Put bin `code` where `target` is and lift `target` on top of it."""
    dr = model.Drawer(data)
    if target not in dr.placed:
        raise SystemExit(f"{target} is not in the drawer")
    if dr.above(target):
        raise SystemExit(f"{target} has {', '.join(dr.above(target))} on top; it must be a top bin")
    b = bins_by_code(data)[code]
    t = dr.placed[target]
    s = b["size"]
    if (s["width"], s["depth"]) == (t.w, t.d):
        rotated = False
    elif (s["depth"], s["width"]) == (t.w, t.d):
        rotated = True
    else:
        raise SystemExit(
            f"{code} is {s['width']}x{s['depth']} but {target} covers {t.w}x{t.d}; "
            "footprints must match"
        )
    tp = bins_by_code(data)[target]["placement"]
    b["placement"] = {
        "drawer": tp.get("drawer", "main"),
        "col": tp["col"],
        "row": tp["row"],
        "level": tp["level"],
        "rotated": rotated,
    }
    tp["level"] += s["height"]


def renumber(data: dict) -> dict[str, str]:
    """Number codes front-to-back within each category: by row, then column, then level."""
    order = [c["id"] for c in data["categories"]]
    mapping: dict[str, str] = {}
    for cat in order:
        group = [b for b in data["bins"] if b["category"] == cat]

        def key(b):
            p = b.get("placement")
            return (0, p["row"], p["col"], p["level"]) if p else (1, 0, 0, 0)

        for n, b in enumerate(sorted(group, key=key), 1):
            mapping[b["code"]] = f"{cat}{n}"
    for b in data["bins"]:
        new = mapping[b["code"]]
        if new != b["code"]:
            prev = b.setdefault("previous_codes", [])
            if b["code"] not in prev:
                prev.append(b["code"])
            b["code"] = new
    return {o: n for o, n in mapping.items() if o != n}


def coerce(field: str, value: str) -> int | list[str] | str | None:
    if field in ("usage", "compartments"):
        return None if value.lower() in ("", "none", "null") else int(value)
    if field == "keywords":
        return [v.strip() for v in value.split(",") if v.strip()]
    return value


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
    codes = bins_by_code(data)
    msg = ""

    if a.cmd == "add":
        code = a.code or next_code(data, a.category)
        if code in codes:
            raise SystemExit(f"{code} already exists")
        # Accept the multiplication sign as well as a plain x.
        w, d, h = (int(v) for v in a.size.lower().replace("\u00d7", "x").split("x"))
        b = {
            "code": code,
            "name": a.name,
            "short_name": a.short or a.name[:16],
            "contents": a.contents,
            "category": a.category,
            "usage": a.usage,
            "size": {"width": w, "depth": d, "height": h},
            "compartments": a.compartments,
            "keywords": coerce("keywords", a.keywords),
            "placement": parse_at(a.at) if a.at else None,
            "notes": a.notes,
            "previous_codes": [],
        }
        data["bins"].append(b)
        if a.slide_under:
            slide_under(data, code, a.slide_under)
        msg = f"added {code}"
    elif a.cmd == "move":
        if a.code not in codes:
            raise SystemExit(f"no bin {a.code}")
        dr = model.Drawer(data)
        if a.code in dr.placed and dr.above(a.code):
            raise SystemExit(
                f"{a.code} has {', '.join(dr.above(a.code))} on top of it; move those first"
            )
        if a.at:
            codes[a.code]["placement"] = parse_at(a.at)
        else:
            codes[a.code]["placement"] = None
            slide_under(data, a.code, a.slide_under)
        msg = f"moved {a.code}"
    elif a.cmd in ("unplace", "delete"):
        if a.code not in codes:
            raise SystemExit(f"no bin {a.code}")
        dr = model.Drawer(data)
        if a.code in dr.placed and dr.above(a.code):
            raise SystemExit(
                f"{a.code} has {', '.join(dr.above(a.code))} on top of it; move those first"
            )
        if a.cmd == "unplace":
            codes[a.code]["placement"] = None
        else:
            data["bins"] = [b for b in data["bins"] if b["code"] != a.code]
        msg = f"{a.cmd}d {a.code}"
    elif a.cmd == "set":
        if a.code not in codes:
            raise SystemExit(f"no bin {a.code}")
        for pair in a.pairs:
            k, _, v = pair.partition("=")
            codes[a.code][k] = coerce(k, v)
        msg = f"updated {a.code}"
    elif a.cmd == "renumber":
        changed = renumber(data)
        msg = "renumbered: " + (
            ", ".join(f"{o}->{n}" for o, n in changed.items()) or "nothing changed"
        )

    issues = validate.check(data)
    errors = [i for i in issues if i.level == "error"]
    for i in issues:
        print(i)
    if errors:
        print(f"Not saved: {len(errors)} error(s).")
        return 1
    data["updated"] = dt.date.today().isoformat()
    if a.dry_run:
        print(f"Dry run, not saved: {msg}")
    else:
        model.save(data, a.file)
        print(f"Saved: {msg}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
