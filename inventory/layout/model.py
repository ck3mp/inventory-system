"""Load, query and save the drawer data in drawer.json.

The file is data, not code, and is never committed. Its path comes from the
DRAWER_FILE environment variable; without it, `data/drawer.json` in the
checkout is used (the folder git ignores).

Coordinates in the file are 1-based and human friendly:
  col   1..cols    left to right, looking down into the drawer from the front
  row   1..rows    front (row 1) to back
  level 1..levels  height units; level 1 is the drawer floor

Internally this module uses 0-based x, y, z so the maths stays simple.
A bin's `size` is width x depth x height as measured, independent of how it
sits. `placement.rotated` turns it 90 degrees, swapping width and depth.

Standard library only, so it runs anywhere (chat sandboxes, CI, the app backend).
"""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PATH = REPO_ROOT / "data" / "drawer.json"
DRAWER_FILE_ENV = "DRAWER_FILE"


def default_path() -> Path:
    """DRAWER_FILE if set (e.g. the NAS share mounted on a Mac), else data/drawer.json."""
    env = os.environ.get(DRAWER_FILE_ENV, "").strip()
    return Path(env).expanduser() if env else DEFAULT_PATH


@dataclass
class Placed:
    """A bin as it sits in a drawer, in 0-based cells."""

    code: str
    x: int
    y: int
    z: int
    w: int  # footprint width as placed (after rotation)
    d: int  # footprint depth as placed
    h: int
    drawer: str
    bin: dict = field(repr=False)

    def cells(self) -> set[tuple[int, int]]:
        return {
            (i, j) for i in range(self.x, self.x + self.w) for j in range(self.y, self.y + self.d)
        }

    def voxels(self) -> Iterable[tuple[int, int, int]]:
        for i in range(self.x, self.x + self.w):
            for j in range(self.y, self.y + self.d):
                for k in range(self.z, self.z + self.h):
                    yield (i, j, k)

    @property
    def top(self) -> int:
        """First free level index above this bin (0-based)."""
        return self.z + self.h


class Drawer:
    """All bins placed in one drawer, with stacking relationships worked out."""

    def __init__(self, data: dict, drawer_id: str | None = None):
        self.data = data
        drawers = {d["id"]: d for d in data["drawers"]}
        self.id = drawer_id or data["drawers"][0]["id"]
        self.meta = drawers[self.id]
        g = self.meta["grid"]
        self.cols, self.rows, self.levels = g["cols"], g["rows"], g["levels"]
        self.categories = {c["id"]: c for c in data["categories"]}
        self.tiers = {t["tier"]: t for t in data["usage_tiers"]}
        self.bins = {b["code"]: b for b in data["bins"]}
        self.placed: dict[str, Placed] = {}
        first = default_drawer_id(data)
        for b in data["bins"]:
            p = b.get("placement")
            if not p or p.get("drawer", first) != self.id:
                continue
            self.placed[b["code"]] = placed_from(b, self.id)
        self.unplaced = [b["code"] for b in data["bins"] if not b.get("placement")]

    # ---- relationships -------------------------------------------------
    def occupancy(self, skip: Iterable[str] = ()) -> dict[tuple[int, int, int], str]:
        skip = set(skip)
        occ: dict[tuple[int, int, int], str] = {}
        for c, p in self.placed.items():
            if c in skip:
                continue
            for v in p.voxels():
                occ.setdefault(v, c)
        return occ

    def above(self, code: str) -> list[str]:
        """Bins stacked over any part of this bin, lowest first."""
        p = self.placed[code]
        out = [
            c for c, o in self.placed.items() if c != code and o.z > p.z and o.cells() & p.cells()
        ]
        return sorted(out, key=lambda c: self.placed[c].z)

    def below(self, code: str) -> list[str]:
        """Bins under any part of this bin, highest first."""
        p = self.placed[code]
        out = [
            c for c, o in self.placed.items() if c != code and o.z < p.z and o.cells() & p.cells()
        ]
        return sorted(out, key=lambda c: -self.placed[c].z)

    def sits_on(self, code: str) -> list[str]:
        p = self.placed[code]
        return [c for c in self.below(code) if self.placed[c].top == p.z]

    def top_view(self, skip: Iterable[str] = ()) -> dict[tuple[int, int], str]:
        """Which bin you see in each floor cell, looking down, as if `skip` were gone."""
        skip = set(skip)
        top: dict[tuple[int, int], str] = {}
        for c, p in self.placed.items():
            if c in skip:
                continue
            for cell in p.cells():
                if cell not in top or self.placed[top[cell]].z < p.z:
                    top[cell] = c
        return top

    def free_cells(self) -> list[tuple[int, int]]:
        used = set()
        for p in self.placed.values():
            used |= p.cells()
        return [(i, j) for i in range(self.cols) for j in range(self.rows) if (i, j) not in used]

    def tier_weight(self, code: str) -> float:
        u = self.bins[code].get("usage")
        return self.tiers[u]["weight"] if u in self.tiers else 0.0

    def volume_used(self) -> int:
        return sum(p.w * p.d * p.h for p in self.placed.values())


def default_drawer_id(data: dict) -> str:
    """The drawer a placement without a `drawer` field belongs to: the first one."""
    drawer_id: str = data["drawers"][0]["id"]
    return drawer_id


def placed_from(b: dict, drawer_id: str) -> Placed:
    p = b["placement"]
    s = b["size"]
    w, d = (s["depth"], s["width"]) if p.get("rotated") else (s["width"], s["depth"])
    return Placed(
        b["code"],
        p["col"] - 1,
        p["row"] - 1,
        p["level"] - 1,
        w,
        d,
        s["height"],
        p.get("drawer", drawer_id),
        b,
    )


def parse_size(text: str) -> tuple[int, int, int]:
    """`2x2x1` -> (width, depth, height); the multiplication sign works too.

    Raises ValueError for anything else.
    """
    parts = text.lower().replace("\u00d7", "x").split("x")
    if len(parts) != 3:
        raise ValueError(f"size must be width x depth x height, e.g. 2x2x1, not {text!r}")
    w, d, h = (int(v) for v in parts)
    return w, d, h


def load(path: str | os.PathLike[str] | None = None) -> dict:
    with open(path or default_path(), encoding="utf-8") as f:
        data: dict = json.load(f)
    return data


def bin_sort_key(data: dict):
    order = [c["id"] for c in data["categories"]]

    def key(b):
        code = b["code"]
        cat = code[0]
        num = int(code[1:]) if code[1:].isdigit() else 10**6
        return (order.index(cat) if cat in order else 99, num, code)

    return key


NEW_FILE_MODE = 0o644


def save(data: dict, path: str | os.PathLike[str] | None = None, atomic: bool = False) -> None:
    """Write with stable formatting (bins in code order, 2-space indent) so diffs stay small.

    atomic=True writes a temp file next to the original, flushes it to disk and renames it
    over the original, so a reader sees the old file or the new one, never half of each.
    The new file keeps the old one's permissions (a new file gets rw-r--r--), and the temp
    file is removed if anything fails. This is what the app backend uses. The default is a
    plain in-place write because some sandboxes (such as Claude's link to your Mac) are not
    allowed to replace or delete files.
    """
    data["bins"].sort(key=bin_sort_key(data))
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    path = Path(path or default_path())
    if not atomic:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return
    try:
        mode = path.stat().st_mode & 0o777
    except FileNotFoundError:
        mode = NEW_FILE_MODE
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".drawer.", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        raise
    _fsync_dir(path.parent)


def _fsync_dir(folder: Path) -> None:
    """Flush the rename itself to disk. Best effort: some systems can't open a folder."""
    try:
        fd = os.open(folder, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def span(a: int, b: int) -> str:
    return f"{a}" if a == b else f"{a}-{b}"


def where(p: Placed) -> tuple[str, str]:
    """Human column and row ranges, e.g. ('12-14', '1-3')."""
    return span(p.x + 1, p.x + p.w), span(p.y + 1, p.y + p.d)
