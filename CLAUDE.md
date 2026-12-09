# CLAUDE.md

Inventory system for a stacked Gridfinity drawer. It's a web app to be built in this repo
(see `docs/SPEC.md`). Data and layout rules are already done.

## Read first
- `docs/SPEC.md`: what to build, the API and the definition of done.
- `docs/LAYOUT_RULES.md`: coordinates, stacking rules, placement scoring and codes.
- `docs/reference/print/*.png`: how the maps and print pages should look.

## Source of truth
`data/drawer.json`, checked against `schema/drawer.schema.json` plus the rules in
`tools/layout/validate.py`. The owner also edits it from Claude chats, so:
- Never change its structure without bumping `schema_version` and updating the schema, the
  tools and the tests together.
- Save it only through `tools.layout.model.save` so the formatting stays stable.
- Never commit a `drawer.json` that fails `python -m tools.layout.validate`.

## Commands
```bash
python -m tools.layout.validate                      # check the drawer (exit 1 on errors)
python -m tools.layout.suggest --size 2x2x1 --usage 2 --category U
python -m tools.layout.suggest --move X4
python -m tools.layout.edit --dry-run add --name "USB-C cables" --category U --size 2x2x1 --usage 2 --at 10,5,4
python -m tools.layout.edit move X4 --slide-under E5
python -m tools.layout.edit renumber
python -m tools.claude.render_canvas /tmp/print --plain   # reference print pages as plain HTML
python -m pytest -q
```
Dev dependencies: `pip install -r requirements-dev.txt`. `tools/layout` itself must stay
standard-library only.

## Conventions
- Columns 1–20 left to right, rows 1–10 from the front, levels 1–4 from the floor. The
  front of the drawer is at the bottom of every map.
- Say "level" for height. Avoid "layer" in the UI except for "Level map".
- British English in the UI.
- The backend imports `tools.layout` and never copies the rules. If the frontend needs
  rule logic, call the API.
- Add tests with small hand-built drawers (see `tests/test_layout.py::tiny`) for any rule
  or placement change.

## Layout of the repo
```
data/drawer.json            the drawer and every bin
schema/drawer.schema.json   JSON Schema for it
tools/layout/               model, validate, suggest, edit (CLI and library)
tools/claude/               helpers Claude chats use to refresh the claude.ai sheet and print canvas
docs/                       spec, layout rules, reference print renders
tests/                      pytest
```
The app code goes in `backend/` and `frontend/`, unless the spec work decides otherwise.
