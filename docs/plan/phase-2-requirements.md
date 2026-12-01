# Netcasso app: Phase 2, requirements

Status: draft for approval, 2026-12-01. Builds on the
[Phase 1 project definition](phase-1-project-definition.md) (approved 2026-12-01).

This document says what v0.1 must do and how we check it. It does not say how it is built:
anything that depends on a Phase 3 choice is marked **depends on P3**.

Journeys referenced (from Phase 1):
**J1** as-built from CDP, **J2** share outside the company (anonymized), **J3** from a link
list, **J4** explain a failover (animated), **J5** hand off to draw.io.

## 1. Feasibility notes from the engine

I read the importer, the three renderers, `validate.py` and `export.py`, and ran them on the
fixtures and on synthetic specs. These findings shape the requirements below.

| # | Finding | Consequence |
|---|---|---|
| F1 | Importer output depends on the order of the capture files: reversing the order changes the generated spec for both fixture sets (`cisco-cdp`, `multivendor-lldp`). The golden test hides this by sorting file names. | N-08. Fixing it changes the stored import specs, so the importer goldens get a deliberate, explained regeneration. |
| F2 | `render_anim_svg.py` iterates a `set` of ids for the scene-change flash rings, so element order follows `PYTHONHASHSEED`. The golden test pins the seed to 0. | N-08. Sorting changes `anim.svg` goldens for examples with scenes, so they also get a deliberate regeneration. |
| F3 | Unrecognised input is accepted silently: a CSV passed as a capture gives `OK … 1 devices, 0 links` and exit code 0. | R-07 needs an importer change (detection plus error), not just UI. |
| F4 | Importer notes (one-sided links, guessed vendors, conflicts, parallel links) exist, but only as `print` output. | R-06 needs them returned as data. Packaging work, **depends on P3**. |
| F5 | `render_svg.py` writes `<out>.layout.json` next to the output unless `--no-cache` is given. `render_anim_svg`/`render_drawio` reuse it. | N-03: the app must never write it. |
| F6 | The byline carries `date.today()`. | N-08: the date is the only allowed variance, and it must be possible to fix it. |
| F7 | PNG/PDF export needs Playwright and Chromium today. | R-14 **depends on P3** (in-browser rasterisation is the Phase 1 plan). |
| F8 | Output SVGs are self-contained (no external `href`) and use system fonts (`Segoe UI`, then Inter, Helvetica Neue, Arial, sans-serif). | Offline holds. Text metrics vary by OS, so PNG is excluded from byte-identical determinism. |
| F9 | `validate.py` reports schema errors by JSON path (`links/32: 'kind' is a required property`) with no line number. | R-09 requires the path; line numbers are a should (R-20). |
| F10 | Timing (dev box: 2 vCPU, load ≈ 4, Python 3.14, each script run as a subprocess). Static SVG: 30 nodes 1.4–1.7 s, 100 nodes 2.4–3.9 s. Animated SVG and draw.io are similar. About 1.2 s of each run is interpreter start plus PyYAML/jsonschema import. | Rendering is fast enough, but process start alone breaks a live preview. Rendering in a running process **depends on P3**. Targets in N-07. |
| F11 | Running-config parsing (LAG/vPC/link IPs) covers Cisco only. Junos and Huawei VRP have one fixture capture each. | Influences the cut proposals (section 5). |
| F12 | Icon sets: netcasso, -mono, -glass, -neon and generic are CC0-1.0. carbon is Apache-2.0 (39 icons). Assets total 1.3 MB. | N-11: Apache-2.0 icons embedded in exported diagrams raise an attribution question (open item O4). |

## 2. Functional requirements

Acceptance tests are written so you can run them by hand against a built v0.1. "Fixture"
means the anonymized captures under `skill/netcasso/examples/import/`.

### Must

| ID | Requirement | Journey | Acceptance test (by hand) |
|---|---|---|---|
| R-01 | One command installs; one command starts a local server and opens the browser on the app. | all | On a clean VM with Python and pipx: run `pipx install <package>`, then `netcasso`. The browser opens the app without any further step. `netcasso --help` lists the subcommands. |
| R-02 | Import pasted or dropped per-device neighbour captures (CDP/LLDP detail) for the platforms in `references/import.md`: Cisco IOS/IOS-XE/NX-OS, Arista EOS, Junos, Huawei VRP. | J1 | Paste the three `cisco-cdp` fixture files, one per device slot (or drop all three). Import shows 7 devices and 8 links, and the result equals `examples/import/campus-cdp.yaml` apart from the title. Repeat with `multivendor-lldp` → `dc-lldp.yaml`. |
| R-03 | Import a link list as CSV rows `a,a_port,b,b_port[,kind]`, alone or together with captures. | J3 | Paste three rows (CORE-01–SW1, CORE-01–SW2, FW-A–CORE-01). Expect 4 devices and 3 links, and a diagram that passes validation. |
| R-04 | Import options: anonymize (hostnames → R1/SW1/FW1…, IPs, serials and models removed) and drop endpoints. | J2 | Import `cisco-cdp` with anonymize on. Search the spec, SVG, PNG and draw.io output for every fixture hostname, IP and serial: 0 hits. With drop endpoints on, phones and PCs seen only as neighbours are gone. |
| R-05 | The spec is the single source of truth: everything the UI changes (import result, style choices) ends up in the YAML the user sees and downloads. | all | Pick dark theme and the mono icon set, then download the spec. Rendering it with the CLI (R-17) gives the same SVG as the app's download, byline date excepted. |
| R-06 | Importer notes are shown as a review list next to the result: one-sided links, guessed vendors, port conflicts, parallel links. | J1 | Import `multivendor-lldp` with one capture left out. The list shows at least one "one-sided" note naming the device and port. |
| R-07 | Unrecognised or empty input gives an explicit error that names the capture, never a silently empty diagram. | J1, J3 | Paste a CSV, or random text, into a capture slot. Expect an error naming that slot, saying what formats are accepted, and no diagram. One bad capture among good ones is reported; the others still import. |
| R-08 | Example gallery: open any of the 7 example specs (the import examples come through R-02). | J4 | Open every gallery entry. Each one loads into the editor and renders with no errors. |
| R-09 | YAML editor with schema validation and readable errors. An error names the item (`links/32`) and says what is wrong in plain words. The last good preview stays visible while the spec is invalid. | J4 | Delete `kind:` from a link. The error names the link by index and id and says `kind` is required. The preview still shows the last valid diagram. Undo, and the error clears. |
| R-10 | Live preview: the diagram re-renders after edits without a button press. | J1, J4 | Rename a node label in `fw-ha-failover`. The preview shows the new label within the N-07 target. |
| R-11 | Style controls: icon set (the four CC0 Netcasso sets; carbon pending O4), light/dark theme, layout style, label density (`hostname`, `hostname+ip`, `full`), canvas. | J1, J2 | Change each control in turn. The preview changes and the matching key in the YAML changes (R-05). |
| R-12 | Download static SVG. | J1 | Download it and open it in a browser with networking off: it renders identically to the preview. |
| R-13 | Download animated SVG when the spec has flows or scenes. The option is hidden or disabled otherwise. | J4 | `fw-ha-failover`: the downloaded file animates in Firefox and Chrome. `spine-leaf-evpn` without flows: the option is unavailable and says why. |
| R-14 | Download PNG, with no browser download or Playwright install. **depends on P3** | J2 | Download a PNG of `fw-ha-lan` at 2× scale. It opens in an image viewer, matches the preview and has no transparent gaps. Works in Firefox, Chrome/Edge and Safari. |
| R-15 | Download draw.io. | J5 | Open the file in draw.io desktop (offline). All nodes, links and labels are present and editable. `check_drawio.py` passes on it. |
| R-16 | Download the spec as YAML. | all | Download it, reload the app, paste it back. The preview is identical. |
| R-17 | CLI with the same engine: `import`, `validate`, `render` (svg, anim, drawio). Exit code ≠ 0 on error. | all (scripts/CI) | `netcasso import fixtures/*.txt -o s.yaml && netcasso validate s.yaml && netcasso render s.yaml --format svg -o s.svg`. A broken spec makes `validate` exit 1. |

### Should

| ID | Requirement | Journey |
|---|---|---|
| R-20 | Validation errors also give a line number and jump to that line in the editor. | J4 |
| R-21 | Running-config in the same capture for LAG/vPC/link IPs (Cisco, as the importer supports today). | J1 |
| R-22 | "Download all" as one zip (spec + SVG + draw.io, plus animated SVG and PNG where available). | J1, J5 |
| R-23 | Preview pan and zoom with fit-to-window, for diagrams above ~30 nodes. | J1, J3 |
| R-24 | Warn before closing or reloading the tab with unsaved edits (stateless: a closed tab loses them). | all |
| R-25 | An error for unrecognised input links to a local page that explains how to anonymize a capture and contribute it as a fixture. | J1 |
| R-26 | Per-scene static SVG download (`render_svg --scene`). | J4 |
| R-27 | The animation preview can be paused and stepped by scene. | J4 |

### Later (not v0.1)

| ID | Item | Journey |
|---|---|---|
| R-40 | Optional AI adapter (local Ollama or user key): description → spec, explain importer notes. | — |
| R-41 | GIF/MP4 export of animated SVGs. | J4 |
| R-42 | UI for adding vendor icon packs (`add_icons.py` stays CLI). | J1 |
| R-43 | Workspace folder that remembers diagrams (Phase 1 Q3: stateless for v0.1). | — |
| R-44 | Scene/animation builder UI. | J4 |
| R-45 | Direct VSDX or PDF export. | J5 |
| R-46 | Standalone executables, Docker image, other languages. | — |
| R-47 | Layout hints in the UI (pin a node, swap tiers) written back as `pos`/`tier` in YAML. | J1 |

## 3. Non-functional requirements

| ID | Area | Requirement and target | How it is checked |
|---|---|---|---|
| N-01 | Offline | Zero outbound (non-loopback) connections at runtime: server and served page alike. No CDN, web font or update check. All front-end assets ship in the package. | (a) Linux: run J1–J5 under `unshare -rn` (loopback only); everything works. (b) An automated test makes non-loopback `socket.connect` fail and drives the CLI and server. (c) The page sends a Content-Security-Policy that allows only its own origin, and the browser dev-tools network tab shows only 127.0.0.1 during J1–J5. |
| N-02 | Network exposure | The server listens on 127.0.0.1 only, never 0.0.0.0 or `::`. Requests with a foreign `Host` or `Origin` are refused, so another web page open in the same browser cannot use the app (DNS rebinding, CSRF). | `ss -ltnp` shows only `127.0.0.1:<port>`. `curl -H 'Host: attacker.example' …` gets 4xx. A POST with `Origin: http://attacker.example` gets 403. |
| N-03 | Privacy | Input is kept in memory only. Nothing is written to disk except files the user downloads: no temp files, no `.layout.json`, no cache. Logs never contain input content (method, path, status and timing only, with no query strings or bodies). Error messages and tracebacks shown or logged carry no input content. | Put a canary string (`CANARY-7f3a`) in a hostname, an address comment and a config line. Run J1–J5 and trigger a validation error and an import error. Then `grep -r CANARY-7f3a` over the console output, `$HOME`, `$TMPDIR` and the package dir: 0 hits apart from downloaded files. |
| N-04 | Platforms | Windows 10/11, macOS (the two latest major versions), Ubuntu LTS (the two latest). Browsers: current Firefox, Chrome/Edge, Safari. | CI runs the test suite on all three OSes. A manual smoke test of J1 and J4 per browser before each release. |
| N-05 | Install | One command: `pipx install <package>`. Pure-Python wheel: no compiler, no Node.js, no browser download. Wheel under 10 MB. Clean machine to first diagram in under 5 minutes (Phase 1 measure). | CI job per OS: fresh runner → `pipx install` from the built wheel → `netcasso render` an example. Time it. Check the wheel size in CI. |
| N-06 | Python | CPython 3.11–3.14. 3.10 reached end of life in October 2026, and today the engine is only exercised on 3.14. | CI matrix 3.11/3.12/3.13/3.14 on Linux; latest and oldest on Windows and macOS. Declared in package metadata (`requires-python`). |
| N-07 | Performance | Reference: GitHub Actions `ubuntu-latest` standard runner, warm app (process already running), static SVG of a synthetic spine-leaf spec. **30 nodes: validate + render ≤ 0.5 s median, ≤ 1 s p95. 100 nodes: ≤ 2 s median, ≤ 3 s p95.** Animated SVG and draw.io: same limits, rendered on download, not on every keystroke. Import of 30 captures ≤ 2 s. App start to page shown ≤ 3 s. | A benchmark script with a committed synthetic-spec generator (generic names and RFC 5737 addresses) runs in CI and fails above target. Today's numbers (F10) include about 1.2 s of process start and show the margin. Meeting the warm targets **depends on P3**. |
| N-08 | Determinism | The same input gives byte-identical output (spec, static SVG, animated SVG, draw.io) regardless of: capture file order or paste order (F1), `PYTHONHASHSEED` (F2), OS (line endings, path separators, float formatting). The byline date is the only variance, and it can be fixed (e.g. `SOURCE_DATE_EPOCH` or a `meta` field: **depends on P3**). PNG is excluded (fonts differ by OS, F8). | Golden tests run on Linux, Windows and macOS with a random hash seed (the `PYTHONHASHSEED=0` pin removed) and with the capture list shuffled. The importer and anim goldens get one deliberate regeneration when F1/F2 are fixed, with the diff explained in the commit. |
| N-09 | Dependencies | Runtime dependencies stay minimal (today PyYAML, jsonschema) and are declared as ranges with a tested floor and a major-version ceiling. A lock or constraints file with exact pins and hashes is used for CI and release builds. Dev dependencies stay exactly pinned (`requirements-dev.txt`). Playwright is not a runtime dependency. Front-end libraries, if any, are vendored at a pinned version with a recorded checksum and licence. Each new dependency is asked for first. | CI installs from the lock file. A second CI job installs the floor versions. `pip install <wheel>` pulls no Playwright. |
| N-10 | Data hygiene | An automated check, run in CI and usable as a pre-commit hook, fails on: IPv4/IPv6 outside RFC 5737, RFC 1918, RFC 3849 and loopback; MACs that are not locally administered; secret-looking strings (`password`, `secret`, `community`, `key` followed by a value) in tracked text files. A reviewed allowlist file holds exceptions. Vendor platform strings in importer fixtures stay allowed (CLAUDE.md). It complements `scripts/check_clean.py`, which stays the licence guard. | Add a file with a non-documentation public IPv4 address, a MAC with a universally administered OUI, or `enable secret 5 …`: the check fails and names file and line. The current tree passes. |
| N-11 | Licence hygiene | `check_clean.py` passes in CI. Only CC0-1.0 and Apache-2.0 icons ship. The built wheel contains no vendor icon set (checked on the artefact, not just the tree). Every bundled third-party file is listed with its licence in a notices file, and the app shows it on an "About / licences" page. The default icon set is CC0, so default exports carry no attribution duty. | CI: `check_clean.py`, then list the wheel and fail on any icon folder not in the manifest's CC0/Apache sets, then diff the notices file against the bundled files. |
| N-12 | Accessibility | App UI: every control reachable and usable by keyboard, with a visible focus indicator. Text contrast ≥ 4.5:1 (WCAG 2.2 AA) in light and dark. Every form control has a label. Errors are conveyed in text, not by colour alone. The animated preview honours `prefers-reduced-motion` (starts paused). Exported SVG keeps its `<title>`. | Manual checklist per release: complete J1 with keyboard only, check contrast of the theme colours with a contrast checker, turn on reduced motion in the OS. An automated audit tool would be a new dev dependency: ask first. |
| N-13 | Robustness | Malformed YAML, unknown captures, huge input or a renderer exception give a readable error in the UI, and the server keeps running. Input size is capped (proposal: 5 MB per request). YAML is loaded with `safe_load` only. The browser can never make the server read an arbitrary local path. | Paste 6 MB of text: refused with a message. Paste a YAML bomb (billion laughs): refused or bounded within 2 s. Craft a spec whose icon or path field points to `../../etc/passwd`: no file content appears. |
| N-14 | Engine reuse | Renderers are not rewritten. Golden tests stay identical, except the deliberate F1/F2 regeneration. `SKILL.md` keeps working until Phase 3 decides where the skill lives. | `pytest -q` green on every commit. The skill's documented commands still run. |

## 4. m0 open items folded in

| m0 open item | Where it lands |
|---|---|
| Deterministic output regardless of input file order and hash seed | N-08 (F1, F2 verified) |
| Dependency pinning (runtime ranges vs exact pins) | N-09 |
| Automated data-hygiene check (data-audit.md: "no automated guard yet") | N-10 |
| Unrecognised captures produce empty output silently | R-07 (F3) |

## 5. Summary

### Decided (in this document, pending your approval)
- v0.1 scope: 17 must requirements (R-01–R-17), 8 should, 8 later.
- The spec is the single source of truth. UI choices are written into the YAML (R-05).
- The CLI is part of v0.1 (R-17), on the same engine.
- Performance is measured warm, on a GitHub Actions `ubuntu-latest` runner, against a
  committed synthetic spec generator (N-07).
- PNG is out of the determinism guarantee. Every other output must be byte-identical across
  OS, hash seed and capture order (N-08).
- The default icon set stays CC0 (N-11).
- Python 3.11–3.14 (N-06).
- Phase 1: approved; Q1 and Q4 closed with pointers to m0; Q3 = stateless.

### Open
- **O1** How the app renders without process start-up per edit (N-07, R-10): **depends on P3**.
- **O2** PNG rasterisation in the browser vs a server-side path (R-14): **depends on P3**.
- **O3** How the byline date is fixed for reproducible output (N-08): **depends on P3**.
- **O4** Do Apache-2.0 (carbon) icons embedded in an exported SVG need a licence notice in that
  file? This touches N-11 and Phase 5 (project licence).
- **O5** Package name on PyPI (Phase 1 Q5) and the project licence: Phase 5.
- **O6** Whether the skill ships from this repo (Phase 1 Q2): Phase 3.
- **O7** Input size cap (5 MB) and wheel size cap (10 MB) are proposals. Confirm or change.

### Requirements I think you should cut or demote
1. **Junos and Huawei VRP import as must (part of R-02) → should, labelled "experimental".**
   There is one capture per platform and no running-config support (F11). Promising them in
   v0.1 makes the least-tested parsers the trust-maker. Must = Cisco CDP/LLDP, Arista LLDP and
   CSV.
2. **Safari for PNG (R-14) → should.** SVG-to-canvas in Safari has a history of quirks.
   Firefox and Chrome/Edge cover the target users.
3. **R-17 CLI: keep it, but limit it to the three subcommands.** No extra flags beyond the
   current scripts. It is cheap only as long as it stays a thin wrapper.
4. **N-04 macOS "two latest majors": consider "latest only"** while there is no Mac in CI
   history. The pure-Python engine makes breakage unlikely, and every OS version adds manual
   smoke testing for a solo maintainer.
