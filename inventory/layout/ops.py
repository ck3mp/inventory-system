"""Changes to the drawer document: add, edit, move, unplace, delete and renumber bins.

Each function takes the document and returns a Change holding a changed copy; the
original is never touched. Nothing is saved here: the command line saves the copy with
model.save, and the app through its file store.

Every result is checked with validate.check before it is returned. When a change can't
be made, an EditError says why in plain English:

  NotFound   there is no bin with that code
  Blocked    bins are on top of the one to move; `lift` says what to lift, in rounds
             (see derive.lift_order), and `blocking` lists those bins
  Invalid    the result would break the schema or the drawer rules; `issues` lists them
  EditError  anything else: a bad value, a code that's taken, a footprint that doesn't fit

A file that already breaks the rules can still be edited, so a bad hand edit can be put
right; the result just has to be valid.

Standard library only.
"""

from __future__ import annotations

import copy
import datetime as dt
from dataclasses import dataclass, field
from typing import cast

from . import derive, model, validate

# What the app's bin panel and `edit set` may change (spec F3). Where a bin sits changes
# with move_bin; its code changes with renumber or a change of category.
EDITABLE = (
    "name",
    "short_name",
    "contents",
    "keywords",
    "compartments",
    "usage",
    "notes",
    "category",
    "size",
)
SHORT_NAME_LENGTH = 16  # the default short name is the name cut to this length


class EditError(ValueError):
    """The change can't be made; the message says why."""


class NotFound(EditError):
    def __init__(self, code: str) -> None:
        super().__init__(f"There is no bin {code}.")
        self.code = code


class Blocked(EditError):
    def __init__(self, message: str, lift: list[list[str]]) -> None:
        super().__init__(message)
        self.lift = lift

    @property
    def blocking(self) -> list[str]:
        return [c for r in self.lift for c in r]


class Invalid(EditError):
    def __init__(self, issues: list[validate.Issue], already: bool = False) -> None:
        lead = (
            "The drawer file already breaks the rules, and this change doesn't fix it:"
            if already
            else "That would break the drawer rules:"
        )
        super().__init__(lead + "\n" + "\n".join(str(i) for i in issues))
        self.issues = issues


@dataclass
class Change:
    data: dict  # the changed copy, checked
    summary: str  # one line for the change log, e.g. "moved X4 to cols 10-11, rows 7-8, level 2"
    steps: list[str] = field(default_factory=list)  # what to do in the real drawer
    renamed: dict[str, str] = field(default_factory=dict)  # old code -> new code
    warnings: list[validate.Issue] = field(default_factory=list)


def today() -> str:
    """The date written to `updated` (local time, so the container's TZ)."""
    return dt.date.today().isoformat()


# ---------------------------------------------------------------------------
# the changes
# ---------------------------------------------------------------------------
def add_bin(
    data: dict,
    *,
    name: str,
    category: str,
    size: object,
    usage: int | None,
    short_name: str | None = None,
    contents: str = "",
    compartments: int | None = None,
    keywords: object = (),
    notes: str = "",
    code: str | None = None,
    placement: dict | None = None,
    slide_under: str | None = None,
) -> Change:
    """A new bin: with a placement, slid under a top bin, or with neither (no home yet).

    `size` is a dict, a (width, depth, height) triple or text like "2x2x1". `code`
    defaults to the next free one in the category (see next_code).
    """
    if placement is not None and slide_under is not None:
        raise EditError("Give a placement or a bin to slide under, not both.")
    data, before = _start(data)
    category = cast(str, _clean(data, "category", category))
    if code is None:
        code = next_code(data, category)
    elif not (isinstance(code, str) and validate.CODE_RE.match(code)):
        raise EditError(f"{code!r} isn't a code like {category}12.")
    if code in _bins(data):
        raise EditError(f"{code} already exists.")
    name = cast(str, _clean(data, "name", name))
    b = {
        "code": code,
        "name": name,
        "short_name": _clean(data, "short_name", short_name)
        if short_name
        else name[:SHORT_NAME_LENGTH],
        "contents": _clean(data, "contents", contents),
        "category": category,
        "usage": _clean(data, "usage", usage),
        "size": _clean(data, "size", size),
        "compartments": _clean(data, "compartments", compartments),
        "keywords": _clean(data, "keywords", keywords),
        "placement": _placement(data, placement) if placement is not None else None,
        "notes": _clean(data, "notes", notes),
        "previous_codes": [],
    }
    data["bins"].append(b)
    steps: list[str] = []
    if slide_under is not None:
        steps = _slide_under(data, code, slide_under)
    elif b["placement"] is not None:
        steps = [_put_step(data, code)]
    where = f" at {_where(b)}" if b["placement"] else ", with no home yet"
    return _finish(data, before, f"added {code} {name}{where}", steps)


def update_bin(data: dict, code: str, changes: dict) -> Change:
    """Change any of the EDITABLE fields. A new category gives the bin a new code (the
    next free one in that category), and the old code goes into previous_codes."""
    if not changes:
        raise EditError("Nothing to change.")
    bad = [k for k in changes if k not in EDITABLE]
    if bad:
        raise EditError(
            f"{', '.join(bad)} can't be changed here. You can change {', '.join(EDITABLE)}; "
            "use move to change where a bin sits."
        )
    data, before = _start(data)
    b = _get(data, code)
    changed = []
    for k, v in changes.items():
        v = _clean(data, k, v)
        if b.get(k) != v:
            b[k] = v
            changed.append(k)
    renamed: dict[str, str] = {}
    steps: list[str] = []
    if "category" in changed:
        new = next_code(data, b["category"])
        previous = b.setdefault("previous_codes", [])
        if code not in previous:
            previous.append(code)
        b["code"] = new
        renamed[code] = new
        steps.append(f"Relabel {code} as {new}")
    if not changed:
        summary = f"no change to {code}"
    else:
        summary = f"updated {code}: {', '.join(changed)}"
        if renamed:
            summary += f" (now {renamed[code]})"
    return _finish(data, before, summary, steps, renamed)


def move_bin(
    data: dict, code: str, *, placement: dict | None = None, slide_under: str | None = None
) -> Change:
    """Put a bin somewhere new: at a placement, or under a top bin with the same footprint."""
    if (placement is None) == (slide_under is None):
        raise EditError("Give a new placement or a bin to slide under.")
    data, before = _start(data)
    b = _get(data, code)
    _check_free(data, b, "move")
    steps = [f"Take {code} out"] if b["placement"] else []
    b["placement"] = None
    if slide_under is not None:
        steps += _slide_under(data, code, slide_under)
        summary = f"moved {code} under {slide_under}, to {_where(b)}"
    else:
        assert placement is not None
        b["placement"] = _placement(data, placement)
        steps.append(_put_step(data, code))
        summary = f"moved {code} to {_where(b)}"
    return _finish(data, before, summary, steps)


def unplace_bin(data: dict, code: str) -> Change:
    """Keep the bin but take it out of the drawer (no home)."""
    data, before = _start(data)
    b = _get(data, code)
    if not b["placement"]:
        raise EditError(f"{code} already has no home.")
    _check_free(data, b, "remove")
    b["placement"] = None
    return _finish(
        data, before, f"removed {code} from the drawer (kept, with no home)", [f"Take {code} out"]
    )


def delete_bin(data: dict, code: str) -> Change:
    """The bin no longer exists."""
    data, before = _start(data)
    b = _get(data, code)
    _check_free(data, b, "delete")
    data["bins"] = [x for x in data["bins"] if x is not b]
    steps = [f"Take {code} out"] if b["placement"] else []
    return _finish(data, before, f"deleted {code} {b['name']}", steps)


def renumber(data: dict) -> Change:
    """Number each category front to back: by row, then column, then level; bins with no
    home last. Old codes go into previous_codes so printed labels can be matched up."""
    data, before = _start(data)
    mapping: dict[str, str] = {}
    for cat in (c["id"] for c in data["categories"]):
        group = [b for b in data["bins"] if b["category"] == cat]

        def key(b: dict) -> tuple[int, int, int, int]:
            p = b["placement"]
            return (0, p["row"], p["col"], p["level"]) if p else (1, 0, 0, 0)

        for n, b in enumerate(sorted(group, key=key), 1):
            mapping[b["code"]] = f"{cat}{n}"
    renamed = {old: new for old, new in mapping.items() if old != new}
    for b in data["bins"]:
        old = b["code"]
        if old in renamed:
            previous = b.setdefault("previous_codes", [])
            if old not in previous:
                previous.append(old)
            b["code"] = renamed[old]
    summary = (
        f"renumbered {len(renamed)} bin{'s' if len(renamed) != 1 else ''}: "
        + ", ".join(f"{o} \u2192 {n}" for o, n in renamed.items())
        if renamed
        else "renumbered: nothing changed"
    )
    steps = [f"Relabel {o} as {n}" for o, n in renamed.items()]
    return _finish(data, before, summary, steps, renamed)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def next_code(data: dict, category: str) -> str:
    """The next code in a category: one more than the highest number in use now or used
    before (previous_codes), so an old label never matches a different bin."""
    used = [0]
    for b in data["bins"]:
        for c in [b["code"], *b.get("previous_codes", [])]:
            if c[:1] == category and c[1:].isdigit():
                used.append(int(c[1:]))
    return f"{category}{max(used) + 1}"


def _start(data: dict) -> tuple[dict, set[str]]:
    """A copy to change, and the errors it already has (so they can be told apart)."""
    shape = validate.check_shape(data)
    if shape:
        raise Invalid(shape, already=True)
    before = {str(i) for i in validate.check(data) if i.level == "error"}
    return copy.deepcopy(data), before


def _finish(
    data: dict,
    before: set[str],
    summary: str,
    steps: list[str] | None = None,
    renamed: dict[str, str] | None = None,
) -> Change:
    issues = validate.check(data)
    errors = [i for i in issues if i.level == "error"]
    if errors:
        raise Invalid(errors, already=all(str(i) in before for i in errors))
    data["updated"] = today()
    return Change(
        data,
        summary,
        list(steps or []),
        dict(renamed or {}),
        [i for i in issues if i.level != "error"],
    )


def _bins(data: dict) -> dict[str, dict]:
    return {b["code"]: b for b in data["bins"]}


def _get(data: dict, code: str) -> dict:
    b = _bins(data).get(code)
    if b is None:
        raise NotFound(code)
    return b


def _drawer_of(data: dict, b: dict) -> model.Drawer:
    return model.Drawer(data, b["placement"].get("drawer", model.default_drawer_id(data)))


def _check_free(data: dict, b: dict, verb: str) -> None:
    """Refuse to take out a bin that has bins on top of it."""
    if not b["placement"]:
        return
    rounds = derive.lift_order(_drawer_of(data, b), b["code"])
    if rounds:
        raise Blocked(
            f"Can't {verb} {b['code']} while bins are on top: {_lower(derive.reach_text(rounds))} "
            "first.",
            rounds,
        )


def _slide_under(data: dict, code: str, target: str) -> list[str]:
    """Put bin `code` where `target` is and raise `target` onto it."""
    if target == code:
        raise EditError("A bin can't slide under itself.")
    t_bin = _get(data, target)
    if not t_bin["placement"]:
        raise EditError(f"{target} has no home, so nothing can slide under it.")
    dr = _drawer_of(data, t_bin)
    rounds = derive.lift_order(dr, target)
    if rounds:
        raise Blocked(
            f"{target} isn't a top bin ({_lower(derive.reach_text(rounds))} first); "
            "only a top bin can go back on top.",
            rounds,
        )
    b = _get(data, code)
    t = dr.placed[target]
    s = b["size"]
    if (s["width"], s["depth"]) == (t.w, t.d):
        rotated = False
    elif (s["depth"], s["width"]) == (t.w, t.d):
        rotated = True
    else:
        raise EditError(
            f"{code} is {s['width']}\u00d7{s['depth']} but {target} covers {t.w}\u00d7{t.d}; "
            "to slide under it the footprints must match."
        )
    tp = t_bin["placement"]
    b["placement"] = {
        "drawer": tp.get("drawer", dr.id),
        "col": tp["col"],
        "row": tp["row"],
        "level": tp["level"],
        "rotated": rotated,
    }
    tp["level"] += s["height"]
    return [f"Lift {target} out", f"Put {code} in its place", f"Put {target} back on top"]


def _put_step(data: dict, code: str) -> str:
    b = _get(data, code)
    sits = sorted(_drawer_of(data, b).sits_on(code), key=derive.code_order(data))
    if b["placement"]["level"] == 1 or not sits:
        return f"Put {code} on the drawer floor at {_where(b)}"
    on = sits[0] if len(sits) == 1 else ", ".join(sits[:-1]) + " and " + sits[-1]
    return f"Put {code} on top of {on}"


def _where(b: dict) -> str:
    """'cols 10-11, rows 7-8, level 2' for a placed bin, with en dashes in the ranges."""
    p = b["placement"]
    s = b["size"]
    w, d = (s["depth"], s["width"]) if p.get("rotated") else (s["width"], s["depth"])
    text = (
        f"{_span('col', p['col'], p['col'] + w - 1)}, {_span('row', p['row'], p['row'] + d - 1)}, "
        f"level {p['level']}"
    )
    return text + (", turned" if p.get("rotated") else "")


def _span(label: str, a: int, b: int) -> str:
    """('col', 4, 4) -> 'col 4'; ('col', 3, 4) -> 'cols 3-4' with an en dash."""
    return f"{label} {a}" if a == b else f"{label}s {a}\u2013{b}"


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:]


def _whole(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _positive(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def _placement(data: dict, placement: object) -> dict:
    if not isinstance(placement, dict):
        raise EditError("A placement needs col, row and level.")
    unknown = sorted(set(placement) - {"drawer", "col", "row", "level", "rotated"})
    if unknown:
        raise EditError(f"Unknown placement field {unknown[0]!r}.")
    out: dict = {"drawer": placement.get("drawer", model.default_drawer_id(data))}
    for k in ("col", "row", "level"):
        v = placement.get(k)
        if not _positive(v):
            raise EditError(f"The placement's {k} must be a positive whole number.")
        out[k] = v
    rotated = placement.get("rotated", False)
    if not isinstance(rotated, bool):
        raise EditError("The placement's rotated must be true or false.")
    out["rotated"] = rotated
    return out


def _clean(data: dict, name: str, value: object) -> object:
    """Check and tidy a field value, or raise EditError saying what's wrong."""
    if name == "name":
        if not isinstance(value, str) or not value.strip():
            raise EditError("A bin needs a name.")
        return value.strip()
    if name in ("short_name", "contents", "notes"):
        if not isinstance(value, str):
            raise EditError(f"{name} must be text.")
        return value.strip()
    if name == "keywords":
        items = value.split(",") if isinstance(value, str) else value
        if not isinstance(items, list | tuple) or not all(isinstance(v, str) for v in items):
            raise EditError("keywords must be a list of words.")
        return [v.strip() for v in items if v.strip()]
    if name == "compartments":
        if value is None:
            return None
        if not _positive(value):
            raise EditError("compartments must be a positive whole number, or empty.")
        return value
    if name == "usage":
        tiers = sorted(t["tier"] for t in data["usage_tiers"])
        if value is None:
            return None  # only empty spares may have no usage; validate checks that
        if not _whole(value) or value not in tiers:
            raise EditError(f"usage must be one of {', '.join(map(str, tiers))}.")
        return value
    if name == "category":
        cats = [c["id"] for c in data["categories"]]
        if value not in cats:
            raise EditError(f"Unknown category {value!r}; use one of {', '.join(cats)}.")
        return value
    if name == "size":
        return _size(value)
    raise EditError(f"{name} can't be changed here.")


def _size(value: object) -> dict:
    parts: list[object]
    try:
        if isinstance(value, str):
            parts = list(model.parse_size(value))
        elif isinstance(value, dict):
            parts = [value.get(k) for k in ("width", "depth", "height")]
        elif isinstance(value, list | tuple) and len(value) == 3:
            parts = list(value)
        else:
            raise ValueError
    except ValueError:
        raise EditError("size must be width, depth and height, e.g. 2x2x1.") from None
    if not all(_positive(v) for v in parts):
        raise EditError("size must be width, depth and height as positive whole numbers.")
    w, d, h = parts
    return {"width": w, "depth": d, "height": h}
