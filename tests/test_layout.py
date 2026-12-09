"""Tests for the layout rules, suggestions and edits. Run with: uv run pytest

Two kinds of drawer are used, and never the real drawer.json (that is data, kept
out of git):
  * tiny(): a 4 x 4 x 4 drawer built by hand for one rule at a time
  * tests/fixtures/sample-drawer.json: a made-up 12 x 8 x 4 drawer with stacks,
    turned bins, a partly hidden bin, free squares and a bin with no home
"""

import copy
from pathlib import Path

import pytest

from inventory.layout import model, suggest, validate

FIXTURE = Path(__file__).parent / "fixtures" / "sample-drawer.json"
SAMPLE = model.load(FIXTURE)


def tiny(bins):
    """A 4 x 4 x 4 drawer with the given bins: (code, w, d, h, col, row, level)."""
    return {
        "schema_version": 1,
        "drawers": [{"id": "main", "name": "t", "grid": {"cols": 4, "rows": 4, "levels": 4}}],
        "categories": [{"id": "A", "name": "A", "fill": "#ffffff", "ink": "#000000"}],
        "usage_tiers": [
            {"tier": t, "name": str(t), "weight": w}
            for t, w in [(1, 10), (2, 4), (3, 1.5), (4, 0.5)]
        ],
        "bins": [
            {
                "code": c,
                "name": c,
                "category": "A",
                "usage": 2,
                "size": {"width": w, "depth": d, "height": h},
                "placement": {"drawer": "main", "col": x, "row": y, "level": z, "rotated": False},
            }
            for c, w, d, h, x, y, z in bins
        ],
    }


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
    assert dr.reach("M2") == "Lift M4, then M3"
    assert dr.sits_on("M4") == ["M3"]
    assert sorted(dr.sits_on("E3")) == ["E1", "E2"]  # bridges two bins
    assert dr.reach("B1") == "On top"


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
    with pytest.raises(ValueError, match="M3, M4 on top"):
        suggest.suggest(SAMPLE, (2, 3, 2), 4, "M", move="M2")


# ---- loading and saving ----------------------------------------------------------------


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
