# inventory-system

> Built with the assistance of [Claude](https://www.anthropic.com/claude), Anthropic's AI
> model: the layout rules and the first print pack in Claude chats, and the web app in
> Claude Code (Claude Opus 5.5).

Where everything is in a stacked Gridfinity drawer, and what to lift to get it.

Bins in a Gridfinity drawer stack up to four high, so finding something often means
lifting other bins first. This project keeps a record of every bin: what's in it, its
size, how often it's used and exactly where it sits (column, row and level). It checks
that the layout obeys the stacking rules, suggests good homes for new bins, and tells you
what to lift to reach any bin.

**Status:** the drawer rules and command-line tools are done. A self-hosted web app is
being built on top of them: a drawer map, search that tells you what to lift, adding and
moving bins with suggestions, a printable pack, and a design that works on an iPhone. It
will run in Docker on a home NAS. See [docs/SPEC.md](docs/SPEC.md) for the plan.

## The drawer file

Everything about the drawer lives in one JSON file, `drawer.json`, checked against
[schema/drawer.schema.json](schema/drawer.schema.json) and the rules in
[docs/LAYOUT_RULES.md](docs/LAYOUT_RULES.md). It is data, not code, so it is not in this
repository. The tools look for it in this order:

1. `--file PATH`
2. the `DRAWER_FILE` environment variable
3. `data/drawer.json` in the checkout (ignored by git)

To try everything without a drawer of your own, use the made-up sample:
`DRAWER_FILE=tests/fixtures/sample-drawer.json`.

## Quick start

The project is managed with [uv](https://docs.astral.sh/uv/):

```sh
uv sync                                      # dev environment in .venv
export DRAWER_FILE=tests/fixtures/sample-drawer.json
uv run python -m inventory.layout.validate
uv run pytest
```

`inventory.layout` uses only the Python standard library, so the tools also run from a
plain checkout with nothing installed: `python3 -m inventory.layout.validate`.

## Finding a home for a new bin

```sh
uv run python -m inventory.layout.suggest --size 2x2x1 --usage 2 --category U
uv run python -m inventory.layout.edit --dry-run add --name "USB-C cables" --contents "Short USB-C cables" \
    --category U --size 2x2x1 --usage 2 --at 9,1,2
```

`suggest` ranks every valid spot: on the floor, on top of a stack, or slid under a busier
bin. Busy bins go at the front and on top. `edit` refuses to save anything that breaks the
rules, and also moves, removes, deletes and renumbers bins; run it with `--help` for
details.

## Grid

Columns run left to right, rows run back from the front, and levels run up from the
drawer floor, all starting at 1. The front of the drawer is at the bottom of every map.

## Development

```sh
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
```

Tests use small hand-built drawers and the made-up sample drawer; nothing in the test
suite reads a real `drawer.json`. Notable changes are recorded in
[CHANGELOG.md](CHANGELOG.md). Add an entry under *Unreleased* with each change, and move
it under a version heading when tagging. The version lives only in `pyproject.toml`. The
release steps are in [CLAUDE.md](CLAUDE.md).

`main` is protected against deletion and force-pushes; every change goes through a pull
request.
