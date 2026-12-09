"""The FastAPI app: the JSON API under /api, and the built frontend everywhere else.

Run it through `inventory serve`. uvicorn's --reload mode calls `create_app()`
with no arguments, so it reads the configuration itself.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import __version__
from ..config import Config
from .drawer import DrawerSnapshot, read_drawer

log = logging.getLogger("api")

NO_FRONTEND_HTML = """<!doctype html>
<html lang="en"><meta charset="utf-8"><title>Inventory</title>
<body style="font-family: system-ui, sans-serif; margin: 3rem; line-height: 1.5">
<h1>Inventory</h1>
<p>The API is running, but the frontend hasn't been built. Run <code>npm run build</code>
in <code>frontend/</code>, or use <code>npm run dev</code> during development.</p>
<p><a href="/api/health">/api/health</a> · <a href="/api/docs">/api/docs</a></p>
</body></html>
"""


def create_app(cfg: Config | None = None) -> FastAPI:
    if cfg is None:
        from ..cli import setup_logging

        cfg = Config.from_env()
        setup_logging(cfg)

    app = FastAPI(
        title="Inventory",
        version=__version__,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    app.state.cfg = cfg
    # Requests naming any other host are refused, which stops DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(cfg.allowed_hosts))
    drawer_file = cfg.drawer_file

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        """The process is up. The drawer file's state is reported, but a missing
        or invalid file doesn't make the app unhealthy: it stays up to say so."""
        return {"status": "ok", "version": __version__, "drawer": _status(read_drawer(drawer_file))}

    @app.get("/api/drawer")
    def drawer(request: Request) -> Response:
        snap = read_drawer(drawer_file)
        if snap.document is None:
            return JSONResponse(_status(snap), status_code=503)
        etag = f'"{snap.etag}"'
        headers = {"ETag": etag, "Cache-Control": "no-cache"}
        if _matches(request.headers.get("if-none-match"), etag):
            return Response(status_code=304, headers=headers)
        body = {
            "etag": snap.etag,
            "state": snap.state,
            "detail": snap.detail,
            "issues": [_issue(i) for i in snap.issues],
            "summary": snap.summary(),
            "document": snap.document,
        }
        return JSONResponse(body, headers=headers)

    _mount_frontend(app, cfg.static_dir)
    return app


def _status(snap: DrawerSnapshot) -> dict[str, Any]:
    return {
        "path": str(snap.path),
        "state": snap.state,
        "detail": snap.detail,
        "errors": len(snap.errors),
        "warnings": len(snap.warnings),
        "summary": snap.summary(),
        "read_at": snap.read_at.isoformat(timespec="seconds"),
    }


def _issue(i: Any) -> dict[str, str]:
    return {"level": i.level, "code": i.code, "message": i.message}


def _matches(if_none_match: str | None, etag: str) -> bool:
    if not if_none_match:
        return False
    tags = [t.strip().removeprefix("W/") for t in if_none_match.split(",")]
    return "*" in tags or etag in tags


class _ImmutableStatic(StaticFiles):
    """Vite puts a content hash in every file name under assets/, so a given
    name never changes and browsers can keep it for a year."""

    def file_response(self, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


def _mount_frontend(app: FastAPI, static_dir: Path | None) -> None:
    if static_dir is None or not (static_dir / "index.html").is_file():

        @app.get("/", include_in_schema=False)
        def no_frontend() -> HTMLResponse:
            return HTMLResponse(NO_FRONTEND_HTML)

        return

    root = static_dir.resolve()
    index = root / "index.html"
    if (root / "assets").is_dir():
        app.mount("/assets", _ImmutableStatic(directory=root / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        candidate = (root / path).resolve()
        if path and candidate.is_relative_to(root) and candidate.is_file():
            return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
        # Every other path is a page of the single-page app.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
