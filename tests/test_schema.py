import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]


def test_sample_drawer_matches_schema():
    schema = json.loads((ROOT / "schema" / "drawer.schema.json").read_text(encoding="utf-8"))
    data = json.loads(
        (ROOT / "tests" / "fixtures" / "sample-drawer.json").read_text(encoding="utf-8")
    )
    jsonschema.validate(data, schema)
