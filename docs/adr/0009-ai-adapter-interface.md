# 0009: AI adapter: interface only, off by default

Status: accepted 2026-12-01 (Phase 3 approval).

## Context
v0.1 has no AI (fixed decision). A later version may add optional, pluggable AI: local Ollama or
a key the user supplies. The app must stay offline and fully usable without a model.

## Options
- Ship a disabled implementation now. Dead code to maintain and review.
- **Agree the interface now, write no code.**

## Decision
`Assistant` protocol: `draft_spec(description, *, schema, example) -> yaml_text` and
`explain_notes(spec_yaml, notes) -> text`. Loaded only when `--ai`/`NETCASSO_AI_*` is set; never
imported otherwise. A non-loopback URL also needs `--ai-allow-remote`, and a banner shows while
it is active. Keys come from an environment variable only. Model output is validated and shown as
a proposal the user applies. Captures are sent only after an explicit click. `urllib.request`,
no SDK.

## Consequences
- v0.1 has nothing to test or audit for AI.
- The N-01 socket guard proves no outbound call without configuration.
