"""The drawer's score and the moves that would lower it (F9 in docs/SPEC.md)."""

import copy

import pytest

from inventory.layout import improve, model, validate
from tests.drawers import SAMPLE, bin_, tiny


def errors(data):
    return [i for i in validate.check(data) if i.level == "error"]


def test_score_adds_up_each_bins_parts():
    # A2 sits on A1, both used regularly (weight 4), in the front two rows.
    s = improve.score(tiny([("A1", 2, 2, 1, 1, 1, 1), ("A2", 2, 2, 1, 1, 1, 2)]))
    assert s.bins["A1"] == {"front": 4.0, "hidden": 32.0, "apart": 0.0, "height": 0.0}
    assert s.bins["A2"] == {"front": 4.0, "hidden": 0.0, "apart": 0.0, "height": 0.1}
    assert s.total == pytest.approx(40.1)
    assert s.hidden == {"A1"}


def test_apart_is_the_distance_to_the_nearest_bin_in_the_same_category():
    data = tiny([("A1", 1, 1, 1, 1, 1, 1), ("A2", 1, 1, 1, 4, 1, 1), ("B1", 1, 1, 1, 2, 1, 1)])
    s = improve.score(data)
    assert s.bins["A1"]["apart"] == pytest.approx(0.6 * 3)
    assert s.bins["B1"]["apart"] == 0.0  # alone in its category


def test_a_busy_bin_at_the_back_moves_to_the_front():
    data = tiny([("A1", 1, 1, 1, 2, 4, 1)])
    _, moves = improve.improve(data)
    assert [m.code for m in moves] == ["A1"]
    m = moves[0]
    assert (m.spot.row, m.spot.level) == (1, 1)
    assert m.gain == pytest.approx(4 * 3)
    assert m.why[0] == "3 rows nearer the front"
    assert m.change.steps[0] == "Take A1 out"


def test_moving_a_bin_off_another_uncovers_it():
    data = tiny([("A1", 2, 2, 1, 1, 1, 1), ("B1", 2, 2, 1, 1, 1, 2)])
    _, moves = improve.improve(data)
    m = next(m for m in moves if m.code == "B1")
    assert m.spot.level == 1
    assert m.gain == pytest.approx(32.1)  # A1 is on top again, and B1 is a level lower
    assert m.why == ["uncovers A1", "a lower stack"]


def test_a_rarely_used_bin_slides_under_a_busy_one():
    # A2 (rarely used) is at the back, and the only other room is under A1 (most used).
    data = tiny(
        [("A1", 2, 2, 1, 1, 1, 1), ("B1", 2, 2, 4, 1, 3, 1), ("A2", 2, 2, 1, 1, 5, 1)],
        grid=(2, 6, 4),
    )
    bin_(data, "A1")["usage"] = 1
    bin_(data, "A2")["usage"] = 4
    total, moves = improve.improve(data)
    m = next(m for m in moves if m.code == "A2")
    assert (m.spot.kind, m.spot.lifts) == ("slide_under", "A1")
    assert m.change.steps == [
        "Take A2 out",
        "Lift A1 out",
        "Put A2 in its place",
        "Put A1 back on top",
    ]
    assert improve.score(m.change.data).total == pytest.approx(total.total - m.gain)


def test_a_drawer_already_at_its_best_has_no_moves():
    total, moves = improve.improve(tiny([("A1", 1, 1, 1, 1, 1, 1)]))
    assert moves == []
    assert total.total == pytest.approx(4 * 0.5)


def test_small_gains_are_left_out():
    # One rarely used bin a row from the front: moving it gains 0.5, not worth lifting.
    data = tiny([("A1", 1, 1, 1, 1, 2, 1)])
    bin_(data, "A1")["usage"] = 4
    assert improve.improve(data)[1] == []


def test_bins_with_others_on_top_are_not_listed():
    _, moves = improve.improve(SAMPLE)
    dr = model.Drawer(SAMPLE)
    assert moves
    for m in moves:
        assert not dr.above(m.code), m.code


def test_every_move_in_the_sample_is_valid_and_lowers_the_total_by_its_gain():
    total, moves = improve.improve(SAMPLE)
    assert total.total == pytest.approx(511.75)
    assert [m.gain for m in moves] == sorted((m.gain for m in moves), reverse=True)
    for m in moves:
        assert m.gain >= improve.MIN_GAIN
        assert errors(m.change.data) == [], m.code
        assert improve.score(m.change.data).total == pytest.approx(total.total - m.gain), m.code
        assert m.total == pytest.approx(total.total - m.gain)


def test_improve_never_changes_the_drawer_it_is_given():
    data = copy.deepcopy(SAMPLE)
    improve.improve(data)
    assert data == SAMPLE


def test_a_drawer_that_breaks_the_rules_has_no_moves():
    data = copy.deepcopy(SAMPLE)
    bin_(data, "B1")["placement"]["level"] = 4  # floating
    with pytest.raises(ValueError, match="Fix the drawer data first"):
        improve.improve(data)
