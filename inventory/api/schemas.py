"""The API's request and response models.

They make up the OpenAPI description at /api/openapi.json, which the frontend's types are
generated from (frontend/openapi.json, frontend/src/api-types.ts). The document models
mirror schema/drawer.schema.json. GET /api/drawer sends the file as it is, without
checking it against them, so the models can't hide what's wrong with a broken file.

Request fields are strict: a number must be a JSON number, not text, and unknown fields
are refused. inventory.layout.ops checks the values themselves.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr

Positive = Annotated[StrictInt, Field(ge=1)]
# An optional field that may be left out but not sent as null (PATCH).
Omittable = Field(default=None, description="Leave out to keep the current value.")

DrawerState = Literal["ok", "invalid", "missing", "unreadable"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# ---- the drawer document ----------------------------------------------------------------


class Grid(Model):
    cols: int
    rows: int
    levels: int


class DrawerInfo(Model):
    id: str
    name: str
    grid: Grid
    notes: str = ""


class Category(Model):
    id: str = Field(description="The letter codes start with, e.g. W")
    name: str
    fill: str = Field(description="Background colour, e.g. #ffd9b3")
    ink: str | None = Field(default=None, description="Text and outline colour")


class UsageTier(Model):
    tier: int
    name: str
    weight: float


class Size(Model):
    """In grid units, as measured. It doesn't change when a bin is turned."""

    width: Positive
    depth: Positive
    height: Positive


class Placement(Model):
    drawer: str | None = None
    col: int = Field(description="Left-most column the bin covers")
    row: int = Field(description="Front-most row the bin covers")
    level: int = Field(description="Level of the bin's base; 1 is the drawer floor")
    rotated: bool = Field(description="Turned 90 degrees, so its width runs front to back")


class Bin(Model):
    code: str
    name: str
    short_name: str = ""
    contents: str = ""
    category: str
    usage: int | None = Field(default=None, description="Usage tier; null only for empty spares")
    size: Size
    compartments: int | None = None
    keywords: list[str] = []
    placement: Placement | None = Field(description="null when the bin has no home yet")
    notes: str = ""
    previous_codes: list[str] = []


class Document(Model):
    schema_version: int
    updated: str
    drawers: list[DrawerInfo]
    categories: list[Category]
    usage_tiers: list[UsageTier]
    bins: list[Bin]


# ---- derived data (inventory.layout.derive) ---------------------------------------------


class PlacedBinFacts(Model):
    code: str
    placed: Literal[True]
    col: int
    row: int
    level: int
    cols: tuple[int, int] = Field(description="First and last column")
    rows: tuple[int, int] = Field(description="First and last row")
    levels: tuple[int, int] = Field(description="First and last level")
    width: int = Field(description="As placed: a turned bin's width and depth swap")
    depth: int
    height: int
    rotated: bool
    sits_on: list[str]
    carries: list[str] = Field(description="Bins resting directly on this one")
    above: list[str] = Field(description="Bins over its squares, lowest first")
    below: list[str] = Field(description="Bins under its squares, highest first")
    lift: list[list[str]] = Field(description="What to lift to reach it, in rounds, top first")
    reach: str = Field(description='The lift as a sentence, e.g. "Lift W2, then W3"')
    on_top: bool
    visible_cells: list[tuple[int, int]] = Field(description="[col, row] seen from above")
    visible: Literal["all", "part", "none"]
    headroom: int = Field(description="Free levels above it; 0 if anything is over it")


class UnplacedBinFacts(Model):
    code: str
    placed: Literal[False]
    lift: list[list[str]]
    reach: str


class LevelPass(Model):
    code: str
    from_: int = Field(alias="from", description="The level the bin starts on")


class LevelView(Model):
    level: int
    start: list[str] = Field(description="Bins whose base is on this level")
    pass_: list[LevelPass] = Field(alias="pass", description="Taller bins passing through")


class DerivedDrawer(Model):
    id: str
    name: str
    cols: int
    rows: int
    levels: int


class Volume(Model):
    used: int
    total: int


class Counts(Model):
    bins: int
    placed: int
    unplaced: int
    on_top: int
    buried: int


class Derived(Model):
    drawer: DerivedDrawer
    bins: dict[str, PlacedBinFacts | UnplacedBinFacts]
    levels: list[LevelView]
    free_cells: list[tuple[int, int]] = Field(description="[col, row] of empty floor squares")
    volume: Volume
    counts: Counts


# ---- state, issues, errors --------------------------------------------------------------


class Issue(Model):
    level: Literal["error", "warning"]
    code: str = Field(description='The bin or part it is about, e.g. "W3" or "drawer 1"')
    message: str


class Summary(Model):
    bins: int
    placed: int
    unplaced: int
    volume_used: int
    volume_total: int
    free_cells: int
    grid: Grid


class DrawerStatus(Model):
    path: str
    state: DrawerState
    detail: str | None
    errors: int
    warnings: int
    summary: Summary | None
    read_at: str = Field(description="When the file was last loaded")


class Health(Model):
    status: Literal["ok"]
    version: str
    drawer: DrawerStatus


class DrawerView(Model):
    etag: str
    state: DrawerState
    detail: str | None
    read_at: str
    issues: list[Issue]
    summary: Summary | None
    document: Document = Field(description="The file as it is, even when it breaks the rules")
    derived: Derived | None = Field(description="null when the file is too broken to read")


ErrorKind = Literal[
    "not_found",
    "stale",
    "bad_input",
    "invalid",
    "blocked",
    "read_only",
    "unavailable",
    "precondition_required",
    "unsupported_media_type",
    "save_failed",
]


class ApiError(Model):
    """Every error the API sends, apart from 404 for an unknown path."""

    error: ErrorKind
    detail: str
    issues: list[Issue] = Field(default=[], description="invalid, read_only and bad_input")
    lift: list[list[str]] = Field(default=[], description="blocked: what to lift first")
    etag: str | None = Field(default=None, description="stale: the current ETag")
    status: DrawerStatus | None = Field(default=None, description="unavailable")


# ---- requests ---------------------------------------------------------------------------


class PlacementIn(Model):
    col: Positive
    row: Positive
    level: Positive
    rotated: StrictBool = False
    drawer: StrictStr | None = None


class AddBin(Model):
    name: StrictStr
    category: StrictStr
    size: Size
    usage: StrictInt | None = Field(description="Usage tier; null only for an empty spare")
    short_name: StrictStr | None = Field(
        default=None, description="About 15 characters; defaults to the start of the name"
    )
    contents: StrictStr = ""
    compartments: Positive | None = None
    keywords: list[StrictStr] = []
    notes: StrictStr = ""
    code: StrictStr | None = Field(default=None, description="Defaults to the next free code")
    placement: PlacementIn | None = None
    slide_under: StrictStr | None = Field(
        default=None, description="A top bin with the same footprint to slide under"
    )


class BinUpdate(Model):
    """Only the fields to change. A new category gives the bin a new code."""

    name: Annotated[StrictStr, Omittable]
    short_name: Annotated[StrictStr, Omittable]
    contents: Annotated[StrictStr, Omittable]
    keywords: Annotated[list[StrictStr], Omittable]
    compartments: Annotated[Positive | None, Omittable]
    usage: Annotated[StrictInt | None, Omittable]
    notes: Annotated[StrictStr, Omittable]
    category: Annotated[StrictStr, Omittable]
    size: Annotated[Size, Omittable]


class MoveBin(Model):
    """A new placement, or a top bin to slide under: one of the two."""

    placement: PlacementIn | None = None
    slide_under: StrictStr | None = None


class SuggestRequest(Model):
    """A new bin's size, usage and category, or `move` with an existing bin's code."""

    size: Size | None = None
    usage: StrictInt | None = None
    category: StrictStr | None = None
    move: StrictStr | None = None
    top: Annotated[StrictInt, Field(ge=1, le=100)] = 5
    all: StrictBool = Field(default=False, description="Every valid spot, best first")


# ---- responses to changes and questions -------------------------------------------------


class Change(Model):
    dry_run: bool
    saved: bool = Field(description="false for a dry run, or a change that changed nothing")
    summary: str = Field(description='The change log line, e.g. "moved X4 to col 10, ..."')
    steps: list[str] = Field(description="What to do in the real drawer")
    renamed: dict[str, str] = Field(description="Old code to new code")
    warnings: list[Issue]
    etag: str = Field(description="The drawer's ETag afterwards")
    code: str | None = Field(description="The bin's code afterwards; null for renumber, delete")
    bin: Bin | None = Field(description="The bin afterwards; null for renumber, delete")


class SpotPlacement(Model):
    col: int
    row: int
    level: int
    rotated: bool


class Spot(Model):
    kind: Literal["place", "slide_under"]
    placement: SpotPlacement
    sits_on: list[str]
    covers: list[str] = Field(description="Visible bins it would cover")
    lifts: str | None = Field(description="slide_under: the bin that goes back on top")
    score: float = Field(description="Lower is better")
    score_parts: dict[str, float]
    reason: str = Field(description='e.g. "cols 9-10, rows 1-2, level 2: on top of M1 Fuses"')


class Suggestions(Model):
    spots: list[Spot]


class Validation(Model):
    valid: bool
    issues: list[Issue]


def issue(i: Any) -> dict[str, str]:
    """A validate.Issue as JSON."""
    return {"level": i.level, "code": i.code, "message": i.message}
