# Architecture decision records

One short record per major choice: context, options, decision, consequences. A record is never
edited after it is accepted. A later decision supersedes it with a new record that links back.
The full reasoning and the measurements are in
[phase-3-architecture.md](../plan/phase-3-architecture.md).

| # | Decision | Status |
|---|---|---|
| [0001](0001-stdlib-server-no-build.md) | Overall design: stdlib server, no front-end build (Option A) | accepted 2026-12-01 |
| [0002](0002-engine-package-layout.md) | Engine as a `src/` package with a data-in/data-out API | proposed |
| [0003](0003-local-server-security.md) | Local server: loopback, Host/Origin, token, allowlist, limits, one lock | proposed |
| [0004](0004-editor-textarea-ace-later.md) | Editor: textarea in v0.1, Ace as a should | proposed |
| [0005](0005-png-in-browser-canvas.md) | PNG on a browser canvas with inlined icons | proposed |
| [0006](0006-byline-date.md) | Byline date: meta.date, --date, SOURCE_DATE_EPOCH, today | proposed |
| [0007](0007-yaml-splice-round-trip.md) | YAML round-trip by splice-and-verify, no ruamel | proposed |
| [0008](0008-importer-determinism-rejection.md) | Importer: sorted captures, explicit rejection | proposed |
| [0009](0009-ai-adapter-interface.md) | AI adapter: interface only, off by default | proposed |
| [0010](0010-one-repo-skill-build.md) | One repo; skill built from the package; personal profile removed | proposed |
| [0011](0011-carbon-out-of-default-sets.md) | carbon removed from the public default_sets | accepted 2026-12-01 |
