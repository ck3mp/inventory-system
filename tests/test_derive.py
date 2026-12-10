"""What to lift, what you can see from above, and what each level holds."""

import json

from inventory.layout import derive, model, validate
from tests.drawers import SAMPLE, tiny


def lift(data, code):
    return derive.lift_order(model.Drawer(data), code)


def assert_valid(data):
    assert [i for i in validate.check(data) if i.level == "error"] == []


# ---- what to lift ------------------------------------------------------------------------


def test_a_top_bin_needs_nothing_lifted():
    data = tiny([("A1", 2, 2, 1, 1, 1, 1)])
    assert lift(data, "A1") == []
    assert derive.reach_text([]) == "On top"


def test_a_stack_comes_off_top_first():
    data = tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 1, 1, 2), ("A3", 2, 2, 1, 1, 1, 3)])
    assert lift(data, "A1") == [["A3"], ["A2"]]
    assert derive.reach_text(lift(data, "A1")) == "Lift A3, then A2"
    assert derive.lift_first(lift(data, "A1")) == "lift A3, then A2 first"


def test_bins_side_by_side_on_top_come_off_in_one_round():
    # two 2x2s resting on one 4x2: either can come off first, so it isn't "A2, then A3"
    data = tiny([("A1", 4, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 1, 1, 2), ("A3", 2, 2, 1, 3, 1, 2)])
    assert_valid(data)
    assert lift(data, "A1") == [["A2", "A3"]]
    assert derive.reach_text(lift(data, "A1")) == "Lift A2 and A3"


def test_three_in_a_round_read_naturally():
    data = tiny(
        [
            ("A1", 6, 2, 1, 1, 1, 1),
            ("A2", 2, 2, 1, 1, 1, 2),
            ("A3", 2, 2, 1, 3, 1, 2),
            ("A4", 2, 2, 1, 5, 1, 2),
        ],
        grid=(6, 4, 4),
    )
    assert_valid(data)
    assert derive.reach_text(lift(data, "A1")) == "Lift A2, A3 and A4"


def test_a_bin_on_the_far_end_of_a_long_bin_has_to_come_off_too():
    # A3 (4x2) bridges A1 and A2; A4 sits on A3 above A2, not above A1. Lifting A1 means
    # lifting A3, and A4 has to come off A3 first. Looking only above A1 misses A4.
    data = tiny(
        [
            ("A1", 2, 2, 1, 1, 1, 1),
            ("A2", 2, 2, 1, 3, 1, 1),
            ("A3", 4, 2, 1, 1, 1, 2),
            ("A4", 2, 2, 1, 3, 1, 3),
        ]
    )
    assert_valid(data)
    assert model.Drawer(data).above("A1") == ["A3"]
    assert lift(data, "A1") == [["A4"], ["A3"]]
    assert derive.reach_text(lift(data, "A1")) == "Lift A4, then A3"


def test_codes_sort_by_category_then_number():
    key = derive.code_order(tiny([], categories="BA"))
    assert sorted(["A10", "A2", "B1", "B10", "B9"], key=key) == ["B1", "B9", "B10", "A2", "A10"]


# ---- the sample drawer -----------------------------------------------------------------


def test_derive_the_sample_drawer():
    d = derive.derive(SAMPLE)
    assert (d["drawer"]["cols"], d["drawer"]["rows"], d["drawer"]["levels"]) == (12, 8, 4)
    assert d["counts"]["bins"] == 36
    assert d["counts"]["placed"] == 35
    assert d["counts"]["unplaced"] == 1
    assert d["counts"]["on_top"] + d["counts"]["buried"] == 35
    assert d["volume"] == {"used": 201, "total": 384}
    assert d["free_cells"] == [[1, 5], [2, 5]]
    json.dumps(d)  # plain JSON values only


def test_bin_facts():
    bins = derive.derive(SAMPLE)["bins"]
    assert bins["X6"] == {"code": "X6", "placed": False, "lift": [], "reach": "No home yet"}

    m2 = bins["M2"]
    assert m2["lift"] == [["M4"], ["M3"]]
    assert m2["reach"] == "Lift M4, then M3"
    assert m2["on_top"] is False
    assert m2["carries"] == ["M3"]
    assert m2["visible"] == "none"
    assert m2["headroom"] == 0

    m1 = bins["M1"]  # the back half is under U1
    assert m1["visible"] == "part"
    assert m1["visible_cells"] == [[9, 1], [9, 2], [10, 1], [10, 2]]

    b3 = bins["B3"]  # a 2 x 1 bin, turned
    assert b3["rotated"] is True
    assert (b3["width"], b3["depth"]) == (1, 2)
    assert b3["cols"] == [b3["col"], b3["col"]]
    assert b3["rows"] == [b3["row"], b3["row"] + 1]

    e3 = bins["E3"]  # bridges two bins
    assert e3["sits_on"] == ["E1", "E2"]


def test_every_top_bin_is_fully_or_partly_visible_and_knows_its_headroom():
    d = derive.derive(SAMPLE)
    for f in d["bins"].values():
        if not f["placed"]:
            continue
        if not f["above"]:
            assert f["visible"] in ("all", "part")
            assert f["headroom"] == d["drawer"]["levels"] - f["levels"][1]
        else:
            assert f["headroom"] == 0


def test_level_views_list_each_bin_once_where_it_starts_and_where_it_passes_through():
    d = derive.derive(SAMPLE)
    for f in d["bins"].values():
        if not f["placed"]:
            continue
        first, last = f["levels"]
        for view in d["levels"]:
            starts = f["code"] in view["start"]
            passes = {"code": f["code"], "from": first} in view["pass"]
            assert starts == (view["level"] == first)
            assert passes == (first < view["level"] <= last)


def test_derive_still_works_when_the_drawer_breaks_the_rules():
    data = tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 2, 2, 1), ("A3", 1, 1, 1, 4, 4, 3)])
    assert [i for i in validate.check(data) if i.level == "error"]  # overlap, floating
    d = derive.derive(data)
    assert d["counts"]["placed"] == 3
