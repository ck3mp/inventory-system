"""Write the API's OpenAPI description to frontend/openapi.json, which the frontend's
types are generated from (`npm run api-types` in frontend/).

    uv run python -m inventory.api.openapi [PATH]

`info.version` is replaced with a placeholder, so the file doesn't change with every
release; /api/openapi.json on a running app has the real version.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from ..config import Config
from ..layout import model
from .app import create_app

DEFAULT_PATH = model.REPO_ROOT / "frontend" / "openapi.json"
UNVERSIONED = "see /api/health"


def schema() -> dict[str, Any]:
    # The description doesn't depend on the drawer, so point it at a file that isn't there.
    app = create_app(Config(drawer_file=Path("/nonexistent/drawer.json")))
    spec = app.openapi()
    spec["info"]["version"] = UNVERSIONED
    return spec


def text() -> str:
    return json.dumps(schema(), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    path = Path(args[0]) if args else DEFAULT_PATH
    path.write_text(text(), encoding="utf-8")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
