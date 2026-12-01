# 0005: PNG: raster-ready SVG from Python, rasterised on a browser canvas

Status: accepted 2026-12-01 (Phase 3 approval; the split between Python and browser was set at
approval).

## Context
PNG export (R-14) today needs Playwright and Chromium, which N-05 and N-09 rule out. The SVGs
embed icons as nested `data:image/svg+xml` images. Measured in Firefox 161: drawing such an SVG
to a canvas as-is loses every icon on the first, cold draw (3 of 3 runs). `decode()` resolves
before the nested images are decoded.

## Options
- **Server-side rasteriser** (CairoSVG, resvg bindings). Needs a native library or a compiled
  wheel. Rejected.
- **Canvas with the SVG unchanged, wait before drawing.** Depends on timing. Rejected.
- **Inline the icons in the browser** (prototype: correct 3 of 3 cold and 10 of 10 warm). Works,
  but the logic can't be covered by golden tests and could differ between browsers.
- **Inline the icons in Python as a render option, browser only rasterises.** Deterministic,
  golden-tested, the same input for every browser.

## Decision
`render_svg(spec, raster_ready=True)` post-processes the renderer's output (`rasterprep.py`, the
renderer unchanged):
- every embedded SVG icon becomes an inline `<svg>` with its IDs and references prefixed
  `nc-i<n>-` in document order;
- the background rectangle is enlarged 2 % beyond the `viewBox`, so the rounding letterbox rows
  are filled;
- icons with `<style>`/`<script>`, or that don't parse, stay embedded and are named in the
  warnings.

The output is covered by `tests/golden/<example>/raster.svg`. The browser asks for this SVG,
decodes any icons still embedded once on their own (to warm them), then draws the SVG to a canvas
at 2× (capped at 16.7 MP and 16,384 px per side) and downloads it with `toBlob`. System fonts,
no bundled font.

## Consequences
- No dependency.
- PNG text depends on the viewer's fonts (already outside N-08).
- The browser tests (dev-only Playwright, Chromium, Firefox and WebKit, separate Linux CI job)
  assert cold correctness and 0 transparent pixels. One manual Safari check stays in the release
  smoke test.
