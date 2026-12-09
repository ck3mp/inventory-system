"""The FastAPI app: the JSON API under /api, and the built frontend everywhere else.

Run it through `inventory serve`. uvicorn's --reload mode calls `create_app()`
with no arguments, so it reads the configuration itself. Run one worker only: the
drawer is held in memory, with one lock for writes and one set of live-update
subscribers.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import __version__
from ..config import Config
from . import errors, routes
from .store import DrawerStore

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

    store = DrawerStore(cfg.drawer_file, cfg.backups, retention_days=cfg.backup_retention_days)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Requests check the file as well, but the watcher is what tells live-update
        # subscribers about an outside edit.
        watcher = asyncio.create_task(store.watch(cfg.watch_interval_s))
        try:
            yield
        finally:
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher

    app = FastAPI(
        title="Inventory",
        version=__version__,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
        lifespan=lifespan,
        # One schema per model, used by requests and responses alike, so the
        # frontend's generated types have plain names.
        separate_input_output_schemas=False,
    )
    app.state.cfg = cfg
    app.state.store = store
    # Requests naming any other host are refused, which stops DNS rebinding.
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
        candidate = (root / path).resolve()
        if path and candidate.is_relative_to(root) and candidate.is_file():
            return FileResponse(candidate, headers={"Cache-Control": "no-cache"})
        # Every other path is a page of the single-page app.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
