"""Every error the API sends has the same shape (schemas.ApiError):

    {"error": "stale", "detail": "The drawer has changed since you loaded it. ...",
     "etag": "..."}

| Status | error                  | When                                               |
|--------|------------------------|----------------------------------------------------|
| 404    | not_found              | no bin with that code                              |
| 409    | stale                  | If-Match isn't the drawer's ETag: reload           |
| 415    | unsupported_media_type | a body that isn't JSON                             |
| 422    | bad_input              | a request that doesn't make sense                  |
| 422    | invalid                | the change would break the drawer rules            |
| 422    | blocked                | bins are on top: `lift` says what to lift first    |
| 423    | read_only              | the file on disk breaks the rules                  |
| 428    | precondition_required  | a change without If-Match                          |
| 500    | save_failed            | a backup or the file couldn't be written           |
| 503    | unavailable            | the file is missing or can't be read               |
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from ..layout import ops
from .schemas import ErrorKind, issue
from .store import ReadOnly, SaveFailed, Stale, Unavailable


class ApiError(Exception):
    def __init__(self, http_status: int, error: ErrorKind, detail: str, **extra: Any) -> None:
        super().__init__(detail)
        self.http_status = http_status
        self.body = {"error": error, "detail": detail, **extra}


def status_of(snapshot: Any) -> dict[str, Any]:
    """A snapshot as schemas.DrawerStatus."""
    return {
        "path": str(snapshot.path),
        "state": snapshot.state,
        "detail": snapshot.detail,
        "errors": len(snapshot.errors),
        "warnings": len(snapshot.warnings),
        "summary": snapshot.summary(),
        "read_at": snapshot.read_at.isoformat(timespec="seconds"),
    }


def to_api_error(e: Exception) -> ApiError:
    """The response for an error from the store or from inventory.layout.ops."""
    match e:
        case ApiError():
            return e
        case Unavailable():
            detail = e.snapshot.detail or "The drawer file can't be read."
            return ApiError(503, "unavailable", detail, status=status_of(e.snapshot))
        case Stale():
            return ApiError(409, "stale", str(e), etag=e.etag)
        case ReadOnly():
            return ApiError(423, "read_only", str(e), issues=[issue(i) for i in e.issues])
        case SaveFailed():
            return ApiError(500, "save_failed", str(e))
        case ops.NotFound():
            return ApiError(404, "not_found", str(e))
        case ops.Blocked():
            return ApiError(422, "blocked", str(e), lift=e.lift)
        case ops.Invalid():
            lead = str(e).split("\n", 1)[0]
            return ApiError(422, "invalid", lead, issues=[issue(i) for i in e.issues])
        case ops.EditError():
            return ApiError(422, "bad_input", str(e))
    raise e


def register(app: FastAPI) -> None:
    async def handle(request: Request, e: Exception) -> JSONResponse:
        err = to_api_error(e)
        return JSONResponse(err.body, status_code=err.http_status)

    for kind in (ApiError, Unavailable, Stale, ReadOnly, SaveFailed, ops.EditError):
        app.add_exception_handler(kind, handle)

    async def bad_request(request: Request, e: Exception) -> JSONResponse:
        assert isinstance(e, RequestValidationError)
        issues = []
        for err in e.errors():
            where = ".".join(str(p) for p in err["loc"] if p != "body") or "body"
            issues.append({"level": "error", "code": where, "message": err["msg"]})
        body = {"error": "bad_input", "detail": "The request isn't valid.", "issues": issues}
        return JSONResponse(body, status_code=422)

    app.add_exception_handler(RequestValidationError, bad_request)
