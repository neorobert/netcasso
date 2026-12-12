# Netcasso app: Phase 3, architecture

Status: **approved 2026-12-01**, with the changes listed in section 16 (draft 2026-12-01). Option A
was chosen with seven conditions (section 0). Builds on [Phase 1](phase-1-project-definition.md)
and [Phase 2](phase-2-requirements.md) (both approved). Each major choice has a short decision
record in [`docs/adr/`](../adr/).

This document says how v0.1 is built. Nothing in it has been implemented yet. The experiments
in section 14 ran in a scratch folder, and none of their code is committed.

## 0. Choice and conditions (2026-12-01)

**Option A** was chosen: a stdlib HTTP server, rendering in-process, a front end with no build
step, and YAML edits spliced into the text. Conditions attached to the choice:

1. Every server check has a test: foreign `Host` and `Origin` refused; static files only from an
   allowlist of packaged files (no listing, no traversal); bodies over the N-13 limits refused
   before they are read; a random per-launch token required on every API call (added to N-02,
   section 4.4).
2. The YAML splice is tested on: key present, key missing, flow-style `meta`, comments next to the
   key, CRLF, and anchors. Every splice is verified by reloading; on any mismatch the original
   text is kept and the R-05 warning is shown (section 8).
3. Editor: a textarea in v0.1, where Tab inserts two spaces, Enter auto-indents and pasted tabs
   become spaces. A prebuilt plain-file editor (Ace) is a should (ADR 0004).
4. One lock around render and import in v0.1, plus a test that rendering the same spec object
   twice gives identical output.
5. Live preview debounced at about 400 ms; requests carry a sequence number so a stale response
   never replaces a newer one.
6. carbon is dropped from the public `default_sets` (section 12).
7. The `.layout.json` cache goes; `--no-cache` stays accepted as a no-op (section 3.4).

## 1. Context

### Open items from Phase 2 that this phase closes

| Item | Where |
|---|---|
| O1: render without a process start per edit | Section 4.2 (in-process), with measurements in 14.1 |
| O2: PNG without Playwright | Section 6 |
| O3: fixed byline date | Section 7 |
| O4: YAML comments and key order | Section 8 |
| O6: skill and app in one repo or two | Section 11 |

### What reading the engine found (beyond Phase 2 F1–F12)

| # | Finding | Consequence |
|---|---|---|
| E1 | `render_svg.py` writes `<out>.layout.json`. Nothing reads it: `render_anim_svg` and `render_drawio` call `render_svg.render()` directly. | The cache can be dropped outright (condition 7). |
| E2 | `render()`, `render_anim_svg.build()` and `render_drawio.build()` modify the spec they are given: `iconlib.apply_vendor_labels` prefixes labels in place ("FW-A" becomes "Forti FW-A"). The function is idempotent, so a second render of the same object still gives the same bytes (measured, 14.4). | The API deep-copies its input. The test from condition 4 guards this. |
| E3 | The importer keeps state at module level (`HUAWEI_HINT = [False]`, set for each capture), reads captures from file paths, and reads `--csv` from a path. | It must take `(name, text)` pairs, and the hint becomes an argument. This matters for thread safety and for N-03 (no paths from the browser). |
| E4 | Asset paths are resolved from `__file__` in four places (`iconlib`, `render_svg`, `validate`, `add_icons`). The manifest is parsed at import time by three modules. | One resource module, using `importlib.resources`, loads it once (3.3). |
| E5 | Outputs are written with `Path.write_text(..., encoding="utf-8")`. On Windows that turns `\n` into `\r\n`. | N-08 (same bytes on every OS) requires `newline="\n"` on every write. This changes nothing on Linux. |
| E6 | `jsonschema` 4.18 and later pulls in `referencing` and `rpds-py`, and `rpds-py` is a compiled (Rust) package. Binary wheels exist for Windows, macOS and Linux on x86-64 and arm64, CPython 3.10–3.14. | Netcasso's own wheel stays pure Python, and `rpds-py` is accepted (approval change 5). The CI install check on three OSes stays, and N-05 is reworded to match. |
| E7 | The textarea normalises line endings to `\n`, so a CRLF spec pasted into the editor comes back as LF. | The app downloads LF. The CRLF splice support (8.2) matters for the CLI and API. |
| E8 | The PyYAML wheel ships the libyaml C loader. Parsing is about 40 % of a warm 100-node render (14.1). | An optional speed-up with no new dependency. Not needed to meet N-07. |

## 2. The two options and the choice

Both options share the engine package (section 3), in-process rendering, PNG in the browser,
and the importer and date fixes. They differ in the server, the front end and the YAML
round-trip.

| | **A: stdlib, no build** (chosen) | **B: mainstream stack** |
|---|---|---|
| Server | `http.server.ThreadingHTTPServer`, routing and checks written by us (~150 lines) | Starlette + uvicorn |
| Front end | Plain HTML/CSS/ES modules, served as files | Vite build, CodeMirror 6 bundle committed to the wheel |
| Editor | Textarea with gutter (Ace as a should) | CodeMirror 6 with YAML mode and lint gutter |
| YAML round-trip | Splice at PyYAML `compose()` marks, verified by reload | ruamel.yaml |
| New runtime dependencies | **0** (still PyYAML, jsonschema) | ~6 (starlette, uvicorn, anyio, h11, click, ruamel.yaml, plus sniffio/idna through anyio) |
| Install size | Wheel ≈ 1–2 MB, almost all icons | Plus ~2–3 MB of dependencies and a ~0.5 MB JS bundle |
| Windows | Same code path as Linux. `webbrowser` and the stdlib server behave the same way. | uvicorn on Windows works, with extra event-loop and signal handling quirks (Ctrl+C, Proactor loop) |
| Contributors | Python only. Front-end files are edited and reloaded. | Node.js and npm for any front-end change, and a second toolchain to keep current |
| What we give up | Syntax colouring and a richer editor; we own the HTTP security code | Simplicity; more supply-chain surface |

**Why A.** It meets every must without a new dependency, keeps the install pure Python apart from
E6, and anyone who knows Python can contribute. B's real gain is the editor, and Ace as one
vendored file recovers most of it without a toolchain (ADR 0004). The HTTP security code we write
ourselves is small, and condition 1 puts a test on every check. ADR 0001.

## 3. Engine as an importable package

### 3.1 Layout: `src/` layout

The code lives in `src/netcasso/`. With a `src/` layout, tests run against the installed package
(`pip install -e .`), not against whatever is importable from the repo root. That catches
missing data files and bad imports before a release does. It is the layout the Python Packaging
User Guide recommends, and setuptools handles it with no extra configuration.

Build backend: **setuptools** (`pyproject.toml`, PEP 621 metadata, package data declared). It is
already present wherever pip is, so this is a build-time tool only, not a runtime dependency.

```
src/netcasso/
  __init__.py          __version__ and the public API names (re-exported from api.py)
  api.py               public functions and result dataclasses (3.2)
  resources.py         asset lookup through importlib.resources, merged with the user icons folder (3.3)
  userdirs.py          per-OS user config folder (stdlib only, ~20 lines)
  rasterprep.py        raster-ready SVG for the PNG path: icons inlined, IDs prefixed, background extended (6.1)
  add_icons.py         moved from the skill; writes to the user icons folder (3.3)
  engine/              the existing modules, moved with git mv and minimal edits
    render_svg.py  render_anim_svg.py  render_drawio.py
    validate.py  iconlib.py  import_neighbors.py
  yamledit.py          splice-and-verify for UI changes, and JSON path to line number (section 8)
  cli.py               `netcasso`, `netcasso import|validate|render` (argparse)
  __main__.py          `python -m netcasso`
  server/
    app.py             handler, routing, the render/import lock
    security.py        Host/Origin/token checks, limits, static allowlist
    static/            index.html, app.js, editor.js, preview.js, png.js, style.css
  data/
    schema/topology.schema.json
    icons/             manifest.json and the CC0 / Apache-2.0 sets only
    examples/          the gallery specs (and import fixtures for the tests)
```

### 3.2 Public API (functions, not argv)

The functions take data and return data. None of them prints, exits, reads a path given by the
caller, or writes a file. Each one deep-copies the spec it receives (E2).

As built in m2 (step 2):
- `date=`, `import_captures` and `raster_ready=` are added with the steps that implement them
  (5, 6 and 10), not stubbed earlier.
- `render_*` validate first and raise `SpecError` with `.issues`.
- `Issue.path` and `Issue.line` stay `None` until the YAML editor fills them.

```python
load_spec(text: str) -> dict                       # safe_load + alias/size limits (4.5); raises SpecError
validate(spec: dict) -> Validation                 # .errors [Issue(path, message, line?)], .warnings
render_svg(spec, *, scene=None, date=None,
           raster_ready=False) -> Render                     # .svg, .warnings, .background; raster_ready: 6.1
render_anim(spec, *, date=None) -> AnimRender               # .svg, .scenes [(id, t0, t1)], .loop_s, .notes, .warnings
render_drawio(spec, *, scenes=True) -> DrawioRender         # .xml, .pages, .warnings
can_animate(spec) -> bool
import_captures(captures: list[Capture], *, csv: str | None = None,
                anonymize=False, keep_domain=False, endpoints=True,
                title=None) -> ImportResult                 # .spec, .notes [Note], .rejected [Rejection], .summary
```

- `Capture(name, text)` is an in-memory paste or a dropped file. The CLI reads the files and
  builds the list; the library never opens a path.
- Errors are exceptions defined by the package (`SpecError`, `ImportError_`, where the trailing
  underscore avoids shadowing the builtin `ImportError`). Their messages never quote input content
  beyond item ids and JSON paths (N-03).
- The engine modules keep their internal functions (`render`, `build`, `check`). `api.py` wraps
  them. Their old `main(argv)` functions move into `cli.py`.
- `print` and `sys.exit` remain only in `cli.py`. Notes and warnings that were printed become
  fields of the result objects (F4).

### 3.3 Assets inside a wheel

`resources.py` is the only module that knows where data lives:

```python
from importlib.resources import files
DATA = files("netcasso") / "data"          # a Traversable; a real directory for pip installs
SCHEMA = json.loads((DATA / "schema" / "topology.schema.json").read_text("utf-8"))
MANIFEST = json.loads((DATA / "icons" / "manifest.json").read_text("utf-8"))
def icon_text(file): ...                    # same lookup order as iconlib.icon_text today
```

- `importlib.resources.files` is stdlib from 3.9, so it covers the 3.10–3.14 range (N-06).
  Using the `Traversable` API (`joinpath`, `is_file`, `read_text`) also keeps working if the
  package is ever loaded from a zip.
- The manifest and the schema are parsed once, at first use, instead of three times at import.
- Icon `file` values come from the manifest only, never from the spec. A spec's `icon:` is looked
  up as an id in `BY_ID`, as it is today. The browser can therefore never make the server read a
  path (N-13).
- **User icons folder** (approval change 3, R-31). User-added vendor packs can't be written into
  `site-packages`, so they live in a user folder:
  - Default: `$XDG_CONFIG_HOME/netcasso/icons` (normally `~/.config/netcasso/icons`) on Linux,
    `~/Library/Application Support/netcasso/icons` on macOS, `%APPDATA%\netcasso\icons` on
    Windows. `userdirs.py` computes it with the stdlib, with no `platformdirs` dependency.
  - Override: the `NETCASSO_ICONS_DIR` environment variable.
  - Contents: vendor folders of SVGs plus an overlay `manifest.json` that holds only the user's
    `icons` and `vendors` entries.
  - `add_icons.py` (moved into the package, run as `python -m netcasso.add_icons` or through the
    skill shim) registers a folder by writing that overlay. It is not a `netcasso` subcommand, so
    R-17 is unchanged.
  - **Read once at startup**, by the server and by each CLI run. `resources.py` merges the overlay
    over the packaged manifest. A user entry whose id clashes with a packaged id is ignored, with
    a warning, and the packaged one wins.
  - Icon files are read only when the merged manifest lists them. The resolved path must stay
    inside the user icons folder, so `..` and symlinks pointing out are refused (N-13).
  - There is no management UI. The app lists the active user sets read-only on its "About /
    licences" page, with each set's licence field (N-11).
  - `tools/build_skill.py --extra-icons` reads the **same folder** through the same code (ADR 0010),
    so there is one mechanism.
  - Tests and the licence guard run with `NETCASSO_ICONS_DIR` pointed at an empty temporary
    folder, so goldens never depend on a developer's local packs. ADR 0012.

### 3.4 Migration sequence

Each step is one or more small commits on its own milestone branch, with `pytest -q` green after
every commit. The golden test keeps calling the old script paths throughout, so the commands in
`SKILL.md` stay proven. From step 2 an in-process test compares the API's output with the same
golden files.

| Step | Change | Goldens |
|---|---|---|
| 1 | Add `pyproject.toml`. `git mv` the six engine modules to `src/netcasso/engine/` and the assets, schema and examples to `src/netcasso/data/`. Switch internal imports to relative ones (`from . import validate, iconlib`) and remove every `sys.path.insert` from the package. Add `resources.py`. The old `skill/netcasso/scripts/*.py` become shims, each ~10 lines: import `netcasso` if installed, otherwise put the repo's `src/` (or the built skill's `lib/`) on `sys.path`, then call `netcasso.cli`. Update `check_clean.py`, `build_release.py` and the test paths. | identical |
| 2 | Add `api.py` and the result dataclasses, with deep copy on input. Move each `main()` into `cli.py`, so `print` and `sys.exit` live only there. Add the in-process golden test and the "same spec object rendered twice" test (condition 4). | identical |
| 3 | Drop the `.layout.json` write. `--no-cache` stays as an accepted no-op flag, documented as such, so existing commands and `SKILL.md` keep working (condition 7). Remove the `*.layout.json` mention from `SKILL.md` step 6. | identical |
| 4 | Write every output with `newline="\n"` (E5). | identical on Linux; makes Windows match |
| 5 | Determinism, part 1: iterate `sorted(changed)` for the flash rings (F2). Add a `date` parameter, `SOURCE_DATE_EPOCH` and `meta.date` (section 7). Remove the `PYTHONHASHSEED=0` pin from the test and run with random seeds. | **identical** (measured: see 14.5) |
| 6 | Determinism, part 2, and importer: captures as `(name, text)`, the hint as an argument, captures sorted by (hostname, text) before processing, explicit rejections, structured notes (section 9). | **the one planned regeneration**, below |
| 7 | CLI: `netcasso import|validate|render`, and `netcasso` alone starts the app. Entry point in `pyproject.toml`. | identical |
| 8 | Remove carbon from the public `default_sets` (section 12). | identical (measured) |
| 9 | User icons folder: `userdirs.py`, the overlay merge in `resources.py`, `add_icons.py` moved into the package and writing to the folder, `--extra-icons` reading it. Tests set `NETCASSO_ICONS_DIR` to an empty folder. | identical |
| 10 | `rasterprep.py` and the `raster_ready=True` option (6.1). New golden files `tests/golden/<example>/raster.svg` for every example (static view), written once with `--update-golden` and reviewed by eye in a browser. These are **additions**: no existing golden changes. | existing goldens identical; 9 new files |

**The planned regeneration (N-08), step 6.** Sorting captures by hostname changes the stored
`src/netcasso/data/examples/import/dc-lldp.yaml`: the same 13 nodes and the same links, but
`agg-1` now sorts before `ex-border`, so the node order and link ids `l1`–`l4` are renumbered
(56 diff lines, measured). Its goldens `tests/golden/import-dc-lldp/static.svg` and
`diagram.drawio` are regenerated in the same commit, and the commit message explains the diff.
`campus-cdp.yaml` is byte-identical after the fix (measured), so its goldens don't change.

The hash-seed fix (F2) turned out to need **no** regeneration. Sorted order is exactly the order
that `PYTHONHASHSEED=0` produced for all four animated examples. Without the fix,
`fw-ha-failover` gives 5 different outputs across seeds 0–7 (14.5).

## 4. Local server

### 4.1 Framework

Stdlib `http.server.ThreadingHTTPServer` with one `BaseHTTPRequestHandler` subclass and a small
route table. The Python docs warn against `http.server` in production, meaning on the public
internet. Here it serves one user on loopback, behind the checks in 4.4, which is what it is
suited for. There is no new dependency (ADR 0001, ADR 0003).

### 4.2 Process model (O1)

- One process. The engine is imported once at start (0.34 s cold, measured), and every preview
  is a function call in a handler thread. No subprocess per edit.
- **One `threading.Lock` around render and import** (condition 4). The engine was never written
  for concurrent use (E2, E3), and there is a single user. A second request waits for the first
  to finish.
- The client sends the whole spec text on every request. The server keeps nothing between
  requests (stateless, Phase 1 Q3), and input is never written to disk (N-03).
- The measurements in 14.1 meet N-07 with margin on the dev box. Animated SVG and draw.io are
  rendered only when downloaded.

### 4.3 Binding and how the browser opens

- The server binds `("127.0.0.1", port)`. There is no `--host` option at all, so 0.0.0.0 and
  `::` are impossible (N-02). The default port is 0, which lets the OS pick a free one; `--port N`
  picks a fixed one. If the port is taken, the server exits with a message, before anything
  opens.
- At launch it makes a token with `secrets.token_urlsafe(32)`. After the socket is bound it
  prints `Netcasso running at http://127.0.0.1:PORT/#k=TOKEN` and calls `webbrowser.open()` with
  that URL. `--no-browser` skips the call. If no browser can be opened (headless box, WSL), the
  printed URL is the way in.
- The token sits in the URL **fragment** (`#k=`). Browsers never send the fragment to the server,
  so it doesn't end up in a request line, a log or a `Referer` header. The page reads it, keeps it
  in `sessionStorage` (per tab, cleared when the tab closes), and removes it from the address bar
  with `history.replaceState`. Reloading the tab keeps working.
- **Fragment on every platform (O-P3-5 closed 2026-12-01, ADR 0013).** A manual test on Windows
  showed `webbrowser.open` kept the `#k=` fragment, with Firefox as the default browser. The
  token therefore stays in the fragment on every OS. The query-string fallback agreed at approval
  (`/?k=TOKEN`, moved to `sessionStorage`, stripped with `history.replaceState`) is **not built**
  unless a failure is reported; ADR 0013 keeps its design on record. The printed URL remains the
  manual fallback. Not tested: Chromium-based default browsers on Windows (Chrome, Edge).
- Ctrl+C stops the server. `serve_forever(poll_interval=0.5)` lets the interrupt through on
  Windows too.

### 4.4 Request checks (N-02, condition 1)

N-02 as amended by this phase (also changed in
[phase-2-requirements.md](phase-2-requirements.md)):

> The server listens on 127.0.0.1 only. Requests with a foreign `Host` or `Origin` are refused.
> **Every API call must carry the random per-launch token; static files are served only from an
> allowlist of packaged files.**

The checks run in this order on every request, before routing:

| Check | Rule | Refusal |
|---|---|---|
| Host | Must be exactly `127.0.0.1:PORT` or `localhost:PORT`. This stops DNS rebinding. | 421 |
| Origin | If present, must be `http://127.0.0.1:PORT` or `http://localhost:PORT`. On API `POST` it is required (browsers always send it on `fetch` POST). | 403 |
| Sec-Fetch-Site | If present, must be `same-origin` or `none`. Extra protection from browsers that send it. | 403 |
| Token | API routes require the `X-Netcasso-Token` header, compared with `hmac.compare_digest`. Because it is a custom header, a cross-site page also can't send it without a CORS preflight, which we never approve. | 401 |
| Method | `GET` for static files, `POST` for the API, and nothing else. No CORS headers are ever sent. | 405 |
| Body size | `Content-Length` is required and checked **before** reading: over 25 MB gives 413. Chunked `Transfer-Encoding` gives 411. The per-file 2 MB limit is checked after the JSON body is parsed (the client also checks first, to answer instantly). | 413 / 411 |
| Static path | Looked up in a dict built at start from the packaged `static/` files, e.g. `{"/": "index.html", "/app.js": "app.js", …}`. A URL is never joined onto a filesystem path. No directory listing exists. | 404 |

Response headers on everything:
`Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`,
`X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`
on API responses.

**Tests (condition 1), one or more per row above.** They run against a real server on an
ephemeral port: foreign `Host`, `Host` without a port, `Host: 127.0.0.1.evil.example`; foreign
`Origin`, `Origin: null`, API POST without `Origin`; missing, wrong and wrong-length tokens;
`Content-Length: 26214401` refused with nothing read (the test sends headers only and asserts the
413 arrives without sending the body); missing `Content-Length`; a 2.1 MB capture inside a valid
body; `GET /../pyproject.toml`, `/%2e%2e/`, `/static/`, `/app.js/..`, `//etc/passwd` and a
backslash path all 404; the listening socket's address is `127.0.0.1`; CSP present on every
response.

### 4.5 Input limits and robustness (N-13)

- 2 MB per file and 25 MB per request (4.4). The spec text counts as a file.
- YAML is loaded with `safe_load` only. Before loading, a `yaml.compose` pass refuses more than
  100 aliases or a nesting depth above 50. This turns a billion-laughs spec into an immediate
  error (named in the UI) instead of an expansion inside jsonschema or the renderer.
- Every handler catches every exception. The response carries a short message from a known error
  class, or "internal error in <stage>" for anything else. Tracebacks go nowhere by default.
  `--debug` prints them to the console, and the debug output still strips input text (N-03).
- The access log records method, path without the query, status and milliseconds. No bodies, no
  query strings and no headers are logged (N-03).

### 4.6 API

All routes are `POST` with JSON bodies; the static files are the only `GET`s. There is no
multipart: the stdlib `cgi` module was removed in 3.13, and the browser reads dropped files as
text before sending them.

| Route | Body | Returns |
|---|---|---|
| `/api/preview` | `{seq, yaml, scene?}` | `{seq, ok, svg?, errors[{path, message, line}], warnings, can_animate}` |
| `/api/render` | `{yaml, format: svg\|anim\|drawio\|raster-svg, scene?}` | the file content plus a suggested file name. `raster-svg` is the PNG path's input (6.1) |
| `/api/import` | `{captures[{name, text}], csv?, options}` | `{yaml?, notes[], rejected[], summary}` |
| `/api/set` | `{yaml, path, value, force?}` | `{yaml, status: spliced\|fallback, reason?}` (section 8) |
| `/api/examples` | `{}` | the gallery list, then `{id}` returns that spec's text |

## 5. Front end

### 5.1 No build step

The front end is plain HTML, CSS and JavaScript **ES modules**, served as files. ES modules are
the browser's `import`/`export`, much like Python modules. Every target browser loads them
natively, so there is nothing to compile or bundle.
**Why:** no Node.js, no `node_modules`, no lock file for a second ecosystem. A contributor edits
`app.js` and reloads the page, and what is in the repo is exactly what ships in the wheel.

The files, each small:
`index.html` (layout and form controls), `app.js` (state and wiring), `api.js` (fetch with the
token and sequence numbers), `editor.js` (textarea behaviour), `preview.js`, `png.js`,
`style.css`. No framework.
**Why no framework (React or similar):** the UI is one page with an editor, a preview, a few
selects and a notes list. The DOM API is enough at that size, and a framework would bring back a
build step.

### 5.2 The YAML editor (condition 3)

A `<textarea>`, with a line-number gutter: a `<div>` beside it, scrolled together with the text.
**Why a textarea:** native undo, copy, paste, IME and screen-reader support come free, and it is
one less thing to vendor. What we add:

- **Tab** inserts two spaces, and **Shift+Tab** removes up to two from the line or selection.
  Because Tab no longer moves focus, **Esc then Tab** leaves the editor, the same convention
  CodeMirror and Ace use. A visible hint under the editor says so (N-12, keyboard only).
- **Enter** copies the current line's indentation, and adds two more spaces after a line that
  ends with `:`.
- **Paste** replaces tabs with two spaces (YAML forbids tabs in indentation) and inserts the text
  with `document.execCommand("insertText")`, so the browser's own undo history still works.
  **Why that call:** it is formally deprecated, but it is the only way to change a textarea and
  keep native undo, and Firefox and Chromium both support it.
- **Errors:** the list under the editor shows `links/32 (line 88): 'kind' is required`.
  Clicking an entry selects that line with `setSelectionRange` and scrolls to it (R-20). The line
  numbers come from the same `compose()` marks the splice uses (8.1).

**Should (ADR 0004):** a prebuilt plain-file editor, Ace (`ace-builds`, BSD-3-Clause), vendored
as a few `.js` files with a recorded checksum, if user feedback shows the textarea is too thin.
CodeMirror 5 (MIT) is the alternative: also plain files, but in maintenance mode. Neither needs
Node.

### 5.3 Live preview (condition 5)

- Typing schedules a preview **400 ms** after the last keystroke (a debounce timer that each
  keystroke resets).
- Every request carries an increasing `seq`, and the server echoes it back. The client applies a
  response only if its `seq` is the newest it has seen, so a slow, older render can never replace
  a newer one. An `AbortController` also cancels the previous request in the browser.
  **Why both:** aborting saves the client work, but the server may already be rendering. The
  sequence check is what guarantees ordering.
- While the spec is invalid, the last good preview stays visible, dimmed, with the error list
  showing (R-09).
- The preview is an `<img>` whose source is a `blob:` URL of the SVG. **Why an image rather than
  SVG put into the page:** an SVG shown as an image cannot run script or load anything, so even a
  label the engine forgot to escape could not execute. SMIL animation still plays inside `<img>`.
  Pan and zoom (R-23) are a CSS transform on the image. Pausing and stepping the animation (R-27)
  needs DOM access to the SVG, so it would use a sandboxed `<iframe>` later.
- **Manual mode for slow specs (approval change 7).** If a preview render takes more than about
  **2 s** (server-reported render time; very dense specs, 14.1), live preview switches off. The
  editor then shows a **Render** button (also Ctrl+Enter), with the message "This diagram takes
  2.4 s to render; live preview is paused. Press Render to update." Edits no longer trigger
  renders. Every render still reports its time, so if a manual render finishes under 1 s, live
  preview comes back on (hysteresis, so the mode doesn't flip on every edit). A checkbox lets the
  user switch modes by hand.

### 5.4 Downloads

The server returns the content; the browser wraps it in a `Blob` and clicks a temporary
`<a download="name.svg">`.
**Why:** this is the standard way for a web page to save a file. It lets the browser choose the
folder, and the server never writes to disk (N-03).
File names come from the title, reduced to lower-case letters, digits and dashes:
`<slug>.svg`, `<slug>.anim.svg`, `<slug>.drawio`, `<slug>.png`, `<slug>.yaml`. The animated SVG
option is disabled, with the reason shown, when `can_animate` is false (R-13). "Download all"
(R-22, should) would need a zip; it would be built server-side with stdlib `zipfile`, in memory.

## 6. PNG without Playwright (O2)

### 6.1 Where rasterisation happens

The work is split (approval change 1). **Python prepares a raster-ready SVG; the browser only
rasterises it.**

**Python: `render_svg(spec, raster_ready=True)`.** The renderer runs unchanged. `rasterprep.py`
then post-processes its output text, a pure function from SVG text to SVG text:

1. **Inline the icons.** Every `<image href="data:image/svg+xml;base64,…">` is replaced by the
   icon's own `<svg>` element, with the same x, y, width, height and any opacity or transform.
2. **Prefix the IDs.** Every `id` in an inlined icon gets a per-instance prefix (`nc-i<n>-`), and
   so do its `url(#…)` and `href="#…"` / `xlink:href="#…"` references. `n` counts icons in
   document order, so the output is deterministic.
3. **Extend the background.** The background `<rect>` is enlarged beyond the `viewBox` by 2 % on
   each side. Where the canvas aspect ratio is rounded, the root SVG's viewport shows the area
   just outside the `viewBox`, and the enlarged rectangle covers it.
4. **Icons that can't be inlined safely** (holding `<style>` or `<script>`, or not parsing) stay
   as embedded images, and `Render.warnings` names them. CSS from one inlined icon would leak into
   every other one, and a second rasteriser in Python would be a dependency. No shipped icon is
   affected; only user-added packs could be (3.3).

The result is covered by golden tests: `tests/golden/<example>/raster.svg` for every example
(migration step 10). Unit tests cover ID prefixing with clashing IDs, an icon with `<style>`
left embedded, and that the output parses as XML.

**Browser: `png.js`.**

1. Request `/api/render` with `format: raster-svg`.
2. If that SVG still holds embedded images (the step 4 case), decode each data URI once as a
   standalone image first, so the nested copies are cached. This is the "warm" condition that
   drew correctly in 14.2.
3. Load the SVG from a `blob:` URL, `await img.decode()`, and draw it onto a canvas of
   `width × scale` by `height × scale`.
4. `canvas.toBlob("image/png")` and download it (5.4).

**Why inline (measured, 14.2).** Drawing the SVG unchanged loses every icon the first time it is
drawn in a fresh page: `decode()` resolves before the nested SVG images are decoded. That happened
in 3 of 3 cold runs in Firefox 161. Waiting 500 ms works, but that relies on timing. With the icons
inlined there are no nested image loads left to race. Inlined icons drew correctly in 3 of 3 cold
runs and 10 of 10 warm runs. That measurement used a JavaScript prototype of the same
transformation. The Python version is checked again by the browser tests (O-P3-2, closed).

**Why in Python.** It is deterministic, so it can be golden-tested. It is the same for every
browser, so it can't break in one of them. And the CLI could later produce a PNG-ready SVG for
any rasteriser.

**Why the IDs are prefixed.** 100 of the shipped icon files define element IDs, and three IDs
(`b`, `nb`, `m`) are shared by several different icons. Inlined unchanged, a gradient from one
icon could paint another.

**Why the background is extended.** Rounding the output to whole pixels left a one-pixel
transparent row at the top and bottom: 7,680 transparent pixels at 2× (14.2). The prototype
removed them by filling the canvas first. The enlarged background rectangle does the same inside
the SVG. Its result (0 transparent pixels) is asserted by the browser tests in all three engines.

Scale defaults to 2×. Total pixels are capped at 16.7 million and each side at 16,384 by lowering
the scale, with a note in the UI. Safari's canvas area limit is the lowest of the target browsers.

**Why not server-side.** Every server-side SVG rasteriser needs a native library or a compiled
wheel: CairoSVG needs Cairo, which is painful on Windows, and resvg bindings are a Rust wheel. One
of those would be the largest dependency in the project, for one button.

### 6.2 Fonts

The SVG names `'Segoe UI', Inter, 'Helvetica Neue', Arial, sans-serif` (F8), and the canvas uses
whichever of those the viewer has installed. That is the same thing that happens when the SVG
itself is opened. The engine estimates label widths from fixed character widths, so on a system
whose fallback font is wider, a long label can sit a few pixels closer to its neighbour. PNG is
already outside the determinism guarantee (N-08). Bundling a font (Inter is SIL OFL-1.1) would
make PNGs identical across systems, but it would add a licence category the project hasn't
approved and about 300 KB per weight. Not in v0.1 (O-P3-3).

### 6.3 Safari caveat and browser tests

Only Firefox was measured in this phase. **Browser tests (approval change 4):** Playwright is
accepted as a **dev-only** dependency, pinned in `requirements-dev.txt` and never a runtime
dependency (N-09). The tests run in a separate Linux CI job on **Chromium, Firefox and WebKit**.
For each example they assert:
- the PNG path finishes cold (fresh browser context);
- the icon pixel count matches the reference;
- there are 0 transparent pixels;
- stale preview responses are dropped;
- the editor's Tab, Enter and paste behave as specified.

WebKit on Linux is the stand-in for Safari's engine. It covers Safari's known weak point (nested
images inside an SVG drawn to a canvas, removed by inlining) and its lowest canvas size limit
(respected by the cap in 6.1). It is not Safari on macOS, so the release smoke test (N-04) keeps
one manual Safari check. This closes O-P3-6.

## 7. Byline date (O3)

The byline date is chosen in this order, from the first source that is set (approval change 2):

1. The CLI's `--date YYYY-MM-DD`, or the `date=` argument of the API. An explicit command beats
   the file, so a script can re-date a batch of specs without editing them.
2. `meta.date: "YYYY-MM-DD"` in the spec. This is a new optional schema field. A spec that pins
   its date renders identically everywhere, and the user sees and controls it.
3. The `SOURCE_DATE_EPOCH` environment variable (Reproducible Builds convention), converted to a
   UTC date. This is the one CI and packagers already know.
4. Today's local date, as now.

The app never passes `date=`, so in the app `meta.date` wins whenever it is set.

The API passes the resolved date down to `render()`, so the engine never calls `date.today()`
itself. The golden test sets `SOURCE_DATE_EPOCH`. It keeps the `<DATE>` neutralising for now,
because the stored goldens carry their real render dates; dropping it is a later cleanup with a
deliberate regeneration. No golden changes. ADR 0006.

## 8. YAML round-trip (O4, R-05, condition 2)

### 8.1 How it works

UI controls (theme, icon set, layout style, labels, canvas) each own one scalar key. To set one,
`yamledit.set_scalar(text, path, value)`:

1. `yaml.compose(text)` builds the node tree, and every node carries its start and end character
   offsets.
2. Walk to the parent mapping along `path` (for example `("meta", "theme")`).
3. **Key present:** replace the text between the value node's start and end offsets with the new
   value, formatted by `yaml.safe_dump`, so `"16:9"` keeps its quotes. Comments after the value
   are outside that span and stay where they are.
4. **Key missing, block mapping:** insert `key: value` as a new line just before the mapping's
   first key, at the same indentation, using the file's own line ending.
5. **Key missing, flow mapping** (`meta: {title: X}`): insert `, key: value` before the closing
   brace.
6. **Refuse** (fall back) if the value node is an anchor (`&a`) or an alias (`*a`), the parent is
   missing, or the target is not a scalar.
7. **Verify:** load the old text and the new text, flatten each into a map from path to leaf
   (walking aliases at every place they appear), and require that the two maps differ only at
   `path`, and there it equals the new value. If anything else differs, the result is thrown
   away.

On a fallback the original text is kept and the UI shows the R-05 warning: "Can't change *theme*
without rewriting your YAML (reason). Rewrite it? Comments and anchors will be lost; key order is
kept." **Cancel** leaves the text untouched. **Rewrite** returns
`yaml.safe_dump(data, sort_keys=False)` with the change applied.

### 8.2 Results (measured, 14.3)

| Case | Result |
|---|---|
| Key present, with an inline comment on the line and a full-line comment above | splice; 1 line changed, comments kept |
| Key missing (block mapping) | splice; 1 line inserted |
| Value that needs quoting (`canvas: "4:3"`) | splice |
| `meta` in flow style, key present | splice |
| `meta` in flow style, key missing | splice (`{title: Lab, theme: dark}`) |
| CRLF file, key present / key missing | splice; every line still ends in CRLF |
| Merge key `<<: *defaults`, key supplied by the merge | splice (inserts an explicit key, which overrides the merge) |
| Real example `spine-leaf-evpn.yaml` (`meta.theme` missing; `layout.style` present) | splice / splice |
| Anchor on the target value, aliased elsewhere | **fallback** (anchor or alias) |
| Target value is an alias (`theme: *th`) | **fallback** (anchor or alias) |
| `meta` itself is an alias (`meta: *m`) | **fallback** (reload differs) |
| Duplicate key (`theme` twice; PyYAML keeps the last) | **fallback** (reload differs) |
| Parent mapping missing (no `layout:`) | **fallback** (parent missing) |
| Malformed YAML | **fallback** (parse error, shown as a validation error) |

The experiment also proved that step 7 is needed and has to compare flattened paths, not loaded
objects. In the `meta: *m` case, the first version of the check passed: `safe_load` returns the
same dict at both aliased places, so changing the expected copy changed both places, and the
comparison matched. Comparing flattened paths catches it.

A parent mapping that is missing could later be handled by appending a new top-level block.
Today it falls back, which is safe.

### 8.3 Cost

No new dependency: PyYAML is already used. About 80 lines in `yamledit.py`, plus tests for every
row above. ruamel.yaml would preserve more (adding whole blocks, for instance), but it would be a
third runtime dependency, its round-trip output differs from the input in small ways
(indentation, quoting), and it would still need the same verify step. ADR 0007.

## 9. Importer

### 9.1 Deterministic regardless of input order (N-08)

- The library takes `Capture(name, text)` objects. Before parsing, it sorts them by
  `(clean hostname lower-cased, text)`. The hostname comes from the same `find_hostname` as
  today, falling back to the slot or file name. Paste order and file order no longer matter.
  Measured: sorted, reversed and shuffled orders give identical output for both fixture sets
  (14.5).
- `HUAWEI_HINT` becomes an argument passed down per capture, so there is no module state.
- CSV rows keep their order, because they are one input. Duplicate rows already collapse.
- Tests: the importer test runs each fixture set in sorted, reversed and random order and expects
  identical output. The CI matrix runs it on all three OSes.

### 9.2 Explicit rejection (R-07)

- A capture is **recognised** if at least one parser (CDP detail, LLDP detail, neighbour tables)
  returns an entry, or if it holds a config with a `hostname`/`sysname` and an `interface`.
  Otherwise it goes to `rejected` as
  `Rejection(name, reason, hint)`, for example: *"core-3: no CDP/LLDP neighbour table or device
  config found. Accepted: show cdp neighbors [detail], show lldp neighbors [detail] (Cisco,
  Arista; Junos, VRP experimental), running-config."* A capture that looks like CSV (every line
  splits into 4–5 comma fields) gets the hint "this looks like a link list: paste it in the CSV
  box".
- Empty or whitespace-only input is rejected the same way.
- CSV: each non-comment row needs non-empty `a` and `b` fields. A bad row is rejected by its line
  number, and the good rows are kept.
- If every input is rejected, the result has no spec, and the UI shows only the rejections. One
  bad capture among good ones is listed, and the rest import (R-07).
- Notes become structured: `Note(kind, device, port, text)`, where `kind` is one of `one-sided`,
  `guessed-vendor`, `port-conflict` or `parallel` (R-06). They are created at the same places the
  strings are today.
- As built in m3 (step 6): the CSV parameter is `csv_text=`, the exception is
  `CaptureImportError`, and a fifth note kind, `shared-segment`, exists. A `Note`'s `device`
  is the node id in the spec. Anonymized, ids come from the labels, note texts show labels,
  and a rejected capture is named "capture N" instead of its name.
- Duplicate hostnames (branch `fix-duplicate-hostnames`): a sixth note kind,
  `duplicate-hostname`. Captures sharing a hostname merge (CDP + config, CDP + LLDP, repeated
  pastes) and split only on a contradiction: the same identity field (management address,
  serial, local LLDP chassis ID) with different values, or one local interface reporting
  disjoint neighbours. Splits are named `Name`, `Name-2`, ... in sorted capture order. An
  uncaptured neighbour seen on the same remote port by two captured devices becomes one device
  per reporter; the note names a hub as the alternative. CSV rows never split. Note texts give
  the reason, never a value from the capture, and show ports as written (`Fa0/1`).
- The detection works on the parser results, not the text, so the importer never logs or echoes
  the content.

## 10. Optional AI adapter (interface only)

There is no code in v0.1, only this agreed interface, so that adding an adapter later touches
nothing else.

```python
class Assistant(Protocol):
    name: str                                   # "ollama", "anthropic", ...
    def draft_spec(self, description: str, *, schema: dict, example: str) -> str: ...   # YAML text
    def explain_notes(self, spec_yaml: str, notes: list[str]) -> str: ...               # plain text
```

- **Off by default.** No adapter is loaded unless the user starts the app with
  `--ai <name> --ai-url <url>`, or sets the equivalent `NETCASSO_AI_*` environment variables.
  There is no config file in v0.1 (stateless). With nothing configured, the AI code is never even
  imported, and the N-01 offline test proves no socket opens.
- **Loopback unless told otherwise.** A non-loopback URL also needs `--ai-allow-remote`, and the
  UI shows a permanent banner naming the endpoint while it is active.
- **Keys** come from an environment variable only. They are never put in a URL, a log, a response
  or the page.
- **Never trusted:** model output goes through `validate()`, and the user sees it as a proposed
  replacement or diff, applied only on an explicit click. Importer input is only sent to a model
  after the user clicks a button that says so.
- No new dependency at that point: `urllib.request` is enough for Ollama's and the hosted APIs'
  JSON endpoints.

## 11. Skill and app: one repo (O6)

**One repo.** The skill and the app share the engine, and two repos would mean two copies of it,
or a published package the skill would have to install. The skill sandbox may have no network.

- `skill/netcasso/` keeps `SKILL.md`, `references/`, `evals/` and `scripts/`, where the scripts
  become the shims from step 1. Its `assets/`, `schemas/` and `examples/` move into
  `src/netcasso/data/`.
- `tools/build_skill.py` (renamed from `build_release.py`) assembles the `.skill` upload. It
  copies `SKILL.md`, `references/`, `scripts/` and the engine part of the package (`engine/`,
  `api.py`, `resources.py`, `data/`, but not `server/`) into `lib/netcasso/`. The shims find it
  there. It then validates and renders every example before writing, as today. Output goes to
  `dist/` (ignored).
- `export.py` (Playwright, for the skill's "check once" step) stays a skill-only script with
  Playwright as an optional dependency. It is not part of the package, so N-09 holds.
- **The personal profile leaves the repo.** It exists to bundle vendor icon sets, which may never
  be committed, so a build profile named after them doesn't belong in a public tree. It is
  replaced by `--extra-icons`. That flag copies the sets registered in the **user icons folder**
  (3.3, the same folder and the same merge code the app uses; `--extra-icons <folder>` overrides
  the location) into a private build. It prints the licence field of every extra set and refuses
  to write anywhere but `dist/`. The public build is the default, and the only one CI makes.
  ADR 0010, ADR 0012.
- `SKILL.md` keeps its commands unchanged (the shims, and the `--no-cache` no-op). Only the step 6
  mention of `*.layout.json` goes.

## 12. Icon defaults: drop carbon from `default_sets`, **yes**

Recommendation and decision (condition 6): yes. The public manifest's `default_sets` becomes
`["netcasso-glass", "netcasso", "generic"]`.

- **No render changes (measured).** Every node type that carbon covers is also covered by
  netcasso-glass or netcasso, which come earlier in the chain. carbon is never reached through
  the fallback today, and no golden contains a Carbon credit line (14.6).
- **What it buys.** A default render can't start drawing an Apache-2.0 icon after a future
  manifest edit without anyone noticing. Default output then carries no attribution duty by
  construction, not by accident.
- **What stays.** The carbon set ships and is selectable with `meta.icons: carbon` or the icon-set
  control (R-11). The legend credit line appears whenever it is used (F12). R-29 documents both.
- **Guard.** A test asserts that rendering every example with default settings draws no icon from
  a set whose licence isn't CC0-1.0, so the "no attribution by default" claim stays tested.

## 13. Repo layout after the Phase 3 migration

```
pyproject.toml              PEP 621 metadata, setuptools, entry point `netcasso`
README.md  CLAUDE.md  LICENSE (Phase 5)  NOTICE / THIRD-PARTY.md (icon licences, N-11)
requirements-dev.txt        exact pins (pytest, playwright: dev only)
constraints.txt             exact pins and hashes for CI and release builds (N-09)
src/netcasso/               the package (3.1)
  engine/  server/static/  data/{schema,icons,examples}
skill/netcasso/             SKILL.md, references/, evals/, scripts/ (shims + export.py)
tools/                      build_skill.py, make_icons.py, make_futuristic.py,
                            bench.py + synthetic.py (N-07 generator), check_clean.py, check_data.py (N-10)
tests/
  golden/                   unchanged reference outputs (+ the step 6 regeneration, + raster.svg per example)
  test_golden.py            via the shims (subprocess) and in-process via the API
  test_api.py  test_determinism.py  test_importer.py  test_yamledit.py
  test_server_security.py   one test or more per row of 4.4
  test_licences.py          default renders draw only CC0 icons; wheel contents (N-11)
  test_rasterprep.py  test_user_icons.py
  browser/                  Playwright tests: separate Linux CI job, Chromium + Firefox + WebKit (6.3)
docs/plan/  docs/adr/
```

`scripts/check_clean.py` moves to `tools/` with its paths updated, in step 1.

## 14. Experiment results

Setup: dev box, 4 vCPU, Python 3.14.4, PyYAML 6.0.4 (libyaml present), jsonschema 4.26.0, and
headless Firefox 161 on Linux. Each experiment ran from the scratch folder, with the engine
imported or copied as files. Nothing was committed.

### 14.1 In-process render time (O1, N-07)

Synthetic spine-leaf specs with generic names and RFC 5737 addresses, each warm. Every
measurement includes `safe_load` of the text. 7 runs each; "max" is the slowest run.

| Spec | Static: parse + validate + SVG | draw.io (parse + build) |
|---|---|---|
| 30 nodes, 2 spines, 56 links | median 0.17 s, max 0.19 s | 0.15 s / 0.18 s |
| 30 nodes, 4 spines, 104 links | **0.23 s / 0.24 s** | 0.23 s / 0.27 s |
| 100 nodes, 2 spines, 196 links | 0.65 s / 0.71 s | 0.64 s / 0.70 s |
| 100 nodes, 4 spines, 384 links | **1.31 s / 1.46 s** | 1.58 s / 1.72 s |
| 100 nodes, 10 spines, 900 links | 4.9 s / 5.7 s | 5.6 s / 5.7 s |

- Against N-07 (30 nodes ≤ 0.5 s median; 100 nodes ≤ 2 s median): met for realistic fabrics, with
  2× margin at 30 nodes. Phase 2 F10 had 1.4–1.7 s at 30 nodes as subprocesses, almost all of it
  process start.
- A 10-spine full mesh (900 links) is 2.5× over target. This is the reason for the manual-render
  mode (5.3). The CI benchmark (N-07) should fix its reference spec as 100 nodes, 4 spines.
- Split for 100 nodes, 4 spines: `safe_load` 0.49 s, validate 0.12 s, render 0.77 s. Loading with
  libyaml (`CSafeLoader`, already inside the PyYAML wheel) would cut most of the parse time. It
  is a fallback-safe optional speed-up, not needed for v0.1.
- Cold import of the whole engine: 0.34 s. App start well under N-07's 3 s.
- The reference runner (GitHub Actions) is slower than this box. The benchmark job decides.

### 14.2 PNG through a browser canvas (O2)

Inputs: `fw-ha-lan` (6 embedded icons, 3840×2548 px at 2×) and `spine-leaf-evpn` (glass icons
with gradients, 3840×2792 px). "Icon pixels" counts the pixels that change when the `<image>`
elements are removed. "Off ref" counts pixels that differ by more than 8 per channel from a
reference drawn after waiting 1.5 s.

| Method | Cold, fresh browser (3 runs) | Warm (5 runs each, 2 files) | Time |
|---|---|---|---|
| A: SVG as-is, blob URL, `decode()` | **icons missing: 0 icon pixels, 3/3 runs** | correct | 0.2–0.3 s |
| B: as A, then wait 500 ms | not run cold (correct once warm; timing-dependent) | correct | +0.5 s |
| D2: icons inlined, IDs prefixed | **correct 3/3** | correct 10/10; 0.2–0.3 % of pixels off ref (antialiasing) | 0.2–0.5 s |
| E: each icon rasterised alone, then embedded as PNG | **correct 3/3** | correct 10/10; 0.15–0.2 % off ref | 0.3–0.4 s |
| No background fill | 7,680 transparent pixels (1-px rows from rounding) | | |
| Background filled first | 0 transparent pixels | | |

The D2 output was checked visually: icons, gradients, labels and the legend are all correct.
Design at approval: D2's transformation moves to Python (`rasterprep.py`) and is golden-tested.
The background fill becomes an enlarged background rectangle. Icons with `<style>` or `<script>`
stay embedded and are warmed in the browser first, instead of using E (6.1). Chromium and WebKit
are covered by the browser test job (6.3).

### 14.3 YAML splice (O4)

16 cases; the results are in the table in 8.2: 11 spliced, 5 fell back, and none produced a wrong
edit after the flattened-path check was added. Every spliced case changed exactly one line (or two
diff lines for a replaced line), kept every comment and kept the file's line endings.

### 14.4 Same spec object rendered twice (condition 4)

`render()` and the animated build, each called twice on the same object: byte-identical output
for both. The object is modified after the first call (labels gain the vendor prefix, E2), so the
API deep-copies anyway, and the test from condition 4 guards both behaviours.

### 14.5 Determinism fixes (N-08)

- **Hash seed (F2):** in a scratch copy, the flash-ring loop iterates `sorted(changed)`. All four
  animated examples are identical across seeds 0–3 and byte-identical to the current goldens.
  Unpatched, `fw-ha-failover` gives 5 distinct outputs over seeds 0–7, and `dc-vpc-fex` gives 2.
- **Capture order (F1):** in a scratch copy, captures are sorted by (hostname, text). Sorted,
  reversed and shuffled orders give identical output for both fixture sets. `campus-cdp`: 0 diff
  lines against the stored spec. `dc-lldp`: 56 lines, the same node and link sets, reordered and
  renumbered. Unpatched with reversed input: 118 and 80 diff lines respectively.

### 14.6 carbon in the default chain

Every node type that has a carbon icon also has a netcasso-glass or netcasso icon. The 10 types
with no icon at all (`amf`, `bbu`, `cu`, `du`, `mme`, `pgw`, `rru`, `sgw`, `smf`, `upf`) are drawn
as labelled boxes by design (`LABELLED_BOX_TYPES`). No golden SVG contains "Carbon".

## 15. Summary

### Done
- Read the engine in depth: the renderers, `validate`, `iconlib`, the manifest handling, the
  importer, `export` and `build_release`.
- Wrote this document and ADRs 0001–0012.
- Ran the experiments: render timing, PNG in Firefox (warm and cold, five methods), the YAML
  splice (16 cases), the double-render test, the hash-seed and capture-order fixes, carbon
  coverage.
- Updated the Phase 2 doc:
  - N-02 now includes the token and the static allowlist;
  - N-05 reworded for `rpds-py`;
  - R-31 added (user icons folder, should);
  - R-30 covered by WebKit browser tests;
  - O1–O4 and O6 closed.
- Phase 1 Q2 decided.

### Decided
- Option A: stdlib server, rendering in-process with one lock, plain ES modules with no build,
  textarea editor (Ace as a should), splice-and-verify YAML edits. No new runtime dependency.
- `src/` layout with setuptools. A public API of functions over data. Assets found through
  `importlib.resources`. `print` and `sys.exit` in `cli.py` only. Old script paths kept as shims.
- Ten migration steps:
  - The only regeneration is `import-dc-lldp` (stored spec, static SVG, draw.io), in step 6.
  - The hash-seed fix needs none.
  - Step 10 adds a new `raster.svg` golden per example.
- `.layout.json` dropped; `--no-cache` is a no-op.
- Server security:
  - 127.0.0.1 only, with Host, Origin and Sec-Fetch-Site checks;
  - a per-launch token on every API call, carried in the URL fragment on every platform, moved
    to `sessionStorage` and stripped from the address bar (ADR 0013, updated after approval);
  - static allowlist, size checks before reading, CSP;
  - every check tested.
- Live preview at 400 ms with sequence numbers. It switches to a manual Render button when a
  render takes more than about 2 s.
- PNG: Python makes a raster-ready SVG (icons inlined with prefixed IDs, background extended),
  covered by golden tests. The browser only draws it to a canvas. No server-side rasteriser, no
  bundled font.
- Byline date: `--date`/`date=`, then `meta.date`, then `SOURCE_DATE_EPOCH`, then today.
- Importer: in-memory captures, sorted by hostname, explicit rejections, structured notes.
- AI: interface only, off by default, loopback unless explicitly allowed, no code in v0.1.
- One repo. The skill is built from the package by `tools/build_skill.py`. The personal profile
  is removed, and `--extra-icons` reads the user icons folder.
- User icons folder in v0.1 (R-31, should): a per-OS user config folder, or `NETCASSO_ICONS_DIR`.
  Read at startup; `add_icons.py` writes there; no management UI.
- Playwright is a dev-only dependency. Browser tests run in a separate Linux CI job on Chromium,
  Firefox and WebKit.
- `rpds-py` (through jsonschema) is accepted. The CI install check on three OSes stays.
- carbon is removed from the public `default_sets` (no render change), with a test that default
  renders draw CC0 icons only.

### Open
- **O-P3-3** A bundled font for identical PNGs across systems (OFL licence category): not in v0.1.
  Revisit after user feedback.
- From Phase 2, still open: O5 (PyPI name, licence; Phase 5) and O7 (wheel cap of 10 MB).
  Estimated wheel ≈ 1–2 MB.
- Closed at approval: O-P3-1 (user icons folder), O-P3-2 (Playwright, dev only), O-P3-4
  (`rpds-py` accepted), O-P3-6 (WebKit, Chromium and Firefox in CI).
- Closed after approval: O-P3-5 (2026-12-01). The fragment survived `webbrowser.open` on Windows
  with Firefox, so it is used on all platforms and the query fallback is not built (ADR 0013).
  Chrome and Edge as the Windows default are untested.

## 16. Changes at approval (2026-12-01)

1. PNG: icon inlining (prefixed IDs) and the background fill move to Python as the
   `raster_ready` render option, covered by golden tests. The browser only rasterises (6.1,
   migration step 10, ADR 0005).
2. Date precedence: `--date`, then `meta.date`, then `SOURCE_DATE_EPOCH`, then today (7, ADR 0006).
3. User icons folder in v0.1. Default under the user config folder, `NETCASSO_ICONS_DIR`
   override, read at startup. `add_icons.py` writes there, and it is the same mechanism as
   `--extra-icons`. Phase 2 R-31 (should). No management UI (3.3, step 9, ADR 0012).
4. Playwright accepted as a dev-only dependency. Browser tests in a separate Linux CI job on
   Chromium, Firefox and WebKit. Closes O-P3-2 and O-P3-6 (6.3).
5. `rpds-py` accepted, and the CI install check on three OSes stays (E6, N-05).
6. Token fallback decided: query string, moved to `sessionStorage` and stripped with
   `history.replaceState`. The manual check on Windows stays open (4.3, ADR 0003).
7. Live preview switches to a manual Render button above about 2 s per render (5.3).

## 17. After approval

- 2026-12-01: O-P3-5 closed by a manual test on Windows. `webbrowser.open` kept the `#k=` token
  fragment with Firefox as the default browser. The token stays in the fragment on all
  platforms, and the query-string fallback (approval change 6) is not built unless a failure is
  reported. The printed URL remains the manual fallback. Chrome and Edge as the Windows default
  are untested. ADR 0013 supersedes the fallback part of ADR 0003.
- 2026-12-04 (m4, as built): section 4 is built as written, with these additions.
  - The stdlib handler's default request version is set to HTTP/1.0, so a malformed request
    line still gets a status line and the security headers.
  - `server_bind` skips the `getfqdn()` reverse lookup.
  - `SO_REUSEADDR` is off on Windows.
  - A repeated Host, Origin or token header is refused.
  - `Cache-Control: no-store` is on every response, not only the API's.
  - Errors are JSON (`{"error": ...}`) with fixed text, the stdlib error page included.
  - `/api/render` takes `svg` only until m8.

  Download names (5.4) also get a Windows device-name suffix, an 80-character cap and a
  `diagram` fallback.
