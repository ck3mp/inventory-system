"""The structure of drawer.json, described once.

These models are the only description of the file's structure:

- the validator checks a file's shape with them (validate.check_shape), before the
  drawer rules;
- the API uses them in its OpenAPI description, so the frontend's types come from them;
- schema/drawer.schema.json is generated from them. After changing them, run
  `uv run python -m inventory.layout.document`; a test fails until the file matches.

Change the structure only together with a new `schema_version`, and update the tools and
the tests with it.

Every field says what it expects, in words (Expect), so a hand-edited file gets readable
errors, e.g. "size must be width, depth and height as positive whole numbers".
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema" / "drawer.schema.json"
CODE_PATTERN = r"^[A-Z][0-9]+$"
SPARES = "Z"  # the category for empty spare bins, the only ones that may have no usage


@dataclass(frozen=True)
class Expect:
    """What a field must be, for error messages: "<field> must be <text>"."""

    text: str


def expect(model: type[BaseModel], field: str) -> str:
    """The Expect text of one of a model's fields."""
    texts = [m.text for m in model.model_fields[field].metadata if isinstance(m, Expect)]
    return texts[-1]


def omittable(**schema: Any) -> Any:
    """A field that may be left out, but not set to null. The JSON schema leaves out its
    (None) default, and gets any extra keywords given, e.g. format="date"."""

    def fix(s: dict[str, Any]) -> None:
        s.pop("default", None)
        s.update(schema)

    return Field(default=None, json_schema_extra=fix)


Whole = Annotated[int, Field(ge=1), Expect("a positive whole number")]
Text = Annotated[str, Expect("text")]
TextList = Annotated[list[str], Expect("a list of text")]
Letter = Annotated[str, Field(pattern=r"^[A-Z]$"), Expect("a single capital letter")]
Colour = Annotated[str, Field(pattern=r"^#[0-9a-f]{6}$"), Expect("a colour like #a1b2c3")]


class Model(BaseModel):
    # Strict: "2" isn't a number and true isn't 1, as in JSON Schema.
    model_config = ConfigDict(extra="forbid", strict=True, populate_by_name=True)


class Grid(Model):
    cols: Whole
    rows: Whole
    levels: Whole


class DrawerInfo(Model):
    id: Annotated[
        str, Field(pattern=r"^[a-z0-9-]+$"), Expect("lower-case letters, digits and dashes")
    ]
    name: Text
    grid: Annotated[Grid, Expect("cols, rows and levels as positive whole numbers")]
    notes: Text = ""


class Category(Model):
    id: Annotated[Letter, Field(description="The letter codes start with, e.g. W")]
    name: Text
    fill: Annotated[Colour, Field(description="Background colour, e.g. #ffd9b3")]
    ink: Annotated[Colour, Field(description="Text and outline colour")] = omittable()


class UsageTier(Model):
    tier: Whole
    name: Text
    weight: Annotated[float, Field(ge=0), Expect("a number, 0 or more")]


class Size(Model):
    """In grid units, as measured. It doesn't change when a bin is turned."""

    width: Whole
    depth: Whole
    height: Whole


class Placement(Model):
    drawer: Annotated[
        Text, Field(description="The drawer's id; the first drawer when left out")
    ] = omittable()
    col: Annotated[Whole, Field(description="Left-most column the bin covers")]
    row: Annotated[Whole, Field(description="Front-most row the bin covers")]
    level: Annotated[Whole, Field(description="Level of the bin's base; 1 is the drawer floor")]
    rotated: Annotated[
        bool,
        Expect("true or false"),
        Field(description="Turned 90 degrees, so its width runs front to back"),
    ]


class Bin(Model):
    code: Annotated[
        str, Field(pattern=CODE_PATTERN), Expect("a category letter and a number, like W3")
    ]
    name: Text
    short_name: Text = ""
    contents: Text = ""
    category: Letter
    usage: Annotated[
        int | None,
        Expect("a whole number, or null for an empty spare"),
        Field(description="Usage tier; null only for empty spares"),
    ] = None
    size: Annotated[Size, Expect("width, depth and height as positive whole numbers")]
    compartments: Annotated[Whole | None, Expect("a positive whole number or null")] = None
    keywords: TextList = []
    placement: Annotated[
        Placement | None,
        Expect(
            "null, or col, row and level as positive whole numbers and rotated as true or false"
        ),
        Field(description="null when the bin has no home yet"),
    ]
    notes: Text = ""
    previous_codes: TextList = []


class Document(Model):
    """drawer.json: the drawers, the bins and where each bin sits. The stacking rules,
    which a schema can't express, are checked by inventory/layout/validate.py."""

    schema_version: Annotated[Literal[1], Expect("1")]
    updated: Annotated[str, Expect("a date as text, e.g. 2026-12-09")] = omittable(format="date")
    drawers: Annotated[list[DrawerInfo], Field(min_length=1), Expect("a list")]
    categories: Annotated[list[Category], Expect("a list")]
    usage_tiers: Annotated[list[UsageTier], Expect("a list")]
    bins: Annotated[list[Bin], Expect("a list")]


# The document's lists: the model of each item, and what to call one in messages.
LISTS: dict[str, tuple[type[Model], str]] = {
    "drawers": (DrawerInfo, "drawer"),
    "categories": (Category, "category"),
    "usage_tiers": (UsageTier, "tier"),
    "bins": (Bin, "bin"),
}


def json_schema() -> dict[str, Any]:
    """The JSON Schema for drawer.json, as written to schema/drawer.schema.json."""
    schema = Document.model_json_schema()
    schema["title"] = "Gridfinity drawer inventory"
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", **schema}


def schema_text() -> str:
    return json.dumps(json_schema(), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else SCHEMA_PATH
    path.write_text(schema_text(), encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
