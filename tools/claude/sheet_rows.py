"""Build the rows of the claude.ai inventory Sheet from data/drawer.json.

Prints JSON: {"header": [...], "rows": [[...], ...]} in the column order the Sheet uses:
Code | Name | Category | Usage | What's inside | Width | Depth | Height | Map columns |
Map rows | Level (1 = floor) | How to reach it | Sits on | Notes | Previous codes

Text that looks like a range (e.g. 1-3) is prefixed with ' so the Sheet keeps it as text.

Usage:
    python -m tools.claude.sheet_rows [--file data/drawer.json]
    python -m tools.claude.sheet_rows --top-view     # edits that rebuild the "Top view" tab

--top-view prints {"edits": [...], "borders": [...]}: two lists of Sheets applyEdits edits.
"edits" deletes and re-adds the tab, then fills, merges and colours it. "borders" outlines
each bin. Send them as two updates, one after the other.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from inventory.layout import derive, model
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from inventory.layout import derive, model

HEADER = ["Code", "Name", "Category", "Usage", "What's inside", "Width", "Depth", "Height", "Map columns",
          "Map rows", "Level (1 = floor)", "How to reach it", "Sits on", "Notes", "Previous codes"]
USAGE = {1: "1 Most used", 2: "2 Regular", 3: "3 Occasional", 4: "4 Rarely", None: "Empty"}


def rows(data: dict) -> list[list]:
    dr = model.Drawer(data)
    cats = {c["id"]: c["name"] for c in data["categories"]}
    out = []
    for b in sorted(data["bins"], key=model.bin_sort_key(data)):
        c = b["code"]
        s = b["size"]
        if c in dr.placed:
            p = dr.placed[c]
            cols, rws = model.where(p)
            level, reach = p.z + 1, derive.reach_text(derive.lift_order(dr, c))
            sits = ", ".join(dr.sits_on(c)) or "Drawer floor"
            cols, rws = "'" + cols, "'" + rws
        else:
            cols = rws = sits = None
            level, reach = None, "No home yet"
        out.append([c, b["name"], cats[b["category"]], USAGE.get(b.get("usage"), "Empty"), b.get("contents") or None,
                    s["width"], s["depth"], s["height"], cols, rws, level, reach, sits, b.get("notes") or None,
                    ", ".join(b.get("previous_codes") or []) or None])
    return out


def top_view_edits(data: dict) -> dict:
    dr = model.Drawer(data)
    fills = {c["id"]: c["fill"] for c in data["categories"]}
    top = dr.top_view()
    vis = {}
    for code in dr.placed:
        cells = [cell for cell, t in top.items() if t == code]
        if cells:
            xs = [i for i, _ in cells]; ys = [j for _, j in cells]
            vis[code] = (min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1, len(cells) < dr.placed[code].w * dr.placed[code].d)
    col = lambda i: chr(ord("A") + i)
    addr = lambda x, y: f"{col(x + 1)}{dr.rows + 2 - y}"
    def rng(x, y, w, d):
        a, b = addr(x, y + d - 1), addr(x + w - 1, y)
        return a if a == b else f"{a}:{b}"
    sheet = "Top view"
    last_row = dr.rows + 2
    last_col = col(dr.cols)
    ed = [{"kind": "deleteSheet", "sheet": sheet}, {"kind": "addSheet", "name": sheet},
          {"kind": "writeCells", "sheet": sheet, "topLeft": "A1", "rows": [["What you see looking down into the drawer. Front of the drawer is at the bottom (row 1). Codes match the Inventory sheet."]]},
          {"kind": "mergeCells", "sheet": sheet, "ranges": [rng(*v[:4]) for v in vis.values() if v[2] * v[3] > 1]}]
    for code, (x, y, w, d, partial) in vis.items():
        b = dr.bins[code]
        area = w * d
        if partial or area <= 2:
            lab = code
        else:
            lab = f"{code} {b.get('short_name') or b['name'] if area < 6 else b['name']}"
            under = dr.below(code)
            if under:
                lab += "\nunder: " + ", ".join(under)
        ed.append({"kind": "writeCells", "sheet": sheet, "topLeft": addr(x, y + d - 1), "rows": [[lab]]})
    for (i, j) in dr.free_cells():
        ed.append({"kind": "writeCells", "sheet": sheet, "topLeft": addr(i, j), "rows": [["free"]]})
    ed.append({"kind": "writeCells", "sheet": sheet, "topLeft": "A3", "rows": [[f"Row {r}"] for r in range(dr.rows, 0, -1)]})
    ed.append({"kind": "writeCells", "sheet": sheet, "topLeft": f"B{last_row + 1}", "rows": [[str(i) for i in range(1, dr.cols + 1)]]})
    ed.append({"kind": "writeCells", "sheet": sheet, "topLeft": f"B{last_row + 2}", "rows": [["FRONT OF DRAWER"]]})
    by_cat: dict[str, list[str]] = {}
    for code, v in vis.items():
        by_cat.setdefault(dr.bins[code]["category"], []).append(rng(*v[:4]))
    for k, rs in by_cat.items():
        ed.append({"kind": "formatCells", "sheet": sheet, "ranges": rs, "format": {"fillColor": {"kind": "rgb", "hex": fills[k]}}})
    ed += [
        {"kind": "formatCells", "sheet": sheet, "ranges": [f"B3:{last_col}{last_row}"], "format": {"alignment": {"horizontal": "center", "vertical": "center", "wrap": "wrap"}, "font": {"size": 9}}},
        {"kind": "formatCells", "sheet": sheet, "ranges": [f"A3:A{last_row}", f"B{last_row + 1}:{last_col}{last_row + 1}"], "format": {"alignment": {"horizontal": "center", "vertical": "center"}, "font": {"bold": True}}},
        {"kind": "formatCells", "sheet": sheet, "ranges": [f"B{last_row + 2}"], "format": {"font": {"bold": True}}},
        {"kind": "setColumnWidths", "sheet": sheet, "columns": f"B:{last_col}", "widthInPixels": 58},
        {"kind": "setColumnWidths", "sheet": sheet, "columns": "A", "widthInPixels": 56},
        {"kind": "setRowHeights", "sheet": sheet, "rows": f"3:{last_row}", "heightInPixels": 58},
        {"kind": "setSheetSettings", "sheet": sheet, "settings": {"areGridlinesHidden": True}},
    ]
    borders = [{"kind": "setBorders", "sheet": sheet, "range": rng(*v[:4]), "edges": "outer",
                "border": {"kind": "line", "style": "medium", "color": {"kind": "rgb", "hex": "#555555"}}} for v in vis.values()]
    return {"edits": ed, "borders": borders}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(model.default_path()))
    ap.add_argument("--top-view", action="store_true")
    a = ap.parse_args(argv[1:])
    data = model.load(a.file)
    if a.top_view:
        print(json.dumps(top_view_edits(data), ensure_ascii=False))
    else:
        print(json.dumps({"header": HEADER, "rows": rows(data)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
