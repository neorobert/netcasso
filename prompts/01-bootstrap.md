# Prompt 01 — Bootstrap the clean repository

Paste everything below the line into Claude Code, started from `~/src/netcasso`.

---

Read `CLAUDE.md` and `docs/plan/phase-1-project-definition.md` first.

This task is the bootstrap, not Phase 2. Build a clean, tested starting point that every later
phase can rely on. Do not create app code, a `pyproject.toml`, a server or any front-end. Those
belong to Phase 3.

Start in plan mode. Show me the plan, wait for my OK, then execute on a branch named
`m0-bootstrap`.

## Inputs
- `~/import/Netcasso/` is my working copy of the skill (copied from my PC without `Bin/`).
  It is the only source. It still contains vendor icon packs: they must not reach this repo.
- If that folder is missing or incomplete (no `SKILL.md`, `scripts/`, `assets/icons/manifest.json`),
  stop and tell me what is missing.
- This repo is local only for now (no remote). There is no earlier repo to consult.

## Steps
1. **Build the public tree.** If `tools/build_release.py` exists in the working copy, run it on a
   scratch copy (never inside `~/import`) and take its public output. Otherwise copy the working
   copy and remove every icon set whose manifest licence is not `CC0-1.0` or `Apache-2.0`,
   along with `<!-- personal-only -->` blocks in `references/`. Place the result at
   `skill/netcasso/` with its internal layout unchanged.
2. **Licence audit.** Write `scripts/check_clean.py` (stdlib only) that fails if:
   - any manifest entry has a licence other than CC0-1.0 or Apache-2.0,
   - any icon folder is not referenced by such entries,
   - a `<!-- personal-only -->` marker remains,
   - any `*.skill`, `*.tar`, `Bin/` or `__pycache__/` is tracked.
   Run it and show me the result.
3. **Data audit (report only, change nothing).** List in `docs/plan/data-audit.md`:
   - IPv4/IPv6 addresses outside RFC 5737, RFC 1918, RFC 3849 and 127.0.0.0/8,
   - hostnames or site names that look real rather than placeholder-style,
   - vendor product or model names in examples, references and evals.
   For each finding give file, line and a suggested generic replacement. Note separately the
   importer fixtures, where platform strings may be needed for vendor detection. I will decide.
4. **Environment.** Create `.venv`, install `skill/netcasso/requirements.txt` plus `pytest`.
   Skip Playwright unless I say otherwise. Confirm `validate.py` passes on every example.
5. **Golden tests.** For every spec in `skill/netcasso/examples/` (including `import/`), render a
   static SVG, an animated SVG when the spec has flows or scenes, and a draw.io file, with
   `--no-cache` where supported. Store them in `tests/golden/<example>/`. Write
   `tests/test_golden.py` that re-renders and compares byte for byte, with an
   `--update-golden` option in `conftest.py`. Neutralise anything non-deterministic (the date in
   the title block, cache files, dict ordering) in the comparison, not by editing the engine;
   tell me exactly what you neutralised. Add one importer test: run `import_neighbors.py` on
   `examples/import/` and compare with the stored specs.
6. **Repo files.** Add `.gitignore` (venv, caches, `*.layout.json`, `dist/`, `*.skill`, `*.tar`,
   `Bin/`, scratch renders) and a five-line `README.md` that says "work in progress" and points
   to `docs/plan/`. No licence file yet: that is Phase 5.
7. **Commit** in small logical steps on `m0-bootstrap`. Do not push.

## Done when
- `python scripts/check_clean.py` passes.
- `python -m pytest -q` passes twice in a row, with no rendered files left in the tree.
- `docs/plan/data-audit.md` exists.

Finish with three short lists (done, decided, open), the test count and the size of the repo.
Then stop.
