"""Write the API's OpenAPI description to frontend/openapi.json, which the frontend's
types are generated from (`npm run api-types` in frontend/), and the made-up sample drawer
as `GET /api/drawer` returns it to frontend/src/test/sample-view.json, for the frontend's
tests. pytest fails until both are up to date.

    uv run python -m inventory.api.openapi [PATH]

`info.version` is replaced with a placeholder, so the file doesn't change with every
release; /api/openapi.json on a running app has the real version. Likewise the sample's
`read_at`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from ..config import REPO_ROOT, Config
from .app import create_app

DEFAULT_PATH = REPO_ROOT / "frontend" / "openapi.json"
UNVERSIONED = "see /api/health"
SAMPLE_DRAWER = REPO_ROOT / "tests" / "fixtures" / "sample-drawer.json"
SAMPLE_VIEW_PATH = REPO_ROOT / "frontend" / "src" / "test" / "sample-view.json"
SAMPLE_READ_AT = "2026-01-01T12:00:00+00:00"


def schema() -> dict[str, Any]:
    # The description doesn't depend on the drawer, so point it at a file that isn't there.
    app = create_app(Config(drawer_file=Path("/nonexistent/drawer.json")))
    spec = app.openapi()
    spec["info"]["version"] = UNVERSIONED
    return spec


def text() -> str:
    return json.dumps(schema(), indent=2, ensure_ascii=False) + "\n"


def sample_view_text() -> str:
    """The sample drawer as the API serves it: real derived facts for the frontend's tests."""
    from fastapi.testclient import TestClient

    with TestClient(create_app(Config(drawer_file=SAMPLE_DRAWER))) as client:
        response = client.get("/api/drawer")
    response.raise_for_status()
    view = response.json()
    view["read_at"] = SAMPLE_READ_AT
    return json.dumps(view, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    path = Path(args[0]) if args else DEFAULT_PATH
    path.write_text(text(), encoding="utf-8")
    print(f"wrote {path}")
    SAMPLE_VIEW_PATH.parent.mkdir(exist_ok=True)
    SAMPLE_VIEW_PATH.write_text(sample_view_text(), encoding="utf-8")
    print(f"wrote {SAMPLE_VIEW_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
