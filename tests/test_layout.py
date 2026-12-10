"""Tests for the layout rules, suggestions, loading and saving. Run with: uv run pytest

Drawers come from tests/drawers.py: tiny() for one rule at a time, SAMPLE for the whole
made-up drawer. Never the real drawer.json.
"""

import copy
import os
import re
import stat
from pathlib import Path

import pytest

from inventory.layout import derive, model, ops, suggest, validate
from tests.drawers import FIXTURE, SAMPLE, bin_, tiny


def errors(data):
    return [i for i in validate.check(data) if i.level == "error"]


def messages(data):
    return [f"{i.code}: {i.message}" for i in errors(data)]


def turned(data, code):
    bin_(data, code)["placement"]["rotated"] = True
    return data


# ---- the sample drawer ---------------------------------------------------------------


def test_sample_drawer_is_valid():
    issues = validate.check(SAMPLE)
    assert errors(SAMPLE) == []
    assert [(i.level, i.code) for i in issues] == [("warning", "X6")]  # no home yet


def test_sample_drawer_numbers():
    dr = model.Drawer(SAMPLE)
    assert (dr.cols, dr.rows, dr.levels) == (12, 8, 4)
    assert len(SAMPLE["bins"]) == 36
    assert len(dr.placed) == 35
    assert dr.unplaced == ["X6"]
    assert dr.volume_used() == 201
    assert dr.free_cells() == [(0, 4), (1, 4)]  # 0-based: cols 1-2, row 5


def test_stacking_relationships():
    dr = model.Drawer(SAMPLE)
    assert dr.above("M2") == ["M3", "M4"]
    assert derive.reach_text(derive.lift_order(dr, "M2")) == "Lift M4, then M3"
    assert dr.sits_on("M4") == ["M3"]
    assert sorted(dr.sits_on("E3")) == ["E1", "E2"]  # bridges two bins
    assert derive.lift_order(dr, "B1") == []


def test_partly_hidden_bin_shows_its_uncovered_part():
    # U1 covers the back half of the long M1
    top = model.Drawer(SAMPLE).top_view()
    m1 = sorted(cell for cell, code in top.items() if code == "M1")
    assert m1 == [(8, 0), (8, 1), (9, 0), (9, 1)]


def test_turned_bin_swaps_its_footprint():
    b3 = model.Drawer(SAMPLE).placed["B3"]  # 2 x 1 bin, turned
    assert (b3.w, b3.d) == (1, 2)


# ---- the rules, one at a time ----------------------------------------------------------


def test_floating_bin_is_rejected():
    assert errors(tiny([("A1", 1, 1, 1, 1, 1, 2)]))


def test_overlap_is_rejected():
    assert errors(tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 1, 1, 1, 2, 2, 1)]))


def test_same_footprint_stack_is_fine():
    assert errors(tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 2, 1, 1, 2)])) == []


def test_small_bin_in_the_corner_of_a_big_one_is_rejected():
    # a 1x1 on the corner of a hollow 2x2 would tip in
    assert errors(tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 1, 1, 1, 1, 1, 2)]))


def test_bridging_across_two_bins_is_fine():
    # a 4x2 resting on two 2x2s spans each of them fully
    assert (
        errors(tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 3, 1, 1), ("A3", 4, 2, 1, 1, 1, 2)]))
        == []
    )


def test_bin_spanning_a_long_bin_across_its_width_is_fine():
    # a 2x2 across the middle of a 2x4 rests on both long edges
    assert errors(tiny([("A1", 2, 4, 1, 1, 1, 1), ("A2", 2, 2, 1, 1, 2, 2)])) == []


def test_too_tall_is_rejected():
    assert errors(tiny([("A1", 1, 1, 3, 1, 1, 1), ("A2", 1, 1, 2, 1, 1, 4)]))


@pytest.mark.parametrize(
    "bin_spec",
    [
        ("A1", 2, 1, 1, 4, 1, 1),  # cols 4-5 of 4
        ("A1", 1, 2, 1, 1, 4, 1),  # rows 4-5 of 4
        ("A1", 1, 1, 2, 1, 1, 4),  # levels 4-5 of 4
        ("A1", 1, 1, 1, 5, 1, 1),  # starts past the last column
    ],
)
def test_a_bin_that_sticks_out_of_the_drawer_is_rejected(bin_spec):
    assert messages(tiny([bin_spec])) == ["A1: outside the drawer (4 x 4 x 4)"]


def test_a_bin_that_reaches_the_edges_is_fine():
    assert errors(tiny([("A1", 4, 4, 4, 1, 1, 1)])) == []


def test_a_turned_bin_is_checked_by_its_turned_footprint():
    # 3 wide, 1 deep in the last column: it only fits turned, running front to back
    long = [("A1", 3, 1, 1, 4, 1, 1)]
    assert messages(tiny(long)) == ["A1: outside the drawer (4 x 4 x 4)"]
    assert errors(turned(tiny(long), "A1")) == []
    # turned, A2 covers col 3, rows 1-3, so it runs into A1; the other way round it doesn't
    both = [("A1", 1, 1, 1, 3, 3, 1), ("A2", 3, 1, 1, 3, 1, 1)]
    assert errors(tiny([both[0], ("A2", 2, 1, 1, 3, 1, 1)])) == []
    assert messages(turned(tiny(both), "A2")) == ["A2: overlaps A1 at col 3, row 3, level 1"]


def test_a_bin_rests_on_the_top_of_a_tall_bin_and_nowhere_else():
    tall = ("A1", 1, 1, 2, 1, 1, 1)  # fills levels 1 and 2
    assert errors(tiny([tall, ("A2", 1, 1, 1, 1, 1, 3)])) == []
    assert messages(tiny([tall, ("A2", 1, 1, 1, 1, 1, 2)])) == [
        "A2: overlaps A1 at col 1, row 1, level 2"
    ]
    assert messages(tiny([tall, ("A2", 1, 1, 1, 1, 1, 4)])) == [
        "A2: not supported at col 1, row 1 (nothing directly below)"
    ]


def test_every_square_under_a_raised_bin_needs_a_bin_below():
    # A2 is twice as wide as A1, so half of it hangs over nothing
    data = tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 4, 2, 1, 1, 1, 2)])
    [message] = messages(data)  # it names one of the squares with nothing under them
    assert re.fullmatch(
        r"A2: not supported at col [34], row [12] \(nothing directly below\)", message
    )


def test_a_bin_cant_bridge_stacks_of_different_heights():
    high = ("A1", 2, 2, 2, 1, 1, 1)  # its top is level 2
    low = ("A2", 2, 2, 1, 3, 1, 1)  # its top is level 1
    across = ("A3", 4, 2, 1, 1, 1, 3)
    [message] = messages(tiny([high, low, across]))
    assert re.fullmatch(
        r"A3: not supported at col [34], row [12] \(nothing directly below\)", message
    )
    # with another bin on the low one, the two tops are level and it rests on both
    assert errors(tiny([high, low, ("A4", 2, 2, 1, 3, 1, 2), across])) == []


# ---- suggestions -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("size", "usage", "category", "kind", "expect"),
    [
        # a rarely used bin slides under a busier top bin rather than burying it
        ((2, 2, 1), 4, "X", "slide_under", "N2"),
        # a regular USB bin goes near the other USB bins, over the rarely used fuses
        ((2, 2, 1), 2, "U", "place", ["M1"]),
    ],
)
def test_suggestions_are_valid_and_match_hand_choices(size, usage, category, kind, expect):
    spots = suggest.suggest(SAMPLE, size, usage, category, top=5)
    best = spots[0]
    assert best.kind == kind
    assert (best.lifts if best.kind == "slide_under" else best.sits_on) == expect
    for s in spots:
        d = copy.deepcopy(SAMPLE)
        d["bins"].append(
            {
                "code": "Q1",
                "name": "new",
                "category": category,
                "usage": usage,
                "size": dict(zip(("width", "depth", "height"), size, strict=True)),
                "placement": {
                    "drawer": "main",
                    "col": s.col,
                    "row": s.row,
                    "level": s.level,
                    "rotated": s.rotated,
                },
            }
        )
        if s.kind == "slide_under":
            lifted = next(b for b in d["bins"] if b["code"] == s.lifts)
            lifted["placement"]["level"] += size[2]
        assert errors(d) == [], s


def test_a_new_bin_needs_a_size_and_a_category_the_drawer_has():
    for size, usage, category, why in [
        (None, 2, "U", "Give a size and a category"),
        ((2, 2, 1), 2, None, "Give a size and a category"),
        ((2, 2, 1), 2, "Q", "Unknown category 'Q'"),
        ((2, 2, 1), 9, "U", "usage must be one of 1, 2, 3, 4"),
        ((2, 2), 2, "U", "size must be width, depth and height"),
        ((2, 0, 1), 2, "U", "positive whole numbers"),
    ]:
        with pytest.raises(ops.EditError, match=why):
            suggest.suggest(SAMPLE, size, usage, category)


def test_size_can_be_given_as_ops_takes_it():
    as_triple = suggest.suggest(SAMPLE, (2, 2, 1), 2, "U")
    assert suggest.suggest(SAMPLE, "2x2x1", 2, "U") == as_triple
    assert suggest.suggest(SAMPLE, {"width": 2, "depth": 2, "height": 1}, 2, "U") == as_triple


def test_a_drawer_that_breaks_the_rules_gets_no_suggestions():
    overlapping = tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 2, 2, 1)])
    with pytest.raises(ValueError, match="Fix the drawer data first"):
        suggest.suggest(overlapping, (1, 1, 1), 2, "A")


def test_cannot_move_a_bin_that_supports_others():
    with pytest.raises(ops.Blocked, match="lift M4, then M3 first") as blocked:
        suggest.suggest(SAMPLE, move="M2")
    assert blocked.value.lift == [["M4"], ["M3"]]


def test_cannot_move_a_bin_that_does_not_exist():
    with pytest.raises(ops.NotFound, match=r"There is no bin Q9\."):
        suggest.suggest(SAMPLE, move="Q9")


def test_a_moved_bin_uses_its_own_size_usage_and_category():
    # whatever else is given is ignored: the bin's own details are the ones that count
    assert suggest.suggest(SAMPLE, (1, 1, 1), 1, "W", move="X3") == suggest.suggest(
        SAMPLE, move="X3"
    )


def test_moving_a_bin_counts_what_it_was_covering():
    # A2 sits on the front half of the long A1. With A2 lifted out all of A1 shows, so
    # putting A2 on its back half covers A1 again, and that has a cost.
    data = tiny([("A1", 2, 4, 1, 1, 1, 1), ("A2", 2, 2, 1, 1, 1, 2)])
    spots = suggest.suggest(data, move="A2", top=None)
    back = next(s for s in spots if (s.kind, s.col, s.row, s.level) == ("place", 1, 3, 2))
    assert back.covers == ["A1"]
    assert back.parts["buried"] == 8 * 4  # 8 x A1's usage weight


def spot_key(s):
    return (s.kind, s.col, s.row, s.level, s.w, s.d)


def test_a_bin_is_not_offered_the_spot_it_is_in():
    # A2 sits on A1, and A3 has the same footprint beside them
    data = tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 1, 1, 2), ("A3", 2, 2, 1, 3, 1, 1)])
    spots = suggest.suggest(data, move="A2", top=None)
    assert ("place", 1, 1, 2, 2, 2) not in map(spot_key, spots)
    # swapping with the bin under it is a real change, and so is anywhere else
    assert ("slide_under", 1, 1, 1, 2, 2) in map(spot_key, spots)
    assert ("place", 3, 1, 2, 2, 2) in map(spot_key, spots)
    # a square bin covers the same squares either way round, however the file stores it
    assert suggest.suggest(turned(data, "A2"), move="A2", top=None) == spots


def test_turning_a_bin_where_it_stands_is_still_offered():
    data = tiny([("A1", 2, 1, 1, 1, 1, 1)])
    keys = [spot_key(s) for s in suggest.suggest(data, move="A1", top=None)]
    assert ("place", 1, 1, 1, 2, 1) not in keys  # as it is
    assert ("place", 1, 1, 1, 1, 2) in keys  # turned, from the same corner


def test_a_bin_with_no_home_is_offered_every_spot():
    data = tiny([("A1", 2, 2, 1, 1, 1, None)])
    assert len(suggest.suggest(data, move="A1", top=None)) == 9  # 3 x 3 corners on the floor


def test_moving_a_top_bin_is_scored_as_if_it_had_already_gone():
    """For every bin in the sample with nothing on it: the spots for moving it are the
    spots for a new bin just like it in the drawer without it, less the one it's in. So
    the bins it was covering count as visible again, and it isn't its own neighbour."""
    dr = model.Drawer(SAMPLE)
    top_bins = [c for c in dr.placed if not dr.above(c)]
    assert len(top_bins) == 22
    for code in top_bins:
        b, p = dr.bins[code], dr.placed[code]
        gone = ops.unplace_bin(SAMPLE, code).data
        fresh = suggest.suggest(gone, b["size"], b["usage"], b["category"], top=None)
        here = ("place", p.x + 1, p.y + 1, p.z + 1, p.w, p.d)
        [own] = [s for s in fresh if spot_key(s) == here]
        uncovered = dr.top_view(skip={code})
        assert own.covers == sorted({uncovered[c] for c in p.cells() if c in uncovered}), code
        assert suggest.suggest(SAMPLE, move=code, top=None) == [s for s in fresh if s is not own], (
            code
        )


# ---- loading and saving ----------------------------------------------------------------


def test_parse_size():
    assert model.parse_size("2x3x1") == (2, 3, 1)
    assert model.parse_size("2\u00d73\u00d71") == (2, 3, 1)
    for bad in ("2x3", "axbxc", "2x3x1x4"):
        with pytest.raises(ValueError):
            model.parse_size(bad)


def test_a_placement_without_a_drawer_is_in_the_first_drawer():
    data = tiny([("A1", 1, 1, 1, 1, 1, 1)])
    del bin_(data, "A1")["placement"]["drawer"]
    assert errors(data) == []
    assert "A1" in model.Drawer(data).placed


def test_save_keeps_the_stable_format(tmp_path: Path):
    p = tmp_path / "drawer.json"
    model.save(copy.deepcopy(SAMPLE), p)
    assert p.read_text(encoding="utf-8") == FIXTURE.read_text(encoding="utf-8")


def test_save_keeps_the_files_permissions(tmp_path: Path):
    p = tmp_path / "drawer.json"
    model.save(copy.deepcopy(SAMPLE), p)
    os.chmod(p, 0o664)
    model.save(copy.deepcopy(SAMPLE), p)
    assert stat.S_IMODE(p.stat().st_mode) == 0o664
    assert p.read_text(encoding="utf-8") == FIXTURE.read_text(encoding="utf-8")
    assert [x.name for x in tmp_path.iterdir()] == ["drawer.json"]  # no temp file left


def test_a_new_file_can_be_read_by_others(tmp_path: Path):
    p = tmp_path / "drawer.json"
    model.save(copy.deepcopy(SAMPLE), p)
    assert stat.S_IMODE(p.stat().st_mode) == 0o644


def test_a_failed_save_keeps_the_old_file_and_leaves_no_temp_file(tmp_path, monkeypatch):
    p = tmp_path / "drawer.json"
    model.save(copy.deepcopy(SAMPLE), p)
    before = p.read_text(encoding="utf-8")
    changed = copy.deepcopy(SAMPLE)
    changed["bins"].pop()

    def disk_full(*args):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", disk_full)
    with pytest.raises(OSError, match="disk full"):
        model.save(changed, p)
    assert p.read_text(encoding="utf-8") == before
    assert [x.name for x in tmp_path.iterdir()] == ["drawer.json"]
