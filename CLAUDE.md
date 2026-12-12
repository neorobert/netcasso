# Netcasso

Netcasso draws and animates network diagrams from a YAML spec. This repository turns it from a
Claude skill into an open-source web app that runs locally in the browser. The plan lives in
`docs/plan/`: read the latest approved phase doc before starting any work.

## Current state
- The repository is public (2026-12-12): CI runs Linux, Windows and macOS on every push and
  pull request.
- Phases 1–5 and m1–m4 are done (m3 follow-ups PR #6, m4 walking skeleton PR #7). m5 (editor,
  live preview, gallery, downloads) is on branch `m5-editor`. Next are m6–m10 as ordered in
  `docs/plan/phase-4-roadmap.md`.
- The engine is the `netcasso` package in `src/netcasso/`: `engine/` (render_svg,
  render_anim_svg, render_drawio, validate, yamlpos, iconlib, import_neighbors), `api.py` (the public
  functions and result dataclasses, re-exported lazily by `netcasso`), `cli.py` (`main()`, the
  `netcasso` command, and the old `*_main()`s: the only place with argparse, `print` and exit
  codes), `server/` (`security.py` checks and slug, `app.py` routes, `static/` the page),
  `resources.py` (the only module that knows where data lives) and `data/` (`schema/`, `icons/`,
  `examples/` with the demo captures in `examples/import/`).
- Validation messages name a path and a line (`links/0 (line 19): 'kind' is required`) and never
  quote a value from the spec, not even an id (O-P4-6). Keep it so for every new check.
- Library functions never print or exit. An `if __name__ == '__main__':` block may delegate to
  `cli.py`.
- No `.layout.json` is written; `--no-cache` is an accepted no-op. Every text write passes
  `newline="\n"` (a test enforces it).
- `skill/netcasso/` holds `SKILL.md`, `references/`, `evals/` and `scripts/`. The engine
  commands there are ~10-line shims that call `netcasso.cli`: the installed package first, else
  the repo's `src/` or a built skill's `lib/`. `export.py`, `check_drawio.py`, `add_icons.py`, `bundle_icons.py` and
  `convert_cisco_eps.py` stay skill scripts.
- Server rules: bind 127.0.0.1 only, every request through `security.check_request`, static
  files only from the allowlist, one lock around engine calls, fixed error text, and one log
  line per request (method, path without query, status, ms). A test covers each check; keep it
  that way when adding a route.
- Repo `tools/`: check_clean, check_data, check_wheel, smoke_app, bench and synthetic (N-07),
  the icon generators and build_release.
- `netcasso` starts the app; `netcasso import|validate|render` are the CLI. The skill's commands
  still run as files (`python skill/netcasso/scripts/render_svg.py spec.yaml -o out.svg`) or as
  `python -m netcasso.engine.render_svg ...`, and print the same as the subcommands (tested).
- Packaging follows the ten migration steps in `docs/plan/phase-3-architecture.md` (section 3.4).
  Do them in order, one step per commit, with the golden tests green after every commit.
- `SKILL.md` describes how an AI model uses the engine. It stays in this repo, and the skill will
  be built from the package (ADR 0010). Keep its documented commands working at every step.

## Fixed decisions (don't reopen without asking)
- Reuse the engine as a library. Never rewrite the renderers. Refactor only to make them
  importable and testable, and keep the golden tests identical while doing so.
- No drag-and-drop diagram editor. Hand edits happen in draw.io.
- No AI in v0.1. Later, AI is optional and pluggable (local Ollama or a key the user supplies).
  The app must stay fully usable without any model.
- Ship only icons licensed CC0-1.0 or Apache-2.0 (Netcasso originals and IBM Carbon). Vendor
  packs are added by users with `add_icons.py` and are never committed.
- The app binds to 127.0.0.1 only. Offline, no telemetry, no outbound requests at runtime.
- v0.1 installs in one command for Python users (pipx). English only.
- Prefer boring, well-supported tools and few dependencies. Ask before adding any dependency.
- Approved ADRs in `docs/adr/` are binding. Changing one needs a new ADR that supersedes it, and
  the maintainer must approve it.

## Data hygiene
- Example and test data is always generic: placeholder names (CORE-01, FW-A, SW1) and
  documentation addresses (RFC 5737, RFC 1918, RFC 3849). Never real hostnames, sites,
  addresses, serials or device models.
- Exception: importer fixtures under src/netcasso/data/examples/import/ (and contributed captures under
  tests/fixtures/captures/) may contain vendor platform strings (e.g.
  C9200, DCS-7280SR3) because vendor detection reads them. Hostnames, addresses and MACs there
  stay generic.
- If something looks real, list it and ask. Don't silently rewrite it.
- Pasted captures can contain secrets. Never log input content. Never write it to disk unless
  the user asks for that file.

## How we work
- One phase or milestone at a time. Each ends with three short lists: done, decided, open.
  Then stop and wait for the go-ahead.
- Use plan mode for any code change touching more than one file. Show the plan before editing.
  Doc-only changes don't need it.
- Work on a branch per milestone (`m1-<topic>`). Small commits. Never commit to `main`, never
  push, never open a PR without asking.
- The user is a network and security engineer: strong in Python and Linux, newer to front-end
  work. Explain front-end choices in a line or two. Skip networking basics.
- Be direct. If a requested approach is weak, say so and give the alternative.
- When a phase produces a decision, update the matching file in `docs/plan/`.

## Commands
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e . -r requirements-dev.txt -c constraints.txt   # editable, not `pip install .`
python -m pytest -q                         # golden tests
python -m pytest -q --update-golden         # only when a change is intended and explained
python skill/netcasso/scripts/validate.py src/netcasso/data/examples/*.yaml
python tools/check_clean.py                 # licence and tree hygiene
bash tools/ci_install_check.sh python3      # wheel: build, check, venv and pipx install, app smoke
netcasso --no-browser                       # the app; prints http://127.0.0.1:PORT/#k=TOKEN
netcasso render spec.yaml --format svg|anim|drawio [-o out]
python tools/check_data.py                  # data hygiene (N-10); --history for all commits
python tools/bench.py                       # N-07 timings, report-only
NETCASSO_BROWSER_TESTS=1 python -m pytest -q tests/test_editor_browser.py   # Firefox + geckodriver
```

## Tests
- Code and tests must run on Python 3.10; CI on 3.10 is the check, the local VM has only 3.14.
- `tests/golden/` holds the reference output of every example (static SVG, animated SVG,
  draw.io). An engine change must keep them identical, or explain the diff and regenerate them
  deliberately. Never edit a golden file by hand.
- Only two golden changes are expected during the migration: the one planned regeneration of
  `import-dc-lldp` (stored spec, static SVG, draw.io) at the importer step, and the new
  `raster.svg` goldens at the raster-ready step. Any other golden diff is a bug.
- Importer tests use synthetic or anonymized captures only.

## Never commit
`*.skill`, `*.tar`, `Bin/`, `dist/`, `.venv/`, `*.layout.json`, scratch renders and PNGs,
vendor icon folders, anything from a real network.
