# 0004: Editor: textarea in v0.1, Ace as a should

Status: accepted 2026-12-01 (Phase 3 approval).

## Context
YAML is the only edit path (Phase 1 risk). A full code editor helps, but most of them assume a
JS build. CLAUDE.md asks for few dependencies, and N-12 requires keyboard accessibility.

## Options
- **Textarea** with a line-number gutter. Native undo, IME and screen-reader support. No
  colouring.
- **Ace** (`ace-builds`, BSD-3-Clause). Prebuilt plain JS files (`ace.js` plus `mode-yaml.js` and
  a theme), loadable with a `<script>` tag, no Node. Size to be recorded when vendored; the
  minified core is in the order of 0.4–0.5 MB.
- **CodeMirror 5** (MIT). Also plain files, ~0.4 MB, YAML mode. In maintenance mode.
- **CodeMirror 6** (MIT). Modern, but distributed as ES modules meant for a bundler (rejected
  by ADR 0001).

## Decision
A textarea in v0.1. Tab inserts two spaces and Shift+Tab outdents; Esc then Tab leaves the
editor (shown as a hint, N-12). Enter copies the indentation, plus two spaces after a line ending
in `:`. Paste turns tabs into two spaces and uses `execCommand("insertText")` to keep native
undo. Error entries jump to their line. **Should:** Ace vendored as plain files with a recorded
version, checksum and licence (N-09, N-11) if the textarea proves too thin.

## Consequences
- Nothing to vendor in v0.1.
- No syntax colouring until Ace lands.
- The editor module keeps a small interface (`getText`, `setText`, `gotoLine`, `onChange`), so
  Ace can replace it without touching the rest.
