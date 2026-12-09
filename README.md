# Inventory system

Where everything is in the Gridfinity drawer, and what to lift to get it.

- `data/drawer.json` holds the drawer and all 69 bins: what's in each, its size, how
  often it's used, and exactly where it sits (column, row, level).
- `tools/layout/` checks the layout against the stacking rules, suggests homes for new
  bins and makes safe edits.
- `docs/SPEC.md` describes the web app to build on top of this.

## Quick start
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m tools.layout.validate
python -m pytest -q
```

## Finding a home for a new bin
```bash
python -m tools.layout.suggest --size 2x2x1 --usage 2 --category U
python -m tools.layout.edit add --name "USB-C cables" --contents "Short USB-C cables" \
    --category U --size 2x2x1 --usage 2 --at 10,5,4
```
`edit` refuses to save anything that breaks the rules in `docs/LAYOUT_RULES.md`.

## Grid
Columns 1–20 run left to right, rows 1–10 run from the front, and levels 1–4 run up from the drawer floor.
