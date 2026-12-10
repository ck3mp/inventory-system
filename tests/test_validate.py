"""The validator's shape check: the document models and the JSON Schema generated from
them (schema/drawer.schema.json) agree, and a badly hand-edited file gets errors, never a
crash."""

import copy
import json
from pathlib import Path

import jsonschema
import pytest

from inventory.layout import document, validate
from tests.drawers import SAMPLE, tiny

SCHEMA = json.loads(
    (Path(__file__).resolve().parents[1] / "schema" / "drawer.schema.json").read_text(
        encoding="utf-8"
    )
)
SCHEMA_CHECK = jsonschema.Draft202012Validator(SCHEMA)


def schema_errors(data):
    return list(SCHEMA_CHECK.iter_errors(data))


def broken(change):
    """A copy of the sample with one hand edit."""
    data = copy.deepcopy(SAMPLE)
    change(data)
    return data


def first_bin(data):
    return data["bins"][0]


def placed_bin(data):
    return next(b for b in data["bins"] if b["placement"])


BROKEN = {
    "size as text": lambda d: first_bin(d).update(size="2x2x1"),
    "width as text": lambda d: first_bin(d)["size"].update(width="2"),
    "width zero": lambda d: first_bin(d)["size"].update(width=0),
    "width a fraction": lambda d: first_bin(d)["size"].update(width=1.5),
    "height missing": lambda d: first_bin(d)["size"].pop("height"),
    "extra size field": lambda d: first_bin(d)["size"].update(weight=3),
    "col as text": lambda d: placed_bin(d)["placement"].update(col="3"),
    "level zero": lambda d: placed_bin(d)["placement"].update(level=0),
    "rotated as text": lambda d: placed_bin(d)["placement"].update(rotated="yes"),
    "rotated missing": lambda d: placed_bin(d)["placement"].pop("rotated"),
    "placement missing": lambda d: first_bin(d).pop("placement"),
    "placement a list": lambda d: first_bin(d).update(placement=[1, 1, 1]),
    "code lower case": lambda d: first_bin(d).update(code="w1"),
    "code a number": lambda d: first_bin(d).update(code=7),
    "name missing": lambda d: first_bin(d).pop("name"),
    "usage as text": lambda d: first_bin(d).update(usage="2"),
    "usage true": lambda d: first_bin(d).update(usage=True),
    "keywords as text": lambda d: first_bin(d).update(keywords="cables, usb"),
    "compartments zero": lambda d: first_bin(d).update(compartments=0),
    "unknown bin field": lambda d: first_bin(d).update(colour="red"),
    "bin not an object": lambda d: d["bins"].append("W99"),
    "bins not a list": lambda d: d.update(bins={}),
    "bins missing": lambda d: d.pop("bins"),
    "no drawers": lambda d: d.update(drawers=[]),
    "grid cols zero": lambda d: d["drawers"][0]["grid"].update(cols=0),
    "drawer id with spaces": lambda d: d["drawers"][0].update(id="main drawer"),
    "colour in capitals": lambda d: d["categories"][0].update(fill="#FFFFFF"),
    "negative weight": lambda d: d["usage_tiers"][0].update(weight=-1),
    "schema version 2": lambda d: d.update(schema_version=2),
    "unknown top-level field": lambda d: d.update(owner="me"),
    "updated a number": lambda d: d.update(updated=20261209),
}

STILL_FINE = {
    "no home": lambda d: first_bin(d).update(placement=None),
    "empty spare with no usage": lambda d: first_bin(d).update(usage=None),
    "no compartments": lambda d: first_bin(d).update(compartments=None),
    "no optional fields": lambda d: [
        first_bin(d).pop(k, None)
        for k in ("short_name", "contents", "keywords", "notes", "previous_codes", "usage")
    ],
    "placement without a drawer": lambda d: placed_bin(d)["placement"].pop("drawer"),
    "category without ink": lambda d: d["categories"][0].pop("ink", None),
}


@pytest.mark.parametrize("name", BROKEN)
def test_a_badly_shaped_file_fails_both_checks(name):
    data = broken(BROKEN[name])
    assert schema_errors(data), "the schema should reject this too"
    issues = validate.check(data)  # must not raise
    assert issues
    assert all(i.level == "error" for i in issues)


@pytest.mark.parametrize("name", STILL_FINE)
def test_allowed_variations_pass_both_shape_checks(name):
    data = broken(STILL_FINE[name])
    assert schema_errors(data) == []
    assert validate.check_shape(data) == []


def test_the_error_says_which_bin_and_what_is_wrong():
    data = broken(lambda d: first_bin(d)["size"].update(width="2"))
    code = first_bin(data)["code"]
    assert [str(i) for i in validate.check(data)] == [
        f"ERROR   {code:5} size must be width, depth and height as positive whole numbers"
    ]


def test_a_file_that_is_not_an_object_is_an_error():
    for data in ([], "drawer", 3, None):
        assert [i.message for i in validate.check(data)] == ["the file must hold a JSON object"]


WEIRD = [None, "", "x", 0, -1, 1.5, True, [], {}, [1], {"a": 1}]


@pytest.mark.parametrize("field", list(document.Bin.model_fields))
def test_no_value_in_any_bin_field_makes_the_check_crash(field):
    for value in WEIRD:
        data = copy.deepcopy(SAMPLE)
        placed_bin(data)[field] = value
        validate.check(data)  # must not raise
        placed_bin(data).pop(field)
        validate.check(data)


@pytest.mark.parametrize("field", ["schema_version", "drawers", "categories", "usage_tiers"])
def test_no_value_in_any_top_level_field_makes_the_check_crash(field):
    for value in WEIRD:
        data = copy.deepcopy(SAMPLE)
        data[field] = value
        validate.check(data)
        if isinstance(value, list):
            data[field] = [value, value]
            validate.check(data)


def test_unknown_drawer_is_an_error():
    data = tiny([("A1", 1, 1, 1, 1, 1, 1)])
    data["bins"][0]["placement"]["drawer"] = "shed"
    assert [i.message for i in validate.check(data)] == ["unknown drawer 'shed'"]


def test_only_empty_spares_may_have_no_usage():
    data = tiny([("A1", 1, 1, 1, 1, 1, 1)])
    data["bins"][0]["usage"] = None
    [issue] = [i for i in validate.check(data) if i.level == "error"]
    assert issue.message == (
        "needs a usage, one of [1, 2, 3, 4]: only empty spares (category Z) have none"
    )


@pytest.mark.parametrize("usage", [None, 1, 4])
def test_an_empty_spare_may_have_no_usage_or_a_known_one(usage):
    data = tiny([("Z1", 1, 1, 1, 1, 1, 1)], categories="AZ")
    data["bins"][0]["usage"] = usage
    assert validate.check(data) == []


@pytest.mark.parametrize("code", ["A1", "Z1"])
def test_a_usage_has_to_be_one_of_the_drawers_tiers(code):
    # an empty spare too: nothing else would say that its usage means nothing
    data = tiny([(code, 1, 1, 1, 1, 1, 1)], categories="AZ")
    data["bins"][0]["usage"] = 99
    assert [str(i) for i in validate.check(data)] == [
        f"ERROR   {code}    usage must be one of [1, 2, 3, 4]"
    ]
