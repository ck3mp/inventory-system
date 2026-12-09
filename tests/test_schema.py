import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]


def test_drawer_json_matches_schema():
    schema = json.loads((ROOT / "schema" / "drawer.schema.json").read_text())
    data = json.loads((ROOT / "data" / "drawer.json").read_text())
    jsonschema.validate(data, schema)
