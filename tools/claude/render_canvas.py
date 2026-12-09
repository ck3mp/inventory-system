"""Render the printable drawer pages for the claude.ai Design canvas (map, A-Z, contents, levels 1-4).

This is a helper for refreshing the print pack from a Claude chat while the web app is being
built. It writes Design-canvas artboards (.dc.html) into OUT/project/. The web app should
produce its own print views; use these pages as the visual reference.

Usage:
    python -m tools.claude.render_canvas OUT_DIR [--file data/drawer.json]
"""
import argparse, html, json, math, os, sys
from pathlib import Path

try:
    from inventory.layout import derive, model
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from inventory.layout import derive, model

ap = argparse.ArgumentParser()
ap.add_argument("out_dir")
ap.add_argument("--file", default=str(model.default_path()))
ap.add_argument("--plain", action="store_true", help="also write plain .html copies that open in any browser")
ARGS = ap.parse_args()
DATA = model.load(ARGS.file)
DR = model.Drawer(DATA)
COLS, ROWS, LEVELS = DR.cols, DR.rows, DR.levels  # never assume 20 x 10 x 4
ORDER = "".join(c["id"] for c in DATA["categories"])
CATEGORY = {c["id"]: c["name"] for c in DATA["categories"]}
FILL = {c["id"]: c["fill"] for c in DATA["categories"]}
L2 = {}
for c, p in DR.placed.items():
    b = p.bin
    L2[c] = dict(x=p.x, y=p.y, z=p.z, w=p.w, d=p.d, h=p.h, cat=b["category"], title=b["name"],
                 detail=b.get("contents") or b["name"], short=b.get("short_name") or b["name"],
                 tier=b.get("usage") or 0, above=DR.above(c), below=DR.below(c))

def sortkey(c):
    return (ORDER.index(c[0]), int(c[1:]) if c[1:].isdigit() else 0)

span = model.span

def where(b):
    return span(b["x"] + 1, b["x"] + b["w"]), span(b["y"] + 1, b["y"] + b["d"])

def visible():
    top = DR.top_view()
    vis = {}
    for c, b in L2.items():
        cs = [cell for cell, t in top.items() if t == c]
        if not cs:
            continue
        xs = [i for i, _ in cs]; ys = [j for _, j in cs]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        vis[c] = dict(x=x0, y=y0, w=x1 - x0 + 1, d=y1 - y0 + 1, partial=len(cs) < b["w"] * b["d"])
    return vis, DR.free_cells()

esc = html.escape
U = 50
ROOT = ARGS.out_dir
# the bin(s) you have to lift first: the first round of derive.lift_order
TOPOF = {c: (" + ".join(r[0]) if (r := derive.lift_order(DR, c)) else None) for c in L2}

HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{title}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&amp;display=swap" rel="stylesheet">
<style>
body{{margin:0;background:#ffffff}}
a{{color:#444}}a:hover{{color:#111}}
</style>
</helmet>
"""
TAIL = """</x-dc>
<script type="text/x-dc" data-dc-script data-props='{"$preview":{"width":1123,"height":794}}'>
class Component extends DCLogic {
renderVals() {
return {};
}
}
</script>
</body>
</html>
"""
ROOT_STYLE = ("width: 1123px; height: 794px; box-sizing: border-box; padding: 34px 40px 30px; background: #ffffff; "
              "font-family: Inter, system-ui, sans-serif; color: #1a1a1a; display: flex; flex-direction: column; gap: 12px")

def header(title, sub, right):
    return (f'<div style="display: flex; justify-content: space-between; align-items: flex-end; gap: 24px">'
            f'<div><h1 style="margin: 0; font-size: 28px; line-height: 32px; font-weight: 800; letter-spacing: -0.02em">{title}</h1>'
            f'<p style="margin: 4px 0 0; font-size: 13px; line-height: 17px; color: #3d3d3d">{sub}</p></div>{right}</div>')

def right_note(t):
    return f'<p style="margin: 0; font-size: 12px; line-height: 16px; color: #5c5c5c; text-align: right">{t}</p>'

ROW_LABELS = "".join(f'<div style="height: {U}px; display: flex; align-items: center; justify-content: flex-end; font-size: 12px; color: #5c5c5c">{r}</div>' for r in range(ROWS, 0, -1))
COL_LABELS = "".join(f'<div style="width: {U}px; text-align: center; font-size: 12px; color: #5c5c5c">{i}</div>' for i in range(1, COLS + 1))
LEGEND_ITEMS = [("W", "Wires"), ("B", "Batteries"), ("U", "USB, data & AV"), ("P", "3D printing"),
                ("E", "Electronics & soldering"), ("N", "Networking"), ("M", "Mains & chargers"),
                ("T", "Tools & fixings"), ("X", "Misc")]
LEGEND = ('<div style="display: flex; flex-wrap: wrap; gap: 8px 18px; justify-content: center">' + "".join(
    f'<div style="display: flex; align-items: center; gap: 6px; font-size: 12px">'
    f'<div style="width: 16px; height: 16px; border-radius: 4px; background: {FILL[k]}; border: 1.5px solid #2b2b2b"></div>'
    f'<span><b style="font-weight: 700">{k}</b> {esc(t)}</span></div>' for k, t in LEGEND_ITEMS) + '</div>')

def map_block(boxes):
    return (f'<div style="display: flex; gap: 6px; align-self: center">'
            f'<div style="width: 18px; display: flex; flex-direction: column">{ROW_LABELS}</div>'
            f'<div style="display: flex; flex-direction: column; gap: 4px">'
            f'<div style="position: relative; width: {COLS*U}px; height: {ROWS*U}px; border: 2px solid #1a1a1a; border-radius: 4px; '
            f'box-sizing: content-box; background-color: #fafafa; background-image: linear-gradient(#e3e3e3 1px, transparent 1px), '
            f'linear-gradient(90deg, #e3e3e3 1px, transparent 1px); background-size: {U}px {U}px">\n' + "\n".join(boxes) +
            f'\n</div><div style="display: flex; padding-left: 2px">{COL_LABELS}</div>'
            f'<div style="text-align: center; font-size: 12px; font-weight: 700; letter-spacing: 0.18em; color: #1a1a1a">▲ FRONT OF DRAWER ▲</div>'
            f'</div></div>')

def lines(text, width, px):
    per = max(1, int(width / (px * 0.56)))
    return max(1, math.ceil(len(text) / per))

def box(x, y, w, d, inner, fill, dashed=False, hatch=False):
    left, top = x * U + 2, (ROWS - y - d) * U + 2
    bg = (f"background-color: #ffffff; background-image: repeating-linear-gradient(135deg, {fill} 0px, {fill} 6px, #ffffff 6px, #ffffff 11px)"
          if hatch else f"background: {fill}")
    return (f'<div style="position: absolute; left: {left}px; top: {top}px; width: {w*U-4}px; height: {d*U-4}px; box-sizing: border-box; '
            f'{bg}; border: 1.5px {"dashed" if dashed else "solid"} #2b2b2b; border-radius: 6px; padding: 4px 5px; overflow: hidden; color: #1a1a1a">{inner}</div>')

def free_box(i, j):
    return (f'<div style="position: absolute; left: {i*U+2}px; top: {(ROWS-1-j)*U+2}px; width: {U-4}px; height: {U-4}px; box-sizing: border-box; '
            f'border: 1.5px dashed #8a8a8a; border-radius: 6px; display: flex; align-items: center; justify-content: center; font-size: 12px; color: #5c5c5c">free</div>')

def label(c, w, d, under=None):
    """Code, name, and as much description as fits."""
    b = L2[c]
    W, H = w * U - 14, d * U - 14
    if w * d == 1:
        return f'<div style="font-size: 14px; font-weight: 700">{c}</div>'
    if w == 1 or d == 1:
        return (f'<div style="font-size: 14px; font-weight: 700">{c}</div>'
                f'<div style="font-size: 12px; line-height: 14px">{esc(b["short"])}</div>')
    if w >= 3:
        name = b["title"]
        parts = [f'<div style="font-size: 14px; line-height: 17px"><b style="font-weight: 700; font-size: 15px">{c}</b> {esc(name)}</div>']
        used = 17 * lines(f"{c} {name}", W, 14)
    else:
        name = b["short"]
        parts = [f'<div style="font-size: 15px; font-weight: 700; line-height: 17px">{c}</div>',
                 f'<div style="font-size: 12px; line-height: 14px">{esc(name)}</div>']
        used = 17 + 14 * lines(name, W, 12)
    ul = ""
    if under:
        if w * d >= 6:
            sep = " · " if d <= 2 else "<br>"
            names = [f'<b style="font-weight: 600">{o}</b> {esc("spare" if o.startswith("Z") else L2[o]["short"])}' for o in under]
            plain = " · ".join(f"{o} {L2[o]['short']}" for o in under)
            ul_h = (15 * lines("under: " + plain, W, 12)) if d <= 2 else 15 * (1 + len(under))
        else:
            sep = " · "
            names = [f'<b style="font-weight: 600">{o}</b>' for o in under]
            ul_h = 15 * lines("under: " + " · ".join(under), W, 12)
        lead = '<span style="color: #5c5c5c">under:</span>' + (" " if sep == " · " else "<br>")
        ul = f'<div style="font-size: 12px; line-height: 15px; color: #3d3d3d; margin-top: 3px">{lead}{sep.join(names)}</div>'
        used_ul = ul_h + 3
    else:
        used_ul = 0
    det = b["detail"]
    det_h = 14 * lines(det, W, 12) + 2
    if w >= 2 and det.lower() != b["title"].lower() and used + det_h + used_ul <= H:
        parts.append(f'<div style="font-size: 12px; line-height: 14px; color: #3d3d3d; margin-top: 2px">{esc(det)}</div>')
    return "".join(parts) + ul

# ---------------- main map ----------------
vis, free = visible()
boxes = []
for c, v in vis.items():
    b = L2[c]
    if v["partial"]:
        inner = (f'<div style="font-size: 14px; font-weight: 700">{c}</div>'
                 f'<div style="font-size: 12px; line-height: 14px; color: #3d3d3d">{esc(b["short"].lower())} (half under {TOPOF[c]})</div>')
    else:
        inner = label(c, v["w"], v["d"], under=b["below"])
    boxes.append(box(v["x"], v["y"], v["w"], v["d"], inner, FILL[c[0]]))
boxes += [free_box(i, j) for (i, j) in free]
main = HEAD.format(title="Drawer map") + f'<div style="{ROOT_STYLE}">' + header(
    "Drawer map",
    'Looking down into the drawer. Each box is the bin on top; <b style="font-weight: 600">under</b> lists what is stacked beneath it, top first.',
    right_note(f"Gridfinity · {COLS} × {ROWS} grid · {LEVELS} units high<br>Bin contents, A–Z and layer maps follow")) + map_block(boxes) + LEGEND + "</div>\n" + TAIL

# ---------------- A-Z ----------------
# A-Z entries: every bin name plus its keywords; bins with the same name share a line
_idx = {}
for c in sorted(L2, key=sortkey):
    b = DR.bins[c]
    names = ["Empty spare bins" if c.startswith("Z") else b["name"]] + list(b.get("keywords") or [])
    for n in names:
        _idx.setdefault(n, []).append(c)
INDEX = sorted(_idx.items(), key=lambda t: t[0].lower())

_seen = []
for c in sorted(L2, key=sortkey):
    if L2[c]["tier"] == 1 and L2[c]["short"] not in _seen:
        _seen.append(L2[c]["short"])
MOST_USED = ", ".join(_seen)
_notes = [f"{c} {DR.bins[c]['short_name']}: {DR.bins[c]['notes'].rstrip('.')}" for c in sorted(L2, key=sortkey) if DR.bins[c].get("notes")]
NOTES_HTML = ('<p style="margin: 0; flex: 1"><b style="font-weight: 600">Notes:</b> ' + esc("; ".join(_notes)) + '.</p>') if _notes else ""

def code_text(codes):
    return f"{codes[0]}–{codes[-1]}" if len(codes) > 3 else " · ".join(codes)

def under_text(codes):
    if len(codes) > 3:
        return "under other bins"
    tops = []
    for c in codes:
        t = TOPOF[c]
        if t and t not in tops:
            tops.append(t)
    return ("under " + " / ".join(tops)) if tops else ""

entries = []
for name, codes in INDEX:
    entries.append(
        f'<div style="display: flex; align-items: center; gap: 8px; height: 22px; border-bottom: 1px solid #e3e3e3">'
        f'<div style="min-width: 46px; padding: 1px 5px; box-sizing: border-box; border-radius: 4px; background: {FILL[codes[0][0]]}; border: 1px solid #2b2b2b; font-size: 12px; font-weight: 700; text-align: center; white-space: nowrap">{code_text(codes)}</div>'
        f'<div style="flex: 1; font-size: 12.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{esc(name)}</div>'
        f'<div style="font-size: 12px; color: #5c5c5c; white-space: nowrap">{esc(under_text(codes))}</div></div>')
per = -(-len(entries) // 3)
cols = "".join('<div style="display: flex; flex-direction: column">' + "".join(entries[k*per:(k+1)*per]) + "</div>" for k in range(3))
key = HEAD.format(title="Find it A to Z") + f'<div style="{ROOT_STYLE}; gap: 16px">' + header(
    "Find it, A–Z", 'Look up the code, then find it on the map. <b style="font-weight: 600">under</b> means lift that bin first.',
    right_note(f"Map: columns 1–{COLS} left to right,<br>rows 1–{ROWS} from the front")) + \
    f'<div style="display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); column-gap: 28px">{cols}</div>' + \
    ('<div style="margin-top: auto; display: flex; gap: 28px; font-size: 12px; line-height: 16px; color: #3d3d3d">'
     '<p style="margin: 0; flex: 1"><b style="font-weight: 600">Most used, front and on top:</b> ' + esc(MOST_USED) + '.</p>'
     '' + NOTES_HTML + '</div>') + \
    "</div>\n" + TAIL

# ---------------- contents (descriptive key) ----------------
def reach_badge(c):
    t = TOPOF[c]
    if not t:
        return '<span style="font-size: 12px; font-weight: 600; color: #1a1a1a; border: 1px solid #2b2b2b; border-radius: 4px; padding: 0 5px">on top</span>'
    return f'<span style="font-size: 12px; color: #3d3d3d">under <b style="font-weight: 700">{t}</b></span>'

def entry(c):
    b = L2[c]
    cs, rs = where(b)
    return (f'<div style="display: flex; gap: 8px; padding: 1px 0; border-bottom: 1px solid #e3e3e3">'
            f'<div style="width: 40px; flex: none; height: 20px; margin-top: 4px; box-sizing: border-box; border-radius: 4px; background: {FILL[c[0]]}; border: 1px solid #2b2b2b; font-size: 12px; font-weight: 700; display: flex; align-items: center; justify-content: center">{c}</div>'
            f'<div style="flex: 1; min-width: 0">'
            f'<div style="display: flex; align-items: baseline; gap: 8px">'
            f'<div style="flex: 1; min-width: 0; font-size: 12.5px; line-height: 15px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis">{esc(b["title"])}</div>'
            f'<div style="font-size: 12px; line-height: 15px; color: #5c5c5c; white-space: nowrap">cols {cs.replace("-", "–")} · rows {rs.replace("-", "–")}</div>'
            f'<div style="width: 86px; text-align: right; white-space: nowrap">{reach_badge(c)}</div></div>'
            f'<div style="font-size: 12px; line-height: 13px; color: #3d3d3d">{esc(b["detail"])}</div>'
            f'</div></div>')

def spares_entry():
    zs = sorted([c for c in L2 if c.startswith("Z")], key=sortkey)
    det = " · ".join(f"{z} under {TOPOF[z]}" for z in zs)
    return (f'<div style="display: flex; gap: 8px; padding: 1px 0; border-bottom: 1px solid #e3e3e3">'
            f'<div style="width: 40px; flex: none; height: 20px; margin-top: 4px; box-sizing: border-box; border-radius: 4px; background: {FILL["Z"]}; border: 1px solid #2b2b2b; font-size: 12px; font-weight: 700; display: flex; align-items: center; justify-content: center">Z</div>'
            f'<div style="flex: 1; min-width: 0"><div style="font-size: 12.5px; line-height: 15px; font-weight: 600">Empty spare bins, parked at the bottom of stacks</div>'
            f'<div style="font-size: 12px; line-height: 14px; color: #3d3d3d">{esc(det)}</div></div></div>')

def section(cat):
    codes = sorted([c for c in L2 if c[0] == cat], key=sortkey)
    body = spares_entry() if cat == "Z" else "".join(entry(c) for c in codes)
    return (f'<div style="display: flex; flex-direction: column">'
            f'<div style="display: flex; align-items: center; gap: 8px; margin: 8px 0 2px">'
            f'<div style="width: 12px; height: 12px; border-radius: 3px; background: {FILL[cat]}; border: 1.5px solid #2b2b2b"></div>'
            f'<div style="font-size: 13px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase">{esc(CATEGORY[cat])}</div></div>'
            f'{body}</div>')

# free space above the top bins (room to grow)
def headroom():
    out = []
    for c, v in vis.items():
        b = L2[c]
        top = b["z"] + b["h"]
        if v["partial"] or top >= LEVELS or v["w"] < 2 or v["d"] < 2:
            continue
        cs, rs = span(v["x"] + 1, v["x"] + v["w"]), span(v["y"] + 1, v["y"] + v["d"])
        out.append((LEVELS - top, v["w"] * v["d"], c, cs, rs))
    out.sort(key=lambda t: (-t[0] * t[1]))
    return out
ROOM = headroom()
room_txt = "; ".join(f"{h} unit{'s' if h > 1 else ''} above {c} {L2[c]['short']} (cols {cs.replace('-', '–')}, rows {rs.replace('-', '–')})" for h, a, c, cs, rs in ROOM[:5])

ROW_H, HEAD_H, COL_CAP, FOOT_H = 36, 32, 630, 64

def block_height(cat):
    codes = [c for c in L2 if c[0] == cat]
    if cat == "Z":
        return HEAD_H + ROW_H + 15
    extra = sum(15 * (math.ceil(len(L2[c]["detail"]) / 66) - 1) for c in codes)
    return HEAD_H + ROW_H * len(codes) + extra

def paginate():
    """Fill two columns per page with whole categories, keeping room for the footer on the last page."""
    cats = [c for c in ORDER if any(k[0] == c for k in L2)]
    pages, cols, cur, used = [], [], [], 0
    for cat in cats:
        h = block_height(cat)
        if cur and used + h > COL_CAP:
            cols.append(cur); cur, used = [], 0
        cur.append(cat); used += h
    cols.append(cur)
    # footer goes under the last column; move its last category on if it no longer fits
    last_h = sum(block_height(c) for c in cols[-1])
    if last_h + FOOT_H > COL_CAP and len(cols[-1]) > 1:
        cols.append([cols[-1].pop()])
    for k in range(0, len(cols), 2):
        pages.append((cols[k], cols[k + 1] if k + 1 < len(cols) else []))
    return pages

def contents_page(n, total, colA, colB, foot=""):
    sub = f'What each bin holds, by category. Columns 1–{COLS} from the left, rows 1–{ROWS} from the front.'
    return HEAD.format(title=f"Bin contents {n} of {total}") + f'<div style="{ROOT_STYLE}; gap: 8px">' + header(
        f"Bin contents ({n} of {total})", sub, right_note("<b style=\"font-weight: 600\">under X</b> = lift bin X first<br>Same codes and colours as the maps")) + \
        f'<div style="display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 32px; align-items: start">' \
        f'<div>{"".join(section(c) for c in colA)}</div><div>{"".join(section(c) for c in colB)}{foot}</div></div></div>\n' + TAIL

free_txt = ", ".join(f"col {i+1} row {j+1}" for (i, j) in DR.free_cells())
FOOT = (f'<div style="margin-top: 14px; font-size: 12px; line-height: 16px; color: #3d3d3d; border-top: 1.5px solid #1a1a1a; padding-top: 8px">'
        f'<b style="font-weight: 600">Room to grow:</b> {esc(room_txt)}.'
        + (f' Free floor squares: {esc(free_txt)}.' if free_txt else '') + '</div>')
PAGES = paginate()
contents = {}
for n, (a, b) in enumerate(PAGES, 1):
    last = n == len(PAGES)
    contents[f"Contents{n}.dc.html"] = contents_page(n, len(PAGES), a, b, FOOT if last else "")

# ---------------- layers ----------------
SUB = {1: "The drawer floor: every bin that sits right on the bottom of the drawer.",
       2: "Second unit up. Solid bins sit on a 1-high bin below them.",
       3: "Third unit up. Solid bins sit on bins that reach 2 units high.",
       4: "Top unit. Solid bins sit on stacks that reach 3 units high."}
def hatch_style(fill):
    return f"background-color: #ffffff; background-image: repeating-linear-gradient(135deg, {fill} 0px, {fill} 6px, #ffffff 6px, #ffffff 11px)"
KEY_SOLID = '<div style="display: flex; align-items: center; gap: 6px"><div style="width: 22px; height: 16px; border-radius: 4px; background: #e3e3e3; border: 1.5px solid #2b2b2b"></div>Starts on this layer</div>'
KEY_HATCH = f'<div style="display: flex; align-items: center; gap: 6px"><div style="width: 22px; height: 16px; border-radius: 4px; {hatch_style("#bdbdbd")}; border: 1.5px dashed #2b2b2b"></div>Taller bin from a lower layer</div>'
KEY_AIR = '<div style="display: flex; align-items: center; gap: 6px"><div style="width: 22px; height: 16px; border-radius: 4px; background: #fafafa; border: 1px solid #c9c9c9"></div>Empty space</div>'
layers = {}
for lvl in range(1, LEVELS + 1):
    k = lvl - 1
    bx = []; ns = nh = 0; occ = set()
    for c, b in sorted(L2.items(), key=lambda t: sortkey(t[0])):
        if not (b["z"] <= k < b["z"] + b["h"]):
            continue
        occ |= {(i, j) for i in range(b["x"], b["x"] + b["w"]) for j in range(b["y"], b["y"] + b["d"])}
        w, d = b["w"], b["d"]
        if b["z"] == k:
            ns += 1
            bx.append(box(b["x"], b["y"], w, d, label(c, w, d), FILL[c[0]]))
        else:
            nh += 1
            if w == 1 or w * d <= 2:
                chip = f'<b style="font-weight: 700; font-size: 13px">{c}</b>'
            else:
                chip = (f'<b style="font-weight: 700; font-size: 14px">{c}</b> {esc(b["short"])}'
                        f'<br><span style="color: #3d3d3d">from layer {b["z"] + 1}</span>')
            inner = (f'<div style="display: inline-block; background: #ffffff; border-radius: 4px; padding: 1px 4px; '
                     f'font-size: 12px; line-height: 15px">{chip}</div>')
            bx.append(box(b["x"], b["y"], w, d, inner, FILL[c[0]], dashed=True, hatch=True))
    if lvl == 1:
        bx += [free_box(i, j) for i in range(COLS) for j in range(ROWS) if (i, j) not in occ]
    tally = f"{ns} bins." if lvl == 1 else f"{ns} bins start here; {nh} taller bins pass through from below."
    right = f'<div style="display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #1a1a1a">{KEY_SOLID}{KEY_HATCH}{KEY_AIR}</div>'
    layers[lvl] = HEAD.format(title=f"Layer {lvl} of {LEVELS}") + f'<div style="{ROOT_STYLE}">' + header(
        f"Layer {lvl} of {LEVELS}", f"{SUB.get(lvl, SUB[4])} {tally}", right) + map_block(bx) + LEGEND + "</div>\n" + TAIL
    print("layer", lvl, ns, nh, len(occ))

os.makedirs(f"{ROOT}/project", exist_ok=True)
files = {"Main.dc.html": main, "Key.dc.html": key, **contents}
files.update({f"Layer{l}.dc.html": layers[l] for l in layers})
import re

def to_plain(page: str) -> str:
    """Turn a Design-canvas artboard into an ordinary HTML page."""
    helmet = re.search(r"<helmet>(.*?)</helmet>", page, re.S).group(1)
    page = page.replace('<script src="./support.js"></script>\n', "")
    page = re.sub(r"<helmet>.*?</helmet>\n?", "", page, flags=re.S)
    page = page.replace("<x-dc>\n", "").replace("</x-dc>\n", "")
    page = re.sub(r'<script type="text/x-dc".*?</script>\n', "", page, flags=re.S)
    return page.replace("</head>", helmet + "</head>")

for f, s in files.items():
    if ARGS.plain:
        open(f"{ROOT}/{f.replace('.dc.html', '.html')}", "w").write(to_plain(s))
    assert "{{" not in s and "DCLogic {\n" in s, f
    open(f"{ROOT}/project/{f}", "w").write(s)
    print(f, len(s))
print("ROOM:", room_txt)
