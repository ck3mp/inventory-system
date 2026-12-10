"""The FastAPI app: the JSON API under /api, and the built frontend everywhere else.

Run it through `inventory serve`. uvicorn's --reload mode calls `create_app()`
with no arguments, so it reads the configuration itself. Run one worker only: the
drawer is held in memory, with one lock for writes and one set of live-update
subscribers.
"""

from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import __version__
from ..config import Config
from . import errors, routes
from .store import DrawerStore

log = logging.getLogger("api")

# Python's own table lacks the font type, and the slim image has no /etc/mime.types to
# fill the gap, so the app's Inter font would go out as text/plain.
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/manifest+json", ".webmanifest")

COMPRESS_FROM_BYTES = 1024  # anything smaller isn't worth compressing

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

    store = DrawerStore(cfg.drawer_file, cfg.backups, retention_days=cfg.backup_retention_days)

    app = FastAPI(
        title="Inventory",
        version=__version__,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
        # One schema per model, used by requests and responses alike, so the
        # frontend's generated types have plain names.
        separate_input_output_schemas=False,
    )
    app.state.store = store
    # The drawer's JSON and the built pages, scripts and styles go out gzipped: about a
    # third of the size. The middleware leaves alone what wouldn't gain, such as the
    # fonts, and the live updates, which are a stream.
    app.add_middleware(GZipMiddleware, minimum_size=COMPRESS_FROM_BYTES)
    # Requests naming any other host are refused, which stops DNS rebinding. Added last,
    # so it runs first.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(cfg.allowed_hosts))
    errors.register(app)
    app.include_router(routes.router)
    _mount_frontend(app, cfg.static_dir)
    return app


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
        # Every path that isn't a file in the build is a page of the single-page app.
        file = _file_in(root, path) if path else None
        return FileResponse(file or index, headers={"Cache-Control": "no-cache"})


def _file_in(root: Path, path: str) -> Path | None:
    """The file at `path` under `root`. None if there isn't one, if the path leads
    outside `root`, or if no file could have that path (a null byte, a name too long)."""
    try:
        candidate = (root / path).resolve()
        if candidate.is_relative_to(root) and candidate.is_file():
            return candidate
    except (OSError, ValueError):
        pass
    return None
