# 0010: One repo; skill built from the package; personal profile removed

Status: accepted 2026-12-01 (Phase 3 approval).

## Context
The Claude skill and the app share the engine. The skill sandbox may have no network to install
a package. `build_release.py` has a personal profile that bundles vendor icon sets, which may
never be committed.

## Options
- **Two repos.** Two copies of the engine, or the skill pinned to a published package.
- **One repo.** The skill keeps its docs and shims, and its build vendors the engine part of the
  package.

## Decision
One repo. `skill/netcasso/` keeps `SKILL.md`, `references/`, `evals/` and the script shims, plus
`export.py` (Playwright stays optional and skill-only). Its assets, schema and examples move into
`src/netcasso/data/`. `tools/build_skill.py` copies the engine (not the server) into
`lib/netcasso/` of the upload, then validates and renders all examples. The personal profile is
removed. `--extra-icons` copies the packs registered in the user icons folder (ADR 0012; the
same folder and merge code as the app) into a private build in `dist/`. It prints each licence
and is never used in CI.

## Consequences
- One engine and one set of golden tests.
- Personal builds stay possible without vendor icon names appearing in the public build tool.
