# 0001: Overall design: stdlib server, no front-end build (Option A)

Status: accepted 2026-12-01, with seven conditions (phase-3 doc, section 0).

## Context
v0.1 is a local web app over an existing Python engine. It has to install with one `pipx install`
command, run offline on Windows, macOS and Linux, and live-preview within N-07. It is maintained
by one person, and contributors are expected to be network engineers who know Python, not
front-end tooling.

## Options
- **A. stdlib `ThreadingHTTPServer`; plain HTML/CSS/ES modules; textarea editor; YAML spliced at
  PyYAML marks.** No new runtime dependency. We write the routing and security checks (~150
  lines).
- **B. Starlette + uvicorn; Vite-built CodeMirror 6; ruamel.yaml.** A richer editor and less HTTP
  code of our own. About 6 more runtime dependencies (more through anyio). Node.js is needed for
  any front-end change, and Windows adds event-loop quirks.

## Decision
A.

## Consequences
- Runtime stays PyYAML + jsonschema. The wheel stays pure Python and ≈ 1–2 MB.
- Contributors need Python only. What is in the repo is what ships.
- We own the HTTP security code, so every check gets a test (ADR 0003).
- The editor is plain. Ace can be vendored later as plain files without changing this decision
  (ADR 0004).
