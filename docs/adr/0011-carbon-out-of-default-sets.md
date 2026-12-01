# 0011: carbon removed from the public default_sets

Status: accepted 2026-12-01 (condition 6).

## Context
carbon (Apache-2.0, 39 icons) sits in the manifest's fallback chain
`[netcasso-glass, netcasso, carbon, generic]`. When drawn, it adds a legend credit (F12). Phase 2
kept carbon and the credit, and R-29 documents it.

## Options
- Keep it in the chain. A future manifest edit could silently make default renders draw carbon
  icons.
- **Remove it from `default_sets`, keep the set selectable.**

## Decision
`default_sets: [netcasso-glass, netcasso, generic]`. carbon stays shipped and selectable through
`meta.icons` and the UI. A test asserts that default renders of every example draw only CC0
icons.

## Consequences
- Measured: no render change. Every type carbon covers is also covered earlier in the chain, and
  no golden contains a Carbon credit.
- Default output carries no attribution duty by construction.
