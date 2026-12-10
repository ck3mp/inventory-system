"""schema/drawer.schema.json is generated from the document models (inventory.layout.document)
and must match them; the sample drawer matches both."""

import json
from typing import get_origin

import jsonschema

from inventory.layout import document
from tests.drawers import FIXTURE


def test_the_schema_file_is_up_to_date():
    assert document.SCHEMA_PATH.read_text(encoding="utf-8") == document.schema_text(), (
        "schema/drawer.schema.json is out of date: run `uv run python -m inventory.layout.document`"
    )


def test_sample_drawer_matches_the_schema_and_the_models():
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    jsonschema.validate(data, document.json_schema())
    document.Document.model_validate(data)


def test_every_field_says_what_it_expects():
    """Error messages read "<field> must be <what it expects>", so every field needs one."""
    models = [document.Document, document.Size, document.Placement, document.Grid]
    models += [m for m, _ in document.LISTS.values()]
    for model in models:
        for field in model.model_fields:
            assert document.expect(model, field), f"{model.__name__}.{field}"


def test_every_list_in_the_document_has_a_label():
    fields = document.Document.model_fields.items()
    lists = {name for name, info in fields if get_origin(info.annotation) is list}
    assert lists == set(document.LISTS)
