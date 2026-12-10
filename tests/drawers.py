"""Drawers for tests. Never the real drawer.json: that is data, kept out of git.

* tiny(): a small drawer built by hand, for one rule or one change at a time
* SAMPLE: tests/fixtures/sample-drawer.json, a made-up 12 x 8 x 4 drawer with stacks,
  turned bins, a partly hidden bin, free squares and a bin with no home
"""

import os
from pathlib import Path

from inventory.layout import model

FIXTURE = Path(__file__).parent / "fixtures" / "sample-drawer.json"
SAMPLE = model.load(FIXTURE)


def tiny(bins, *, grid=(4, 4, 4), categories="AB"):
    """A drawer (4 x 4 x 4 unless `grid` says otherwise) holding the given bins.

    Each bin is (code, width, depth, height, col, row, level); level None means no home.
    A bin's category is its code's letter, and every bin has usage 2.
    """
    cols, rows, levels = grid
    return {
        "schema_version": 1,
        "drawers": [
            {"id": "main", "name": "t", "grid": {"cols": cols, "rows": rows, "levels": levels}}
        ],
        "categories": [
            {"id": c, "name": c, "fill": "#ffffff", "ink": "#000000"} for c in categories
        ],
        "usage_tiers": [
            {"tier": t, "name": str(t), "weight": w}
            for t, w in [(1, 10), (2, 4), (3, 1.5), (4, 0.5)]
        ],
        "bins": [
            {
                "code": c,
                "name": c,
                "category": c[0],
                "usage": 2,
                "size": {"width": w, "depth": d, "height": h},
                "placement": None
                if z is None
                else {"drawer": "main", "col": x, "row": y, "level": z, "rotated": False},
            }
            for c, w, d, h, x, y, z in bins
        ],
    }


def bin_(data, code):
    return next(b for b in data["bins"] if b["code"] == code)


def edit_outside(path, change):
    """A change made outside the app: load the file, change it, save it in place. The file's
    time is moved on a second, because two quick writes can share a timestamp on Linux,
    and the app notices changes by size and time."""
    data = model.load(path)
    change(data)
    model.save(data, path)
    later(path)


def later(path):
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000_000))
