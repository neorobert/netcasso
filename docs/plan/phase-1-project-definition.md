# Netcasso app — Phase 1: project definition

Status: approved 2026-12-01 (draft 2026-11-12, repo note updated 2026-11-30).

## Problem

Network diagrams go stale because drawing them is manual, while the devices already know their neighbours. Explaining a failover or a handshake needs motion, which today means PowerPoint or nothing. And the data involved (hostnames, addresses, configs) should not be pasted into a cloud tool.

## Target users

**Primary:** network and security engineers who document real networks and already have Python on their machine. They install Netcasso to get an as-built diagram from device output in minutes, on their own laptop, offline.

**Secondary:** trainers and writers who need animated protocol or failure explainers. Served in v0.1 through examples and YAML editing, not a dedicated builder.

**Why not draw.io or Visio:** they are editors. Every icon is placed by hand, nothing is imported from the network, layout consistency depends on the author, and neither animates. Netcasso does not replace them: it produces the first 90% and hands a `.drawio` file over for the rest.

**Why not existing generators:** N2G turns CDP/LLDP into draw.io or yEd files but has no renderer or animation of its own; drawthe.net renders YAML to SVG but placement is manual and there is no import. Netcasso's position is the combination: import + automatic layout + finished-looking output + animation + clean-licence icons, in a browser, with no account.

## First release (v0.1)

Does:
- Installs with one command (`pipx install`), starts a server on 127.0.0.1 and opens the browser. No outbound connections, no telemetry.
- Import: paste or drop per-device captures (CDP/LLDP, optional running-config for LAG/vPC; Cisco, Arista, Junos, Huawei VRP) or a link CSV. Options: anonymize, drop endpoints. Importer notes (one-sided links, guessed vendors) shown as a review list.
- Start from an example gallery (the seven existing specs).
- Edit the spec as YAML with schema validation, readable errors and live preview.
- Pick a look: four CC0 icon sets, light/dark theme, layout style, label density.
- Download: SVG, animated SVG (when the spec has flows or scenes), PNG, draw.io, and the spec itself.
- Same engine available as a CLI (`import`, `validate`, `render`) for scripts and CI.

Does not:
- No AI and no free-text description input (later, optional adapter).
- No drag-and-drop editing. Hand edits happen in draw.io.
- No live discovery: no SSH, SNMP or API calls to devices.
- No vendor icon packs shipped, and no UI to add them (`add_icons.py` stays CLI).
- No accounts, multi-user mode, hosted version or project database.
- No scene/animation builder UI, no GIF/MP4, no direct VSDX or PDF.
- No standalone executables or Docker image. English only.

## User journeys

1. **As-built from CDP.** Paste `show cdp neighbors detail` from three switches, review the importer notes, choose a style, download SVG for the wiki.
2. **Share outside the company.** Same input with anonymize on; download PNG for a vendor ticket or an audit.
3. **From a link list.** Paste `a,a_port,b,b_port` rows for a planned or non-CDP network; get a laid-out diagram.
4. **Explain a failover.** Open the HA failover example, rename devices in the YAML, download the animated SVG for a slide or a post.
5. **Hand off to draw.io.** Export `.drawio`, finish by hand, export VSDX from draw.io for a Visio shop.

## Success measures (proposed targets, 6 months after v0.1)

- Clean machine to first diagram in under 5 minutes on Windows, macOS and Linux (checked in CI).
- Import corpus: anonymized captures for at least 6 platforms as tests; at least 3 parsers or fixes contributed by others.
- 5 external contributors with merged PRs; median first response on issues under 7 days.
- 300 GitHub stars and a listing in awesome-network-automation.
- Netcasso diagrams seen in at least 5 third-party posts, talks or docs.

## Risks

- **Importer is the trust-maker and the largest maintenance surface.** ~700 lines of regex parsers against CLI output that varies by version. Mitigation: capture corpus as tests, explicit "not recognised" errors, easy path to contribute a capture.
- **Engine is scripts, not a package.** `sys.path` inserts, paths relative to `__file__`, `main(argv)` with `sys.exit`, output via `print`, and no test suite beyond the examples. Packaging needs golden-file regression tests first.
- **Layout on real networks above ~30 nodes.** With no drag-and-drop, the only fixes are `pos` in YAML or draw.io. Likely the top complaint.
- **YAML as the only edit path** will lose some of the target audience. Mitigation: form controls for the common options, strong error messages, examples.
- **PNG export today needs Playwright + Chromium.** Plan is in-browser rasterisation; proven in Phase 3 (Firefox prototype; design in ADR 0005).
- **Pasted configs contain secrets.** Bind to localhost only, keep input in memory, never log content.
- **Icon hygiene.** The working copy still carries Cisco, Fortinet, Palo Alto and GPL icon sets. Only the clean public tree enters the repo, and `scripts/check_clean.py` guards it.
- **Solo maintainer with a day job.** v0.1 scope has to stay this small.

## Open questions

1. ~~Repo access~~ Closed: repo bootstrapped clean in m0 (`m0-bootstrap`, commits 8755d40..770d432); GitHub remote added later, private until Phase 5.
2. ~~Does the Claude skill keep shipping from the same repo as the app?~~ Decided in [Phase 3](phase-3-architecture.md) (approved 2026-12-01): one repo; the skill is built from the package (ADR 0010).
3. ~~Stateless or workspace folder?~~ Decided: stateless for v0.1 (files in, files out; nothing stored between sessions).
4. ~~Vendor product names in examples and fixtures~~ Closed by the m0 data audit: see [data-audit.md](data-audit.md) and the fixture exception in CLAUDE.md.
5. Is `netcasso` free on PyPI, and are the success targets above the right order of magnitude?
