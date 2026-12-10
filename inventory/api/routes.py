"""The JSON API under /api. Each endpoint is a thin wrapper over inventory.layout.

Changes need `If-Match` with the drawer's ETag (from GET /api/drawer), and a body, if
any, sent as JSON. If-Match isn't a header a page may send to another site without the
browser asking this server first, and this server allows no other sites, so other web
pages can't quietly change the drawer. `?dry_run=1` checks a change without saving it,
and needs no If-Match.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent

from .. import __version__
from ..layout import derive, improve, model, ops, suggest, validate
from . import schemas
from .errors import ApiError, status_of
from .schemas import issue
from .store import DrawerStore, ReadOnly, Unavailable

# Every 422 is an ApiError, never FastAPI's own validation error shape (see errors.py).
router = APIRouter(prefix="/api", responses={422: {"model": schemas.ApiError}})

ALL_SPOTS = 1_000_000  # `all: true`: more than any drawer has
RETRY_MS = 2000  # how soon a browser reconnects to /api/events after losing it


def _errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    return {s: {"model": schemas.ApiError} for s in statuses}


CHANGE_ERRORS = _errors(404, 409, 415, 422, 423, 428, 500, 503)


def store_of(request: Request) -> DrawerStore:
    store: DrawerStore = request.app.state.store
    return store


Store = Annotated[DrawerStore, Depends(store_of)]


@dataclass(frozen=True)
class Write:
    if_match: str | None
    dry_run: bool


def write(
    if_match: Annotated[
        str | None,
        Header(description="The drawer's ETag, from GET /api/drawer. Not needed for a dry run."),
    ] = None,
    dry_run: Annotated[bool, Query(description="Check the change without saving it")] = False,
) -> Write:
    if if_match is None and not dry_run:
        raise ApiError(
            428,
            "precondition_required",
            "Send If-Match with the drawer's ETag, so a change can't overwrite one you "
            "haven't seen.",
        )
    return Write(_etag(if_match) if if_match is not None else None, dry_run)


WriteArgs = Annotated[Write, Depends(write)]


def json_body(request: Request) -> None:
    kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if not (kind == "application/json" or kind.endswith("+json")):
        raise ApiError(
            415, "unsupported_media_type", "Send the body as JSON (Content-Type: application/json)."
        )


JSON_BODY = [Depends(json_body)]


# ---- reading ----------------------------------------------------------------------------


@router.get("/health", response_model=schemas.Health)
def health(store: Store) -> dict[str, Any]:
    """The app is up, with the drawer as it was last read. The file isn't checked, so
    Docker's health check leaves the NAS alone; `GET /api/drawer` checks it. A missing or
    broken drawer file is reported here, but doesn't make the app unhealthy: it stays up
    to say so."""
    return {"status": "ok", "version": __version__, "drawer": status_of(store.snapshot)}


@router.get(
    "/drawer",
    response_class=JSONResponse,
    responses={
        200: {"model": schemas.DrawerView, "description": "The drawer, with an ETag header"},
        304: {"description": "Unchanged since the ETag in If-None-Match"},
        **_errors(503),
    },
)
def drawer(
    store: Store,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """The whole document, its issues, and everything derived from it: per bin what it
    sits on, what's above and below it, what to lift to reach it and how much shows;
    level views, free squares, volume and counts. The file is checked first, so an
    outside edit shows on the next request."""
    snap = store.current()
    if snap.document is None or snap.etag is None:
        raise Unavailable(snap)
    etag = f'"{snap.etag}"'
    headers = {"ETag": etag, "Cache-Control": "no-cache"}
    if if_none_match is not None and _matches(if_none_match, snap.etag):
        return Response(status_code=304, headers=headers)
    body = {
        "etag": snap.etag,
        "state": snap.state,
        "detail": snap.detail,
        "read_at": snap.read_at.isoformat(timespec="seconds"),
        "issues": [issue(i) for i in snap.issues],
        "summary": snap.summary(),
        "document": snap.document,
        "derived": store.derived(snap),
    }
    return JSONResponse(body, headers=headers)


@router.get("/events", response_class=EventSourceResponse)
async def events(store: Store) -> AsyncIterator[ServerSentEvent]:
    """Live updates, as server-sent events:

    - `ready` on connecting: `{"etag", "state"}`. Fetch the drawer again if the ETag
      isn't the one you have; a dropped connection reconnects after 2 seconds.
    - `changed` when the app changes the drawer, with `source` `app` and `summary` the
      change log line; or when a request notices that the file was replaced (a hand edit
      or a restored backup), with `source` `outside`. The file isn't watched, so that
      shows once something reads the drawer, such as a page reload. Data: `{"etag", "state",
      "source", "summary", "at"}`.
    - a `: ping` comment every 15 seconds, so proxies keep the connection open.
    """
    queue = store.subscribe()
    try:
        snap = store.snapshot
        yield ServerSentEvent(
            event="ready", data={"etag": snap.etag, "state": snap.state}, retry=RETRY_MS
        )
        while (event := await queue.get()) is not None:  # None: the app is stopping
            yield ServerSentEvent(event="changed", data=event.to_dict())
    finally:
        store.unsubscribe(queue)


# ---- changing bins ----------------------------------------------------------------------


@router.post(
    "/bins", response_model=schemas.Change, responses=CHANGE_ERRORS, dependencies=JSON_BODY
)
def add_bin(body: schemas.AddBin, args: WriteArgs, store: Store, response: Response) -> Any:
    """Add a bin: at a placement, slid under a top bin, or with neither (no home yet)."""
    fields = body.model_dump(exclude_none=True, exclude={"usage"})
    before: set[str] = set()

    def change(data: dict[str, Any]) -> ops.Change:
        before.update(b["code"] for b in data["bins"])
        return ops.add_bin(data, usage=body.usage, **fields)

    def new_code(c: ops.Change) -> str | None:
        added = {b["code"] for b in c.data["bins"]} - before
        return added.pop() if len(added) == 1 else None

    return _apply(store, args, change, response, new_code)


@router.patch(
    "/bins/{code}", response_model=schemas.Change, responses=CHANGE_ERRORS, dependencies=JSON_BODY
)
def update_bin(
    code: str, body: schemas.BinUpdate, args: WriteArgs, store: Store, response: Response
) -> Any:
    """Change any of: name, short name, contents, keywords, compartments, usage, notes,
    category and size. A new category gives the bin a new code, and keeps the old one in
    its previous codes."""
    changes = body.model_dump(exclude_unset=True)
    return _apply(
        store,
        args,
        lambda data: ops.update_bin(data, code, changes),
        response,
        lambda c: c.renamed.get(code, code),
    )


@router.post(
    "/bins/{code}/move",
    response_model=schemas.Change,
    responses=CHANGE_ERRORS,
    dependencies=JSON_BODY,
)
def move_bin(
    code: str, body: schemas.MoveBin, args: WriteArgs, store: Store, response: Response
) -> Any:
    """Move a bin to a new placement, or slide it under a top bin with the same footprint.
    A bin with others on top can't move until they do."""
    placement = body.placement.model_dump(exclude_none=True) if body.placement else None
    return _apply(
        store,
        args,
        lambda data: ops.move_bin(data, code, placement=placement, slide_under=body.slide_under),
        response,
        lambda c: code,
    )


@router.post("/bins/{code}/unplace", response_model=schemas.Change, responses=CHANGE_ERRORS)
def unplace_bin(code: str, args: WriteArgs, store: Store, response: Response) -> Any:
    """Take a bin out of the drawer but keep it, with no home."""
    return _apply(store, args, lambda data: ops.unplace_bin(data, code), response, lambda c: code)


@router.delete("/bins/{code}", response_model=schemas.Change, responses=CHANGE_ERRORS)
def delete_bin(code: str, args: WriteArgs, store: Store, response: Response) -> Any:
    """Delete a bin."""
    return _apply(store, args, lambda data: ops.delete_bin(data, code), response, lambda c: None)


@router.post("/renumber", response_model=schemas.Change, responses=CHANGE_ERRORS)
def renumber(args: WriteArgs, store: Store, response: Response) -> Any:
    """Number each category front to back. `renamed` is the old to new mapping; old codes
    are kept in previous codes. Try it with `?dry_run=1` first."""
    return _apply(store, args, ops.renumber, response, lambda c: None)


# ---- questions ----------------------------------------------------------------------------


@router.post(
    "/suggest",
    response_model=schemas.Suggestions,
    responses=_errors(404, 415, 422, 423, 503),
    dependencies=JSON_BODY,
)
def suggest_spots(body: schemas.SuggestRequest, store: Store) -> Any:
    """Ranked places for a new bin (`size`, `usage`, `category`) or an existing one
    (`move`), best first: the top 5, `top` of them, or `all`. `all` lists every valid
    spot, which is how the app shows where a bin can go while placing it by hand."""
    snap = store.current()
    if snap.document is None:
        raise Unavailable(snap)
    if snap.errors:
        raise ReadOnly(snap.errors)
    data = snap.document
    if body.move is not None:
        b = next((x for x in data["bins"] if x["code"] == body.move), None)
        if b is None:
            raise ops.NotFound(body.move)
        s = b["size"]
        size, usage, category = (s["width"], s["depth"], s["height"]), b.get("usage"), b["category"]
        dr = model.Drawer(data)
        if body.move in dr.placed and (rounds := derive.lift_order(dr, body.move)):
            text = derive.reach_text(rounds)
            raise ops.Blocked(f"{body.move} has bins on top of it: {_lower(text)} first.", rounds)
    else:
        if body.size is None or body.category is None:
            raise ops.EditError("Give a size and a category, or move with a bin's code.")
        cats = [c["id"] for c in data["categories"]]
        if body.category not in cats:
            raise ops.EditError(
                f"Unknown category {body.category!r}; use one of {', '.join(cats)}."
            )
        tiers = sorted(t["tier"] for t in data["usage_tiers"])
        if body.usage is not None and body.usage not in tiers:
            raise ops.EditError(f"usage must be one of {', '.join(map(str, tiers))}.")
        size = (body.size.width, body.size.depth, body.size.height)
        usage, category = body.usage, body.category
    top = ALL_SPOTS if body.all else body.top
    spots = suggest.suggest(data, size, usage, category, move=body.move, top=top)
    dr = model.Drawer(data)
    return {"spots": [{**s.to_dict(), "reason": s.describe(dr)} for s in spots]}


@router.get("/improve", response_model=schemas.Improvement, responses=_errors(423, 503))
def improve_layout(store: Store) -> Any:
    """Moves that would make the layout better, biggest gain first, and the drawer's total
    (lower is better) by the scoring that ranks suggestions. A move's gain is how much the
    total falls. Apply one with `POST /api/bins/{code}/move`, then ask again: several bins
    can want the same spot. Bins with others on top aren't listed until those move."""
    snap = store.current()
    if snap.document is None or snap.etag is None:
        raise Unavailable(snap)
    if snap.errors:
        raise ReadOnly(snap.errors)
    total, moves = improve.improve(snap.document)
    dr = model.Drawer(snap.document)
    return {
        "etag": snap.etag,
        "total": round(total.total, 2),
        "parts": {k: round(v, 2) for k, v in total.parts.items()},
        "moves": [m.to_dict(dr) for m in moves],
    }


@router.post("/validate", response_model=schemas.Validation, dependencies=JSON_BODY)
def validate_document(
    document: Annotated[Any, Body(description="A whole drawer.json")],
) -> Any:
    """Check a document against the schema and the layout rules. Nothing is saved."""
    issues = validate.check(document)
    return {
        "valid": not any(i.level == "error" for i in issues),
        "issues": [issue(i) for i in issues],
    }


# ---- helpers ------------------------------------------------------------------------------


def _apply(
    store: DrawerStore,
    args: Write,
    change: Callable[[dict[str, Any]], ops.Change],
    response: Response,
    code_after: Callable[[ops.Change], str | None],
) -> dict[str, Any]:
    applied = store.apply(change, if_match=args.if_match, dry_run=args.dry_run)
    c = applied.change
    code = code_after(c)
    b = next((x for x in c.data["bins"] if x["code"] == code), None) if code else None
    response.headers["ETag"] = f'"{applied.etag}"'
    return {
        "dry_run": args.dry_run,
        "saved": applied.saved,
        "summary": c.summary,
        "steps": c.steps,
        "renamed": c.renamed,
        "warnings": [issue(i) for i in c.warnings],
        "etag": applied.etag,
        "code": code,
        "bin": b,
    }


def _etag(value: str) -> str:
    """`"abc"`, `W/"abc"` or `abc` -> `abc`."""
    return value.strip().removeprefix("W/").strip('"')


def _matches(if_none_match: str, etag: str) -> bool:
    tags = [_etag(t) for t in if_none_match.split(",")]
    return "*" in tags or etag in tags


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:]
