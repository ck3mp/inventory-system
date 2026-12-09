"""Tests for the layout rules, suggestions, loading and saving. Run with: uv run pytest

Drawers come from tests/drawers.py: tiny() for one rule at a time, SAMPLE for the whole
made-up drawer. Never the real drawer.json.
"""

import copy
import os
import stat
from pathlib import Path

import pytest

from inventory.layout import derive, model, suggest, validate
from tests.drawers import FIXTURE, SAMPLE, bin_, tiny


def errors(data):
    return [i for i in validate.check(data) if i.level == "error"]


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


def test_cannot_move_a_bin_that_supports_others():
    with pytest.raises(ValueError, match="lift M4, then M3 first"):
        suggest.suggest(SAMPLE, (2, 3, 2), 4, "M", move="M2")


def test_moving_a_bin_counts_what_it_was_covering():
    # A2 sits on A1. Putting A2 back where it was covers A1 again, and that has a cost.
    data = tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 1, 1, 2)])
    spots = suggest.suggest(data, (2, 2, 1), 2, "A", move="A2", top=100)
    back = next(s for s in spots if (s.kind, s.col, s.row, s.level) == ("place", 1, 1, 2))
    assert back.covers == ["A1"]
    assert back.parts["buried"] == 8 * 4  # 8 x A1's usage weight


def test_moving_any_top_bin_in_the_sample_sees_the_bins_under_it():
    dr = model.Drawer(SAMPLE)
    for code, p in dr.placed.items():
        if dr.above(code) or not dr.sits_on(code):
            continue
        b = dr.bins[code]
        s = b["size"]
        spots = suggest.suggest(
            SAMPLE,
            (s["width"], s["depth"], s["height"]),
            b["usage"],
            b["category"],
            move=code,
            top=1000,
        )
        rotated = bool(b["placement"]["rotated"])
        back = [
            x
            for x in spots
            if x.kind == "place"
            and (x.col, x.row, x.level, x.rotated) == (p.x + 1, p.y + 1, p.z + 1, rotated)
        ]
        uncovered = dr.top_view(skip={code})
        assert back, code
        assert back[0].covers == sorted({uncovered[c] for c in p.cells()}), code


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


def test_drawer_file_env_sets_the_default_path(tmp_path: Path, monkeypatch):
    p = tmp_path / "elsewhere.json"
    model.save(copy.deepcopy(SAMPLE), p)
    monkeypatch.setenv("DRAWER_FILE", str(p))
    assert model.default_path() == p
    assert model.load() == SAMPLE


def test_without_drawer_file_the_checkout_data_folder_is_used(monkeypatch):
    monkeypatch.delenv("DRAWER_FILE", raising=False)
    assert model.default_path() == model.REPO_ROOT / "data" / "drawer.json"


def test_atomic_save_keeps_the_files_permissions(tmp_path: Path):
    p = tmp_path / "drawer.json"
    model.save(copy.deepcopy(SAMPLE), p)
    os.chmod(p, 0o664)
    model.save(copy.deepcopy(SAMPLE), p, atomic=True)
    assert stat.S_IMODE(p.stat().st_mode) == 0o664
    assert p.read_text(encoding="utf-8") == FIXTURE.read_text(encoding="utf-8")
    assert [x.name for x in tmp_path.iterdir()] == ["drawer.json"]  # no temp file left


def test_atomic_save_of_a_new_file_can_be_read_by_others(tmp_path: Path):
    p = tmp_path / "drawer.json"
    model.save(copy.deepcopy(SAMPLE), p, atomic=True)
    assert stat.S_IMODE(p.stat().st_mode) == 0o644


def test_a_failed_atomic_save_keeps_the_old_file_and_leaves_no_temp_file(tmp_path, monkeypatch):
    p = tmp_path / "drawer.json"
    model.save(copy.deepcopy(SAMPLE), p)
    before = p.read_text(encoding="utf-8")
    changed = copy.deepcopy(SAMPLE)
    changed["bins"].pop()

    def disk_full(*args):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", disk_full)
    with pytest.raises(OSError, match="disk full"):
        model.save(changed, p, atomic=True)
    assert p.read_text(encoding="utf-8") == before
    assert [x.name for x in tmp_path.iterdir()] == ["drawer.json"]
