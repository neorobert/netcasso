# 0007: YAML round-trip by splice-and-verify, no ruamel

Status: accepted 2026-12-01 (Phase 3 approval).

## Context
R-05: UI controls write into the user's YAML, and comments and key order must survive, or the UI
must warn before a rewrite. PyYAML drops comments when it dumps.

## Options
- **ruamel.yaml** round-trip. Keeps comments in most cases. A third runtime dependency, its
  output still differs from the input in small ways, and it would still need a verify step.
- **Splice at PyYAML `compose()` marks** and verify by reloading. No dependency. Limited to
  scalar keys under an existing mapping.
- **Always rewrite, with a warning.** Simple, but loses comments on every UI change.

## Decision
Splice and verify (`yamledit.set_scalar`). Replace the value span, or insert `key: value` before
the first key of a block mapping, or before the `}` of a flow mapping, using the file's line
ending. Refuse anchors and aliases. Verify by flattening the old and new loads into maps from path
to leaf and requiring a difference at the target only. On any failure keep the text and show the
R-05 warning; Rewrite uses `safe_dump(sort_keys=False)`.

## Consequences
- Measured on 16 cases: present, missing, flow, comments, CRLF, anchors, aliases, merge keys,
  duplicates, missing parent, malformed. 11 splice, 5 fall back, 0 wrong edits.
- The verify step must compare flattened paths: comparing loaded objects passed a wrong edit
  when `meta` was an alias.
- The compose marks also give line numbers for validation errors (R-20).
