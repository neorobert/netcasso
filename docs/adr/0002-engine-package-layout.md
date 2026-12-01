# 0002: Engine as a `src/` package with a data-in/data-out API

Status: accepted 2026-12-01 (Phase 3 approval).

## Context
The engine is a set of scripts: `sys.path` inserts, assets found through `__file__`, `main(argv)`
with `sys.exit`, results reported with `print`, captures read from paths, an unused
`.layout.json` cache, and a spec modified in place by the renderers. The server needs to call it
in-process. CLAUDE.md forbids rewriting the renderers and requires identical goldens.

## Options
- **Flat package at the repo root** (`netcasso/`). Simpler paths, but tests can import the source
  tree instead of the installed package, which hides missing package data.
- **`src/` layout, setuptools, `importlib.resources`.** Tests run against the installed package.
  This is the layout the Python Packaging User Guide recommends.
- **Keep scripts and call them as subprocesses.** Rejected by O1 (about 1.2 s of process start
  per call).

## Decision
`src/netcasso/` with the engine modules moved unchanged into `engine/` (relative imports, no
`sys.path`), `resources.py` as the single asset locator, and `api.py` with functions that take a
spec dict or captures and return dataclasses. They deep-copy their input, never print, exit or
touch paths. `cli.py` is the only place with argparse, `print` and exit codes. The old script
paths become thin shims. `.layout.json` is dropped and `--no-cache` is an accepted no-op.
Outputs are written with `newline="\n"`. Migration in ten steps (phase-3 doc, 3.4). The only
regeneration of an existing golden is `import-dc-lldp`, at the importer step. Step 10 adds a
new `raster.svg` golden per example (ADR 0005).

## Consequences
- The server, the CLI and the skill all use one engine.
- `SKILL.md` commands keep working through the shims.
- User-added icon packs can't be written into the installed package. They live in the user icons
  folder (ADR 0012).
