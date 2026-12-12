# N-12 accessibility pass (15 minutes, by hand)

Run it in the editor milestone (m5), in every later UI milestone, and once per release (m10).
Use Firefox and one Chromium browser (Chrome or Edge). Record the date, the browsers and any
failure in the milestone's result block in `docs/plan/phase-4-roadmap.md`.

What the tests already check, so you don't need to: every form control has a label, and every
colour pair in `style.css` meets WCAG 2.2 AA in both themes (4.5:1 for text, 3:1 for borders
and the focus ring) (`tests/test_static.py`). The editor keys, the refused-`execCommand`
fallback and the error jump run in Firefox with `NETCASSO_BROWSER_TESTS=1 python -m pytest -q
tests/test_editor_browser.py`.

Start with `netcasso` and open the printed address. **Put the mouse away.**

## 1. Keyboard only (8 minutes)

1. Tab from the top of the page. The order is: Example, Open, Live preview, the editor, the
   problem buttons (if any), the download buttons, then Import. Nothing is skipped and focus
   never disappears.
2. A focus ring is visible on every stop, including the editor (the whole editor box gets
   the ring).
3. Example: pick `Edge firewall HA` with the arrow keys, Tab to **Open**, press Enter. The
   spec loads and the preview appears without another key.
4. In the editor:
   - Tab inserts two spaces; Shift+Tab removes them.
   - Enter after `nodes:` indents the new line by two more spaces.
   - Ctrl+Z undoes the last edit.
   - **Esc then Tab** moves focus out to the next control. The hint under the editor says so.
5. Rename a label: the preview updates by itself within about a second.
6. Delete `kind: wan` from the first link (keep the `}`). A problem appears:
   `links/0 (line 19): 'kind' is required`. Tab to it and press Enter: the cursor is on line
   19, focus is in the editor. The old preview stays, dimmed, with the note above it.
7. Ctrl+Z: the problem clears and the preview is no longer dimmed.
8. Tab to the downloads: SVG, Animated SVG, draw.io and YAML spec each download with Enter.
   With `VXLAN EVPN fabric` open, Animated SVG is disabled and the text below says why.
9. Expand **Import from CDP or LLDP captures** with Enter, paste a capture, Tab to Import,
   press Enter. The result replaces the spec (after a confirmation if you had unsaved edits).
10. Ctrl+Enter in the editor renders now (it matters when live preview is paused).

## 2. Contrast and themes (3 minutes)

1. Switch the OS (or the browser's devtools) to dark mode and reload. Text, problems, notes,
   disabled buttons and the focus ring are all readable.
2. Spot-check two colours with the devtools colour picker (it shows the contrast ratio):
   a problem link and the muted hint text, in both themes.
3. Problems read "Error:" and warnings "Warning:" in text: colour is never the only signal.

## 3. Zoom and motion (2 minutes)

1. Zoom to 200 %. The two panes stack; nothing is cut off and no text overlaps.
2. Turn on reduced motion in the OS (GNOME: Settings → Accessibility → Reduce animation;
   Windows: Settings → Accessibility → Visual effects → Animation effects off; macOS: Reduce
   motion). The dimming of a stale preview happens without a fade.

## 4. Screen reader spot check (2 minutes, optional)

With Orca, NVDA or VoiceOver: the editor is announced as "Spec (YAML)" with the Esc-then-Tab
hint; a status line announces "Preview updated." or "1 problem in the spec." once per change,
not on every keystroke.

## Record

| Date | Browsers | Result | Notes |
|---|---|---|---|
| | | | |
