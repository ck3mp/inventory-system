"""Tests for the layout rules, suggestions and edits. Run with: python -m pytest -q"""
import copy
import json
from pathlib import Path

import pytest

from tools.layout import model, suggest, validate

DATA = model.load()


def tiny(bins):
    """A 4 x 4 x 4 drawer with the given bins: (code, w, d, h, col, row, level)."""
    return {
        "schema_version": 1,
        "drawers": [{"id": "main", "name": "t", "grid": {"cols": 4, "rows": 4, "levels": 4}}],
        "categories": [{"id": "A", "name": "A", "fill": "#ffffff", "ink": "#000000"}],
        "usage_tiers": [{"tier": t, "name": str(t), "weight": w} for t, w in [(1, 10), (2, 4), (3, 1.5), (4, 0.5)]],
        "bins": [{"code": c, "name": c, "category": "A", "usage": 2, "size": {"width": w, "depth": d, "height": h},
                  "placement": {"drawer": "main", "col": x, "row": y, "level": z, "rotated": False}}
                 for c, w, d, h, x, y, z in bins],
    }


def errors(data):
    return [i for i in validate.check(data) if i.level == "error"]


def test_current_drawer_is_valid():
    assert errors(DATA) == []


def test_current_drawer_numbers():
    dr = model.Drawer(DATA)
    assert len(DATA["bins"]) == 69
    assert dr.volume_used() == 688
    assert len(dr.free_cells()) == 2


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
    assert errors(tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 3, 1, 1), ("A3", 4, 2, 1, 1, 1, 2)])) == []


def test_bin_spanning_a_long_bin_across_its_width_is_fine():
    # a 2x2 across the middle of a 2x4 rests on both long edges
    assert errors(tiny([("A1", 2, 4, 1, 1, 1, 1), ("A2", 2, 2, 1, 1, 2, 2)])) == []


def test_too_tall_is_rejected():
    assert errors(tiny([("A1", 1, 1, 3, 1, 1, 1), ("A2", 1, 1, 2, 1, 1, 4)]))


def test_suggestions_are_valid_and_match_hand_choices():
    for code, size, usage, cat, expect in [("X4", (4, 2, 1), 4, "X", ("slide_under", "E5")),
                                           ("U8", (2, 2, 1), 2, "U", ("place", ["N7"]))]:
        d = copy.deepcopy(DATA)
        for b in d["bins"]:
            if b["code"] == code:
                b["placement"] = None
            if code == "X4" and b["code"] == "E5":
                b["placement"]["level"] = 1  # the jumper leads sat on the floor before the laces went under them
        assert errors(d) == []
        spots = suggest.suggest(d, size, usage, cat, top=5)
        best = spots[0]
        assert best.kind == expect[0]
        assert (best.lifts if best.kind == "slide_under" else best.sits_on) == expect[1]
        for s in spots:
            dd = copy.deepcopy(d)
            target = next(b for b in dd["bins"] if b["code"] == code)
            target["placement"] = {"drawer": "main", "col": s.col, "row": s.row, "level": s.level, "rotated": s.rotated}
            if s.kind == "slide_under":
                lifted = next(b for b in dd["bins"] if b["code"] == s.lifts)
                lifted["placement"]["level"] += size[2]
            assert errors(dd) == [], s


def test_cannot_move_a_bin_that_supports_others():
    with pytest.raises(ValueError):
        suggest.suggest(DATA, (2, 2, 3), 4, "U", move="U5")


def test_save_round_trips(tmp_path: Path):
    p = tmp_path / "drawer.json"
    model.save(copy.deepcopy(DATA), p)
    assert json.loads(p.read_text()) == json.loads((model.DEFAULT_PATH).read_text())
