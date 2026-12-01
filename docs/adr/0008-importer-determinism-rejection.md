# 0008: Importer: sorted captures, explicit rejection

Status: accepted 2026-12-01 (Phase 3 approval).

## Context
F1: the importer's output depends on capture order. F3: unrecognised input gives an empty
diagram with exit 0. E3: module-level state, and captures read from paths.

## Options
- Sort by file or slot name. Still depends on what the user typed as a name.
- **Sort by parsed hostname, then by text.** Depends only on content.
- Canonicalise the output at the end (sort nodes and links). A bigger change to the importer's
  output shape, and still order-dependent on conflicts.

## Decision
Captures enter as `(name, text)`, sorted by (clean hostname lower-cased, text). The Huawei hint
becomes an argument. A capture with no parser result and no config is rejected by name, with the
accepted formats and a CSV hint when the input looks like CSV. Bad CSV rows are rejected by line
number. Notes become `Note(kind, device, port, text)`.

## Consequences
- Measured: identical output for sorted, reversed and shuffled input.
- `campus-cdp.yaml` is unchanged. `dc-lldp.yaml` changes once (node order and the numbering of
  `l1`–`l4`, same topology), together with its static SVG and draw.io goldens. This is the one
  planned regeneration.
