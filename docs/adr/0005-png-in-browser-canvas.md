# 0005: PNG on a browser canvas with inlined icons

Status: proposed 2026-12-01.

## Context
PNG export (R-14) today needs Playwright and Chromium, which N-05 and N-09 rule out. The SVGs
embed icons as nested `data:image/svg+xml` images.

## Options
- **Server-side rasteriser** (CairoSVG, resvg bindings). Needs a native library or a compiled
  wheel, and is painful on Windows. Rejected.
- **Canvas with the SVG unchanged.** Measured in Firefox 161: icons are missing in 3 of 3 cold
  runs, because `decode()` resolves before the nested images are decoded. Waiting only hides the
  race.
- **Canvas with the icons inlined** as nested `<svg>` elements, with per-instance ID prefixes. No
  nested image loads remain. Correct cold (3 of 3) and warm (10 of 10).
- **Canvas with each icon rasterised alone first** and embedded as a PNG. Also correct cold, and
  isolates any CSS an icon carries.

## Decision
Inline the icons with prefixed IDs. Fall back to rasterising a single icon alone when that icon
holds `<style>`/`<script>` or doesn't parse. Fill the canvas with the SVG background before
drawing (removes the 1-px transparent rows). 2× scale by default, capped at 16.7 MP and
16,384 px per side. System fonts, no bundled font.

## Consequences
- No dependency.
- PNG text depends on the viewer's fonts (already outside N-08).
- Chromium and Safari still need a check (O-P3-6). Automated browser tests need Playwright as a
  dev dependency (O-P3-2).
