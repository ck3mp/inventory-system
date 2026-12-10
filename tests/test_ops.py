"""Changes to the drawer: each returns a checked copy, or says why it can't be made."""

import copy

import pytest

from inventory.layout import ops, validate
from tests.drawers import SAMPLE, bin_, tiny


@pytest.fixture(autouse=True)
def fixed_date(monkeypatch):
    monkeypatch.setattr(ops, "today", lambda: "2026-12-10")


def stack():
    """A1 on the floor with A2 on it; A3 alone; B1 with no home; room to the right."""
    return tiny(
        [
            ("A1", 2, 2, 1, 1, 1, 1),
            ("A2", 2, 2, 1, 1, 1, 2),
            ("A3", 2, 2, 1, 3, 1, 1),
            ("B1", 2, 2, 1, 1, 3, None),
        ]
    )


def codes(data):
    return sorted(b["code"] for b in data["bins"])


# ---- every change ------------------------------------------------------------------------


def test_the_original_is_never_changed():
    data = stack()
    before = copy.deepcopy(data)
    ops.move_bin(data, "A2", placement={"col": 3, "row": 1, "level": 2})
    ops.update_bin(data, "A3", {"category": "B"})
    ops.renumber(data)
    ops.delete_bin(data, "A2")
    assert data == before


def test_a_change_is_checked_and_dated():
    change = ops.update_bin(stack(), "A3", {"notes": "spare cables"})
    assert change.data["updated"] == "2026-12-10"
    assert [i for i in validate.check(change.data) if i.level == "error"] == []
    assert [w.code for w in change.warnings] == ["B1"]  # no home yet: a warning, not an error


def test_an_unknown_bin_is_not_found():
    for change in (
        lambda d: ops.move_bin(d, "Q9", placement={"col": 1, "row": 1, "level": 1}),
        lambda d: ops.update_bin(d, "Q9", {"notes": "x"}),
        lambda d: ops.unplace_bin(d, "Q9"),
        lambda d: ops.delete_bin(d, "Q9"),
    ):
        with pytest.raises(ops.NotFound, match="There is no bin Q9"):
            change(stack())


# ---- add ---------------------------------------------------------------------------------


def test_add_a_bin_on_the_floor():
    change = ops.add_bin(
        stack(),
        name="Spare fuses",
        category="A",
        size="2x2x1",
        usage=3,
        keywords="fuses, spares",
        placement={"col": 3, "row": 3, "level": 1},
    )
    new = bin_(change.data, "A4")
    assert new["keywords"] == ["fuses", "spares"]
    assert new["short_name"] == "Spare fuses"
    assert new["placement"] == {"drawer": "main", "col": 3, "row": 3, "level": 1, "rotated": False}
    assert change.summary == "added A4 Spare fuses at cols 3\u20134, rows 3\u20134, level 1"
    assert change.steps == ["Put A4 on the drawer floor at cols 3\u20134, rows 3\u20134, level 1"]


def test_the_short_name_defaults_to_the_start_of_the_name():
    # its first 15 characters: the length the spec and the Add form suggest for one
    change = ops.add_bin(
        stack(), name="Assorted M3 machine screws", category="A", size="1x1x1", usage=2
    )
    assert bin_(change.data, "A4")["short_name"] == "Assorted M3 mac"


def test_add_a_bin_on_top_of_another():
    spot = {"col": 3, "row": 1, "level": 2}
    change = ops.add_bin(
        stack(), name="Glue", category="A", size=(2, 2, 1), usage=2, placement=spot
    )
    assert change.steps == ["Put A4 on top of A3"]


def test_add_a_bin_with_no_home():
    change = ops.add_bin(stack(), name="Tape", category="B", size="1x1x1", usage=4)
    assert bin_(change.data, "B2")["placement"] is None
    assert change.summary == "added B2 Tape, with no home yet"
    assert change.steps == []


def test_slide_a_new_bin_under_a_top_bin():
    change = ops.add_bin(
        stack(), name="Rarely used", category="A", size="2x2x1", usage=4, slide_under="A2"
    )
    assert bin_(change.data, "A4")["placement"]["level"] == 2
    assert bin_(change.data, "A2")["placement"]["level"] == 3
    assert change.steps == ["Lift A2 out", "Put A4 in its place", "Put A2 back on top"]


def test_a_new_code_skips_numbers_used_before():
    data = stack()
    bin_(data, "A3")["previous_codes"] = ["A7"]  # an old label still says A7
    change = ops.add_bin(data, name="New", category="A", size="1x1x1", usage=2)
    assert "A8" in codes(change.data)


def test_add_refuses_a_code_that_is_taken_or_malformed():
    with pytest.raises(ops.EditError, match="A1 already exists"):
        ops.add_bin(stack(), name="x", category="A", size="1x1x1", usage=2, code="A1")
    with pytest.raises(ops.EditError, match="isn't a code"):
        ops.add_bin(stack(), name="x", category="A", size="1x1x1", usage=2, code="a1")


def test_add_refuses_bad_values():
    base = {"name": "x", "category": "A", "size": "1x1x1", "usage": 2}
    for change, message in [
        ({"name": "  "}, "needs a name"),
        ({"category": "Q"}, "Unknown category 'Q'"),
        ({"size": "1x1"}, "size must be"),
        ({"size": {"width": 0, "depth": 1, "height": 1}}, "positive whole numbers"),
        ({"usage": 7}, "usage must be one of 1, 2, 3, 4"),
        ({"usage": "2"}, "usage must be one of"),
        ({"compartments": 0}, "compartments must be"),
        ({"keywords": 3}, "keywords must be"),
        ({"placement": {"col": 1, "row": 1}}, "level must be a positive whole number"),
        ({"placement": {"col": 1, "row": 1, "level": 1, "rotated": "no"}}, "rotated must be"),
        ({"placement": {"col": 1, "row": 1, "level": 1}, "slide_under": "A2"}, "not both"),
    ]:
        with pytest.raises(ops.EditError, match=message):
            ops.add_bin(stack(), **{**base, **change})


def test_add_refuses_a_spot_that_breaks_the_rules():
    with pytest.raises(ops.Invalid) as e:
        spot = {"col": 1, "row": 1, "level": 1}
        ops.add_bin(stack(), name="x", category="A", size="2x2x1", usage=2, placement=spot)
    assert "That would break the drawer rules" in str(e.value)
    assert any("overlaps" in i.message for i in e.value.issues)


# ---- edit --------------------------------------------------------------------------------


def test_edit_fields():
    change = ops.update_bin(
        stack(), "A3", {"name": "Cables", "usage": 1, "compartments": 4, "keywords": ["usb"]}
    )
    a3 = bin_(change.data, "A3")
    fields = (a3["name"], a3["usage"], a3["compartments"], a3["keywords"])
    assert fields == ("Cables", 1, 4, ["usb"])
    assert change.summary == "updated A3: name, usage, compartments, keywords"


def test_edit_only_the_editable_fields():
    for field in ("placement", "code", "previous_codes", "colour"):
        with pytest.raises(ops.EditError, match="can't be changed here"):
            ops.update_bin(stack(), "A3", {field: None})


def test_a_new_category_gives_a_new_code_and_keeps_the_old_one():
    change = ops.update_bin(stack(), "A3", {"category": "B"})
    assert change.renamed == {"A3": "B2"}  # B1 is taken, so B2
    b2 = bin_(change.data, "B2")
    assert b2["category"] == "B"
    assert b2["previous_codes"] == ["A3"]
    assert "A3" not in codes(change.data)
    assert change.steps == ["Relabel A3 as B2"]
    assert change.summary == "updated A3: category (now B2)"


def test_a_new_size_is_checked_like_any_move():
    with pytest.raises(ops.Invalid, match="outside the drawer"):
        ops.update_bin(stack(), "A3", {"size": "3x2x1"})  # A3 is at cols 3-4 of 4
    change = ops.update_bin(stack(), "A3", {"size": "2x2x2"})  # taller is fine: nothing on it
    assert bin_(change.data, "A3")["size"] == {"width": 2, "depth": 2, "height": 2}


def test_making_a_bin_taller_under_another_breaks_the_rules():
    with pytest.raises(ops.Invalid, match="overlaps"):
        ops.update_bin(stack(), "A1", {"size": "2x2x2"})  # A2 sits on it


# ---- move, unplace, delete ---------------------------------------------------------------


def test_move_a_bin():
    change = ops.move_bin(stack(), "A2", placement={"col": 3, "row": 1, "level": 2})
    assert change.summary == "moved A2 to cols 3\u20134, rows 1\u20132, level 2"
    assert change.steps == ["Take A2 out", "Put A2 on top of A3"]


def test_move_a_bin_that_has_no_home_yet():
    change = ops.move_bin(stack(), "B1", placement={"col": 3, "row": 3, "level": 1})
    assert change.steps == ["Put B1 on the drawer floor at cols 3\u20134, rows 3\u20134, level 1"]


def test_moving_a_bin_to_where_it_is_changes_nothing():
    data = stack()
    for same in (
        {"col": 1, "row": 1, "level": 2},
        {"col": 1, "row": 1, "level": 2, "rotated": False, "drawer": "main"},
    ):
        change = ops.move_bin(data, "A2", placement=same)
        assert (change.summary, change.steps) == ("no change to A2", [])
        assert change.data == {**data, "updated": "2026-12-10"}
    # the file may leave the drawer out of a placement; that's the same place too
    del bin_(data, "A2")["placement"]["drawer"]
    change = ops.move_bin(data, "A2", placement={"col": 1, "row": 1, "level": 2})
    assert change.summary == "no change to A2"
    assert "drawer" not in bin_(change.data, "A2")["placement"]


def test_turning_a_bin_where_it_stands_is_a_move():
    data = tiny([("A1", 2, 1, 1, 1, 1, 1)])
    change = ops.move_bin(data, "A1", placement={"col": 1, "row": 1, "level": 1, "rotated": True})
    assert change.summary == "moved A1 to col 1, rows 1\u20132, level 1, turned"


def test_move_a_turned_bin():
    data = tiny([("A1", 2, 1, 1, 1, 1, 1)])
    change = ops.move_bin(data, "A1", placement={"col": 4, "row": 1, "level": 1, "rotated": True})
    assert change.summary == "moved A1 to col 4, rows 1\u20132, level 1, turned"


def test_slide_a_bin_under_the_one_it_sits_on():
    # A2 sits on A1; sliding A2 under A1 swaps them
    change = ops.move_bin(stack(), "A2", slide_under="A1")
    assert bin_(change.data, "A2")["placement"]["level"] == 1
    assert bin_(change.data, "A1")["placement"]["level"] == 2
    assert change.steps == [
        "Take A2 out",
        "Lift A1 out",
        "Put A2 in its place",
        "Put A1 back on top",
    ]


def test_slide_under_needs_a_top_bin_with_the_same_footprint():
    with pytest.raises(ops.Blocked, match="A1 isn't a top bin") as e:
        ops.move_bin(stack(), "A3", slide_under="A1")
    assert e.value.blocking == ["A2"]
    data = tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 1, 1, 1, 3, 1, 1)])
    with pytest.raises(ops.EditError, match="footprints must match"):
        ops.move_bin(data, "A2", slide_under="A1")
    with pytest.raises(ops.EditError, match="can't slide under itself"):
        ops.move_bin(stack(), "A2", slide_under="A2")
    with pytest.raises(ops.EditError, match="B1 has no home"):
        ops.move_bin(stack(), "A3", slide_under="B1")


def test_a_bin_with_bins_on_top_cant_be_moved_removed_or_deleted():
    for verb, change in (
        ("move", lambda d: ops.move_bin(d, "A1", placement={"col": 3, "row": 3, "level": 1})),
        ("remove", lambda d: ops.unplace_bin(d, "A1")),
        ("delete", lambda d: ops.delete_bin(d, "A1")),
    ):
        with pytest.raises(ops.Blocked) as e:
            change(stack())
        assert str(e.value) == f"Can't {verb} A1 while bins are on top: lift A2 first."
        assert e.value.lift == [["A2"]]


def test_blocked_lists_everything_to_lift_in_order():
    data = tiny(
        [
            ("A1", 2, 2, 1, 1, 1, 1),
            ("A2", 2, 2, 1, 3, 1, 1),
            ("A3", 4, 2, 1, 1, 1, 2),
            ("A4", 2, 2, 1, 3, 1, 3),
        ]
    )
    with pytest.raises(ops.Blocked, match="lift A4, then A3 first") as e:
        ops.delete_bin(data, "A1")
    assert e.value.blocking == ["A4", "A3"]


def test_unplace_keeps_the_bin():
    change = ops.unplace_bin(stack(), "A2")
    assert bin_(change.data, "A2")["placement"] is None
    assert change.steps == ["Take A2 out"]
    with pytest.raises(ops.EditError, match="already has no home"):
        ops.unplace_bin(stack(), "B1")


def test_delete_removes_the_bin():
    change = ops.delete_bin(stack(), "A2")
    assert "A2" not in codes(change.data)
    assert change.summary == "deleted A2 A2"
    assert ops.delete_bin(stack(), "B1").steps == []  # nothing to take out


# ---- renumber ------------------------------------------------------------------------------


def test_renumber_front_to_back_and_keep_the_old_codes():
    data = tiny(
        [
            ("A5", 1, 1, 1, 1, 1, 1),  # front left
            ("A2", 1, 1, 1, 1, 3, 1),  # further back
            ("A9", 1, 1, 1, 2, 1, 1),  # front, next column
            ("A1", 1, 1, 1, 1, 1, None),  # no home: last
        ]
    )
    change = ops.renumber(data)
    assert change.renamed == {"A5": "A1", "A9": "A2", "A2": "A3", "A1": "A4"}
    assert bin_(change.data, "A3")["previous_codes"] == ["A2"]
    assert change.steps[0] == "Relabel A5 as A1"
    assert change.summary.startswith("renumbered 4 bins: A5 \u2192 A1")


def test_renumbering_twice_changes_nothing_the_second_time():
    once = ops.renumber(copy.deepcopy(SAMPLE)).data
    again = ops.renumber(once)
    assert again.renamed == {}
    assert again.summary == "renumbered: nothing changed"


# ---- a file that already breaks the rules ---------------------------------------------------


def test_a_drawer_that_breaks_the_rules_cant_be_changed():
    """Not even by the move that would put it right: the app is read-only for such a
    file (see DrawerStore.apply), and the rules library says the same."""
    data = tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 2, 2, 1), ("A3", 1, 1, 1, 4, 4, 1)])
    apart = {"col": 3, "row": 3, "level": 1}
    for change in (
        lambda: ops.move_bin(data, "A2", placement=apart),
        lambda: ops.update_bin(data, "A3", {"notes": "x"}),
        lambda: ops.add_bin(data, name="x", category="A", size="1x1x1", usage=2),
        lambda: ops.unplace_bin(data, "A2"),
        lambda: ops.delete_bin(data, "A2"),
        lambda: ops.renumber(data),
    ):
        with pytest.raises(ops.Invalid, match="already breaks the rules") as refused:
            change()
        assert [str(i) for i in refused.value.issues] == [
            "ERROR   A2    overlaps A1 at col 2, row 2, level 1"
        ]


def test_a_badly_shaped_file_is_refused_before_anything_else():
    data = stack()
    data["bins"][0]["size"] = "2x2x1"
    with pytest.raises(ops.Invalid, match="already breaks the rules"):
        ops.update_bin(data, "A3", {"notes": "x"})
