# Netcasso app: Phase 4, roadmap

Status: **approved 2026-12-02**, with the changes listed in section 8. Builds on [Phase 1](phase-1-project-definition.md),
[Phase 2](phase-2-requirements.md) and [Phase 3](phase-3-architecture.md) (all approved) and the
ADRs in [`docs/adr/`](../adr/).

This document orders the work from here to v0.1. It contains no code. Phase 5 (repo setup and
CI) comes first, then the build milestones m1 to m10.

## 1. Rules for every milestone

- **Size.** One weekend each: 8 to 12 hours of work with Claude. A milestone estimated above 12
  hours is marked 1.5 weekends, and its risk line says what slides out if it runs over.
- **Branch and commits.** One branch per milestone (`p5-repo-setup`, `m1-package`, …), small commits,
  and `pytest -q` green after every commit. Nothing goes to `main` without approval.
- **Migration steps.** The ten steps of Phase 3 section 3.4 are done in order. Each one is
  finished inside a single milestone (table in 1.1).
- **Checks.** Each N- check lands in the milestone that builds its feature. There is no separate
  hardening milestone. The release milestone (m10) runs only the checks that can't happen
  earlier: the timed clean-VM install, Safari, Chrome and Edge as the Windows default browser,
  the N-07 targets, and a short N-12 pass by hand.
- **Definition of done.** Every milestone ends with a checklist you can run by hand, then done /
  decided / open. Then work stops until you give the go-ahead.
- **Goldens.** Only the two planned golden changes happen: the `import-dc-lldp` regeneration (m3)
  and the new `raster.svg` files (m9).

### 1.1 Migration steps by milestone

| Step | Change (Phase 3, 3.4) | Milestone |
|---|---|---|
| 1 | `pyproject.toml`, `git mv` into `src/netcasso/`, `resources.py`, shims | m1 |
| 2 | `api.py`, result dataclasses, `main()` moved into `cli.py` | m2 |
| 3 | Drop the `.layout.json` write; `--no-cache` becomes a no-op | m2 |
| 4 | Every output written with `newline="\n"` | m2 |
| 5 | Sorted flash rings (landed early in P5), date precedence, hash-seed pin removed | m3 |
| 6 | Importer: in-memory captures, sorting, rejections, notes (the planned regeneration) | m3 |
| 7 | CLI `import|validate|render`; `netcasso` alone starts the app | m4 |
| 8 | carbon removed from the public `default_sets` | m7 |
| 9 | User icons folder | m8 |
| 10 | `rasterprep.py`, `raster_ready=True`, new `raster.svg` goldens | m9 |

### 1.2 Overview

| # | Milestone | Steps | Hours | Weekends |
|---|---|---|---|---|
| P5 | Repo setup and CI on three OSes | none | 10–12 | 1 |
| m1 | Package skeleton | 1 | 8–12 | 1 |
| m2 | Library API, Windows parity | 2–4 | 10–12 | 1 |
| m3 | Determinism and importer | 5–6 | 12–16 | 1.5 |
| m4 | **Walking skeleton**: CLI, secure server, paste → diagram → SVG | 7 | 12–16 | 1.5 |
| m5 | Editor, validation, live preview, gallery | none | 8–12 | 1 |
| m6 | Import UI and robustness | none | 10–12 | 1 |
| m7 | Style controls and YAML round-trip | 8 | 8–10 | 1 |
| m8 | User icons folder, skill build, animated SVG and draw.io downloads | 9 | 10–12 | 1 |
| m9 | PNG and browser tests | 10 | 12–16 | 1.5 |
| m10 | Docs and v0.1 release | none | 8–12 | 1 |
| | **Total** | | **108–142** | **12.5** (15 with contingency, section 6) |

The walking skeleton lands in m4, the fourth build milestone. It can't come earlier: pasting a
capture needs in-memory import (step 6, m3), and that needs the package (m1) and the API (m2).
None of these steps can be skipped without writing captures to disk, which N-03 forbids.

## 2. Phase 5: repo setup and CI

**Goal.** Before any file moves, the repo is ready to be public, and CI runs the existing golden
tests on Windows, macOS and Linux. Windows problems then show up against today's tree.

**Scope**
- `LICENSE` for the project code. Recommendation: **Apache-2.0**. It is the licence carbon
  already uses, it includes a patent grant, and it suits a tool that companies will run. MIT is
  the simpler alternative. Decided: **Apache-2.0**, with a `NOTICE` file crediting the icon
  sources (Netcasso originals CC0-1.0, IBM Carbon Apache-2.0). There is no `pyproject.toml` yet:
  m1 adds `license = "Apache-2.0"` (and `license-files`) when it creates it.
- PyPI name check for `netcasso` (O5). Checking is a read-only lookup. Reserving the name would
  mean publishing a placeholder, which is an outward-facing action: ask first.
- `README.md` rewritten: what it is, status (pre-alpha), the planned install command, licence,
  and a link to the plan.
- `CONTRIBUTING.md`: dev setup (the commands in CLAUDE.md), golden test rules, the data-hygiene
  rules, how to anonymize and contribute a capture, and one branch with small commits per change.
- `SECURITY.md`: how to report a vulnerability privately (GitHub private advisories). The app
  handles pasted configs, so this is needed from the first public day.
- `CODE_OF_CONDUCT.md`: Contributor Covenant 3.0; the contact is a placeholder you fill in.
- `.github/ISSUE_TEMPLATE/`: bug report, "capture not recognised" (with an anonymization
  checklist and a warning never to paste secrets), and feature request. `config.yml` turns off
  blank issues. A pull request template with the checklist: tests, `check_clean`,
  `check_data`, golden diffs explained.
- **N-10 data-hygiene check**, `tools/check_data.py` (stdlib only).
  - Global IPv4 and IPv6 outside RFC 5737 and RFC 3849.
  - Universally administered unicast MACs, in colon, dash, Cisco dotted, Huawei
    `xxxx-xxxx-xxxx` and Cisco phone `SEP<12 hex>` forms.
  - Secrets: config lines (IOS, FortiOS, Junos, VRP, SNMPv3, `crypto isakmp key`), crypt
    password hashes anywhere, and private-key blocks. Values are never printed.
  - FQDNs outside example domains, in example, test and fixture data only.
  - Emails other than GitHub noreply and example domains.
  - `--history` scans every blob reachable from any ref.
  - A reviewed allowlist, `tools/check_data.allow`, where each entry has a reason. The check runs
    in CI and can be used as a pre-commit hook.
- **CI** (`.github/workflows/ci.yml`, GitHub Actions; actions pinned by commit SHA):
  - Linux: Python 3.10, 3.11, 3.12, 3.13 and 3.14 (N-06).
  - Windows and macOS: 3.10 and 3.14.
  - Each job: install `requirements-dev.txt`, run `pytest -q`, `scripts/check_clean.py`,
    `validate.py` on every example, and `tools/check_data.py`.
  - The workflow token is read-only (`permissions: contents: read`), and checkout keeps no
    credentials.
- **Windows golden tests (E5).** Today `Path.write_text` writes CRLF on Windows, so every render
  golden fails there until step 4 (m2). The render golden tests are marked
  `xfail(strict=True, raises=E5LineEndings)` on Windows only, with the reason "E5, fixed by
  migration step 4". `E5LineEndings` is raised only when line endings are the sole difference,
  so a crash or a real diff still fails. Strict means CI fails if they start passing, so the
  marker can't outlive the fix. m2 removes it.
  The importer test already passes on Windows, because `read_text` folds line endings. This is a
  test-harness change only: no golden and no engine file changes.
- **CI minutes.** The repo is private, so GitHub Actions minutes are limited, and Windows and
  macOS runners use the quota faster than Linux (macOS the fastest). While the repo is private:
  - Linux jobs run on every push, pull request, scheduled and manual run.
  - Windows jobs run only on pull requests to `main` and on manual dispatch
    (`workflow_dispatch`).
  - macOS jobs run only on a weekly schedule (cron, Mondays), on `v*` tags and on manual
    dispatch, not on pull requests (amended 2026-12-02). They use a pinned image (`macos-26`,
    the newest GA label) instead of `macos-latest`, bumped by hand.
  - The last step of P5, making the repo public, removes the limit: macOS comes back on pull
    requests, and from then on all three OSes run on every push
    ([`pre-publication-checklist.md`](pre-publication-checklist.md), section 7).
- **Last step: make the repo public.** Only after `LICENSE`, `README.md` and `CONTRIBUTING.md`
  are merged. Before switching, you run
  [`pre-publication-checklist.md`](pre-publication-checklist.md):
  - history-wide scans for emails, forbidden paths, vendor icon folders and personal-only
    markers;
  - `check_data.py --history` and `check_clean.py`;
  - moving `prompts/` out;
  - your name in README and `authors`;
  - the CoC contact, private vulnerability reporting and Dependabot for GitHub Actions.

  Making the repo public is an outward-facing action: it needs your explicit go-ahead on the day.

**Covers.** N-04 (CI part), N-06 (matrix), N-10, N-11 (`check_clean.py` in CI), N-14 (goldens
on three OSes).

**Depends on.** Nothing.

**Done when (by hand)**
1. The CI page shows green Linux jobs for 3.10–3.14 on the P5 branch.
2. A manually dispatched run shows green Windows and macOS jobs, with the render goldens reported
   as expected failures on Windows only.
3. Add a file with `198.51.100.7`: the check passes. Replace it with a public address outside the
   documentation ranges, a MAC with a universally administered OUI, or an `enable secret` line:
   `check_data.py` fails and names the file and line. Remove the file. (The test values aren't
   written here, because this doc is scanned by the same check.)
4. `LICENSE`, `README.md`, `CONTRIBUTING.md`, `SECURITY.md` and three issue templates exist. The
   "new issue" page offers the three templates.
5. The history scan report is clean, or every finding has been reviewed. The repo is public.

**Main risk.** macOS or Windows break for a reason other than E5 (paths, encoding, the
subprocess environment). It's cheaper to find that now than after the file move. If it takes over
the weekend, the public switch moves to the start of m1.

## 3. Build milestones

### m1: package skeleton (step 1)

**Goal.** The engine is an installable package with the `src/` layout. Every old command still
works.

**Scope.** This is step 1 of Phase 3 (3.4). It is the basis for the step-1 plan, with the two
review notes added.
- Add `pyproject.toml`:
  - setuptools as the build backend, PEP 621 metadata;
  - `license = "Apache-2.0"` and `license-files = ["LICENSE", "NOTICE"]` (decided in P5);
  - `requires-python = ">=3.10"`;
  - package data for `data/**` and, later, `server/static/**`.
- `git mv` the six engine modules into `src/netcasso/engine/`. Move the assets, schema and
  examples into `src/netcasso/data/`.
- Switch to relative imports. No `sys.path.insert` is left in the package.
- Add `resources.py` using `importlib.resources`, with the manifest and schema parsed once.
- The old `skill/netcasso/scripts/*.py` become shims of about ten lines each.
- Move `check_clean.py` to `tools/`. Update `build_release.py` and the test paths.
- **Dependency floors (review note 1).** A floor must be a version that CI installs and tests.
  - Today's `jsonschema>=3.2` has never been tested: everything has run on 4.26 (Phase 3, 14).
  - Proposal: a `min-versions` CI job on Linux with Python 3.10 installs exactly the floors and
    runs the full suite. That is the oldest Python, and the one where old versions still have
    wheels.
  - Floors to try first: PyYAML 6.0.1 and jsonschema 4.18.0, the first release with
    `referencing` (E6), so the dependency tree has the same shape as the latest one.
  - Ceilings: `<7` and `<5`. If a floor fails, it goes up until the job is green, and the floor
    in `pyproject.toml` is whatever that job installs.
  - **Result (m1, 2026-12-02):** the first floors held. The `min-versions` job installed
    PyYAML 6.0.1 and jsonschema 4.18.0 on Python 3.10 and passed the full suite (145 tests).
    `pyproject.toml` declares `PyYAML>=6.0.1,<7` and `jsonschema>=4.18.0,<5`.
    `requirements-min.txt` holds the floors, and a test keeps the two in step.
- **Import fixtures (review note 2).** Decide whether they ship in the wheel or move to
  `tests/`. Recommendation: split them.
  - The two demo sets (`cisco-cdp`, `multivendor-lldp`, 48 KB with their stored specs) ship in
    `data/examples/import/`. They feed a "load sample captures" button (m6), the R-02 acceptance
    test and the skill's `references/import.md`.
  - Future contributed captures, the growing corpus of the Phase 1 success measure, go to
    `tests/fixtures/captures/` and never ship.
  - CLAUDE.md's fixture exception is extended to that folder.
  - **Decided (m1):** split as recommended. `tests/fixtures/captures/README.md` describes the
    folder, and `tools/check_wheel.py` fails if `tests/` ever reaches the wheel.
- **Install job (N-05, first form).** On each OS:
  - build the wheel with `pip wheel . --no-deps` (no new `build` dependency);
  - install it into a fresh venv;
  - render an example through the shim against the installed package;
  - check the wheel is under 10 MB;
  - list the wheel and fail on any icon folder that is not a CC0-1.0 or Apache-2.0 manifest set
    (N-11, checked on the artefact).

  Also one job on an Ubuntu 22.04 runner with the system Python 3.10. The job switches to
  `pipx install` and `netcasso render` in m4, once the entry point exists.
  - **Built (m1):** `tools/ci_install_check.sh`. Beyond the list above, it also renders with
    `python -m netcasso.engine.*` from a folder outside the checkout, so the wheel alone is
    proven.
  - `tools/check_wheel.py` also fails when anything outside `netcasso/` and its dist-info ships
    (`tests/`, `skill/`, `tools/`) and when LICENSE or NOTICE is missing from the dist-info.
  - The 22.04 job carries a note: if that runner is retired, the same steps run in an
    `ubuntu:22.04` container.
  - First run: the wheel is 290 KB and installs on Linux, Windows, macOS and 22.04's system
    Python 3.10.12 with its own pip.
- **Constraints file (N-09).** `constraints.txt` with exact pins and hashes, used by CI. How it
  is generated is open (O-P4-2): `pip-compile` would be a new dev dependency.
  - **Decided at m1 approval:** exact pins, **no hashes**, used with `-c` by CI and the install
    check.
  - The pins cover the full set for Python 3.10–3.14 on three OSes, with `python_version` and
    `sys_platform` markers. rpds-py 2026.x dropped 3.10, so 3.10 keeps 0.30.0.
  - Dependabot for pip comes later.
  - Hashes, if wanted, come via pip-tools as a dev-only dependency, decided later. O-P4-2 is
    closed that way.

**Covers.** Step 1; N-05 (install job, wheel size); N-06 (`requires-python`, 22.04 job); N-09
(floors job, constraints); N-11 (wheel contents); N-14.

**Depends on.** P5.

**Done when (by hand)**
1. Fresh venv, `pip install -e .`, `pytest -q`: green, goldens identical.
2. `python skill/netcasso/scripts/render_svg.py <example> -o x.svg` works with the package
   installed, and also in a clean checkout without it installed (the shim finds `src/`).
3. `grep -rn "sys.path.insert" src/` finds nothing.
4. `git log --follow src/netcasso/engine/render_svg.py` shows the old history.
5. CI is green on three OSes plus the `min-versions` and install jobs. The Windows render
   goldens are still expected failures.
6. `unzip -l dist/*.whl` shows no vendor icon folder, and the wheel is under 10 MB.

**Main risk.** Asset paths the move breaks in places tests don't reach (`add_icons`,
`bundle_icons`, `build_release`). Mitigation: the install job renders from the wheel, not the
tree, and `build_release.py` runs once by hand.

### m2: library API and Windows parity (steps 2, 3, 4)

**Goal.** The engine is callable as functions over data, writes no cache, and gives the same
bytes on every OS.

**Scope**
- Step 2: `api.py` with the functions and result dataclasses of Phase 3 (3.2), deep copy on
  input. Each `main()` moves into `cli.py`, so `print` and `sys.exit` live only there. Add the
  in-process golden test (same golden files, through the API) and the "same spec object rendered
  twice" test (condition 4).
- Step 3: the `.layout.json` write goes. `--no-cache` is accepted as a no-op. `SKILL.md` step 6
  loses its `*.layout.json` mention.
- Step 4: `newline="\n"` on every write. The Windows `xfail` marker from P5 is removed, and the
  render goldens now pass on Windows.

**Covers.** Steps 2–4; N-03 (no cache file); N-08 (OS part); N-14. Prepares R-06, R-09 and R-17
(the API returns notes and errors as data).

**Depends on.** m1.

**Done when (by hand)**
1. `pytest -q`: green; the in-process golden test runs every example.
2. CI on Windows: render goldens pass with no `xfail` left.
3. Render with the shim into an empty folder: only the output file appears (no `.layout.json`).
4. `python -c "import netcasso; print(netcasso.render_svg(netcasso.load_spec(open('<example>').read())).svg[:80])"`
   prints SVG and nothing else.
5. `grep -rn "print(\|sys.exit" src/netcasso --include=*.py` finds them only in `cli.py`.

**Result (m2, 2026-12-02).** PR #3, branch `m2-api`, one commit per step.
- `netcasso.api` holds `load_spec`, `validate`, `render_svg`, `render_anim`, `render_drawio` and
  `can_animate`, with frozen result dataclasses and `SpecError(.issues)`.
  - `render_*` validate first.
  - YAML errors give a line and column, never the source text (N-03).
- `netcasso` re-exports the API lazily (PEP 562), so `python -m netcasso.engine.*` doesn't import
  the engine twice.
- `date=`, `import_captures` and `raster_ready=` are added with steps 5, 6 and 10, not stubbed.
  `Issue.path`/`line` stay `None` until the YAML editor maps them (m5/m7).
- Five `main()`s moved, not six (`iconlib` never had one). The engine modules keep a two-line
  `__main__` that hands over to `cli.py`.
- Main-risk check: every `SKILL.md` command, plus `--no-scenes`, the importer options and the
  error cases, was compared with `main` after each commit.
  - Outputs are byte-identical.
  - The only message change is the shorter YAML error.
- Step 4 covers every text write in `src/`, `skill/` and `tools/`; an AST test enforces it. The
  strict Windows xfail went in the same commit as the fix. The golden test now asserts LF on
  every OS, and the importer test compares bytes.
- Dependabot (pip and actions, weekly, grouped) landed first; `requirements-min.txt` is
  excluded.

**Main risk.** Moving six `main()`s at once breaks an argument the golden tests don't use.
Mitigation: run every command documented in `SKILL.md` by hand before the last commit.

### m3: determinism and importer (steps 5, 6)

**Goal.** The same input gives the same output whatever the hash seed or capture order. The
importer works from text and says no clearly.

**Scope**
- Step 5:
  - `sorted(changed)` for the flash rings: **already done in P5** (commit "Iterate flash-ring
    targets in sorted order"), because Python 3.10 hashes strings with siphash24 and 3.11+ with
    siphash13, so even `PYTHONHASHSEED=0` gave 3.10 another ring order. No golden changed;
  - the date precedence `date=`, `meta.date`, `SOURCE_DATE_EPOCH`, then today (ADR 0006),
    including the new optional `meta.date` schema field;
  - the `PYTHONHASHSEED=0` pin removed from the tests. It stays until here, because other set
    loops may exist that only random seeds will show.
- Step 6:
  - `Capture(name, text)` objects; `HUAWEI_HINT` passed as an argument;
  - captures sorted by (hostname, text); CSV given as text;
  - `Rejection` for unrecognised, empty and CSV-looking input (R-07), and bad CSV rows rejected
    by line number;
  - structured `Note(kind, device, port, text)` (R-06);
  - the planned `import-dc-lldp` regeneration (stored spec, static SVG, draw.io), with the diff
    explained in the commit message;
  - the importer test runs sorted, reversed and shuffled orders.
- `--anonymize` fixed (R-04, added during m3): no original hostname in node ids, labels,
  sublabels, link ids, notes or rejections.

**Covers.** Steps 5–6; N-08 (seed and order parts); R-02, R-03, R-04, R-06, R-07 and R-21 at the
library level (the UI comes in m4 and m6); R-28 (Junos and VRP parse through the same path).

**Depends on.** m2.

**Done when (by hand)**
1. `pytest -q`: green on three OSes, with random hash seeds and shuffled capture orders.
2. `git show --stat` on the regeneration commit lists exactly the three `dc-lldp` files plus
   code. The message explains the 56-line diff.
3. In Python: import the three `cisco-cdp` captures as `Capture` objects: 7 devices, 8 links.
   Add a CSV text as a capture: it is rejected with the "paste it in the CSV box" hint, and the
   others still import.
4. `SOURCE_DATE_EPOCH=0` gives the byline `1970-01-01`. `meta.date: "2026-01-02"` overrides it,
   and `--date` overrides both.

**Main risk.** The importer refactor is the largest engine change, and module state hides in more
places than `HUAWEI_HINT`. If it overruns, the structured notes slide to the start of m4: they
are needed only for the review list in m6.

**Result (m3, 2026-12-04).** Branch `m3-determinism`, one commit per step plus the anonymize fix.
- Step 5: the byline date comes from `date=`, then `meta.date`, then `SOURCE_DATE_EPOCH`, then
  today (ADR 0006). The `PYTHONHASHSEED=0` pin is gone; no other set loop showed up.
- Step 6: `import_captures(captures, csv_text=...)` with `Capture`, `Note`, `Rejection`,
  `ImportResult` and `CaptureImportError`. Captures sort by (hostname lower-cased, hostname,
  text, name); every order of both fixture sets gives the same bytes. Note kinds are
  `one-sided`, `guessed-vendor`, `port-conflict`, `parallel` and `shared-segment`.
- The planned `import-dc-lldp` regeneration: node order only (agg-1 first), links l1–l4
  renumbered, same nodes, links, ports and kinds. `campus-cdp` is byte-identical.
- `--anonymize` leaked hostnames through node ids (and so link endpoints and segment ids),
  note texts and rejection names (a file name is often the hostname). Now ids come from the
  labels, notes are written through the labels, and an anonymized rejection is named
  "capture N". A test imports both fixture sets with anonymize on, renders the spec, static,
  animated and draw.io outputs, and finds no fixture hostname, domain, file stem or IPv4
  address in them, in the notes, rejections, summary or CLI output. A synthetic set covers the
  five note kinds. No golden changed.
- R-06's acceptance case could not fire: a capture left out makes that device a
  neighbour-only node, and one-sided needs both ends captured. The case now deletes one
  neighbour line instead; R-32 (should, m6) counts neighbour-only devices in the summary.
- Still in anonymized output: the model (`C9200-48P`, `DCS-7280SR3-48YC8`), and for a Huawei
  name the model part guessed from the hostname (`S5735`). R-04 says models are removed;
  see Open (O-P4-5, closed in the follow-up: platform models stay without versions, models
  guessed from the hostname go).

### m4: walking skeleton (step 7 and server)

**Goal.** End to end: run `netcasso`, the browser opens, paste captures, see the diagram,
download the SVG.

**Scope**
- Step 7:
  - `netcasso import|validate|render` with argparse;
  - `netcasso` alone starts the app;
  - entry point in `pyproject.toml`, and `python -m netcasso`;
  - the install job switches to `pipx install <wheel>` then `netcasso render`.
- Server (`server/app.py`, `server/security.py`), per Phase 3 section 4:
  - binds to 127.0.0.1 with no `--host` option; port 0 by default;
  - token in the URL fragment (ADR 0013);
  - every check in 4.4 in order: Host, Origin, Sec-Fetch-Site, token, method, body size before
    reading, static allowlist;
  - CSP and the other headers;
  - one lock around render and import;
  - an access log with only method, path (no query string), status and timing. Request
    bodies and error text are never logged (N-03).
  - Tests: one or more per row of 4.4 (condition 1).
- **Skeleton page.** Plain HTML and ES modules with no build (ADR 0001):
  - one capture textarea with "add another";
  - an **Import** button (`/api/import`);
  - the preview as an `<img>` from a `blob:` URL (`/api/preview`);
  - **Download SVG** (`/api/render`).

  No editor, no live preview and no options yet. Making the page this small is deliberate: it
  proves the whole path, including the security layer, before any UI work.
- **N-01 offline:**
  - (b) an automated test makes every non-loopback `socket.connect` fail, then drives the CLI and
    the server;
  - (c) the CSP allows only the page's own origin;
  - (a) the `unshare -rn` run is done by hand.

**Covers.** Step 7; R-01; R-02 (UI, basic); R-12; R-17; N-01; N-02; N-03 (log rule); N-05 (pipx
form); N-07 (app start ≤ 3 s).

**Depends on.** m3.

**Done when (by hand)**
1. `pipx install dist/*.whl`, then `netcasso`. The browser opens the app, and the terminal prints
   the URL with `#k=`.
2. Paste the three `cisco-cdp` captures and press Import: 7 devices and 8 links in the preview.
   Download SVG, turn networking off, open the file: it looks the same as the preview.
3. `ss -ltnp | grep python` shows only `127.0.0.1:<port>`.
4. `curl -H 'Host: attacker.example' …` gets 421. A POST with a foreign `Origin` gets 403.
   Without the token: 401. `GET /../pyproject.toml`: 404.
5. `unshare -rn netcasso --no-browser` then a curl over loopback: everything works.
6. `netcasso --help` lists exactly `import`, `validate` and `render`. `netcasso validate` on a
   broken spec exits 1.

**Main risk.** The security layer plus the first front-end code in one weekend. If it overruns,
the automated N-01 socket test slides into m5. The server checks and their tests do not slide:
no page is served without them.

**Result (m4, 2026-12-04).** Branch `m4-skeleton`, one commit per item. Nothing slid: the
N-01 socket test is in. Three additions came with the plan's approval, and each has a test.
- Engine: an `icon:` is a manifest id and never a path. The validator rejects `..`, absolute,
  home and drive paths, backslashes and unknown ids, and the message names only the node. The
  renderers, called without validation, read no file for such a value. An escaping test puts
  `<script>`, `"><svg onload=x>`, `javascript:x` and `& < > " '` in every free-text field and
  parses the static, scene, animated and draw.io outputs (draw.io labels as HTML). Nothing
  needed fixing. A raw-text search would wrongly flag draw.io, whose escaped labels sit inside
  `value=` attributes.
- Server (`netcasso.server`): every 4.4 check in order, with a test per row. Three things the
  plan didn't name:
  - `default_request_version = "HTTP/1.0"`. Without it, the stdlib answers a malformed request
    line with a bare body: no status line and no security headers.
  - `server_bind` skips `getfqdn()`, which is a reverse DNS lookup.
  - `SO_REUSEADDR` is off on Windows, where it lets a second process bind a port in use.

  A repeated Host, Origin or token header is refused. Download names come from `slug()`: at
  most 80 characters, ASCII, Windows device names get `-diagram`, an empty title gives
  `diagram`.
- Page: plain ES modules, nothing inline, text set with `textContent` only. A headless Firefox
  run (Marionette) found one bug, now fixed: pasting the `#k=` address into a tab already open
  on `/` changes only the fragment, so the page didn't reload and never read the token. It now
  listens for `hashchange`. In that run, the 3 cisco-cdp captures gave 7 devices and 8 links,
  and the downloaded SVG equals `api.render_svg` byte for byte.
- Step 7: the old render mains and `import_main` share their cores with the subcommands, and the
  output and messages are byte-identical (tested). Time to the URL: 0.6–0.9 s on the dev VM.
  A Ctrl+C that arrived between printing the URL and serving escaped with a traceback; fixed.
- CI: the install job adds `pipx install <wheel>`, `netcasso validate|render` and
  `tools/smoke_app.py`. The whole script passes locally.
- By hand on the VM: items 3 and 4 pass (one socket on `127.0.0.1`; 421, 403, 401, 404).
  Item 5 can't run unprivileged here: the VM blocks user namespaces
  (`uid_map: Operation not permitted`). Use
  `sudo unshare -n sudo -u "$USER" sh -c 'ip link set lo up; netcasso --no-browser'` or run it
  on another box.
- Goldens identical throughout. Two items go to Open (O-P4-6, O-P4-7).

### m5: editor, validation, live preview, gallery

**Goal.** Edit the YAML with readable errors and a preview that follows typing.

**Scope**
- The textarea editor of 5.2:
  - Tab and Shift+Tab, Enter auto-indent, paste that turns tabs into spaces;
  - Esc then Tab leaves the editor, with a visible hint;
  - a line-number gutter.
- Validation errors as `links/32 (line 88): 'kind' is required`. Clicking one jumps to the line
  (R-20, kept as a should). The line numbers come from `compose()` marks.
- The last good preview stays visible, dimmed, while the spec is invalid.
- Live preview: 400 ms debounce, `seq` echo and `AbortController`.
- Manual render mode above about 2 s, with hysteresis and a checkbox (5.3).
- Gallery of the seven examples (`/api/examples`, R-08). Download YAML (R-16). Unsaved-edits
  warning on tab close (R-24).
- `tools/bench.py` and `tools/synthetic.py` (generic names, RFC 5737 addresses; the reference
  spec is 100 nodes with 4 spines). The CI job is **report-only**: it prints the numbers and
  never fails. The N-07 targets are checked by hand at release (m10).
- **N-12 pass** for everything built so far: keyboard only, visible focus, labels on every
  control, contrast in light and dark, errors in text (not colour alone).

**Covers.** R-08, R-09, R-10, R-13, R-15, R-16, R-20, R-24; N-07 (bench); N-12 (first pass).

**Depends on.** m4.

**Done when (by hand)**
1. Open `fw-ha-failover` from the gallery and rename a label: the preview updates without a click.
2. Delete `kind:` from a link: the error names the link, its index and the line. Click it: the
   cursor is on that line. The old preview stays, dimmed. Undo: the error clears.
3. Paste a 10-spine, 300-node synthetic spec (`python tools/synthetic.py --spines 10 --nodes 300`):
   the manual Render button appears with the timing message. (100 nodes render in about 0.3 s
   warm, so they never reach the 2 s switch; changed in m5.)
4. Do steps 1 and 2 with the keyboard only. Focus is visible throughout.
5. Download the YAML, reload the page, paste it back: identical preview.
6. The CI bench job prints its numbers and is green.

**Main risk.** Editor key handling differs between Firefox and Chromium (`execCommand`
undo). The automated browser tests come only in m9, so check by hand in both browsers here.

**Result (m5, 2026-12-12).** Branch `m5-editor`. Two changes of scope, both agreed at the
plan: the animated SVG and draw.io downloads (R-13, R-15) moved here from m8, and error
messages carry a path and a line but no value from the spec, not even an id (O-P4-6 closed).
- Validator: every issue is `path (line N): message`, e.g. `links/0 (line 19): 'kind' is
  required`. Paths are schema keys and list indices only; schema errors use one template per
  jsonschema keyword. `api.check_text` parses once (`engine/yamlpos.py`) and gives the lines.
  The CLI and the skill's `validate.py` print the same text. YAML errors drop anything PyYAML
  quotes (a character, an alias, a tag). The renderer's label warnings reach the page as counts.
- Server: `/api/preview` adds `ms` and `stem`; `/api/render` does `anim` and `drawio`;
  `/api/examples` serves the seven examples from a table read at start. Every route in
  `app.ROUTES` is covered by one security test (token, Origin, Host, method, length, size,
  JSON, unknown keys).
- Page: the editor, live preview, manual mode, problem list, gallery, four downloads and
  the R-24 warning, as planned. `execCommand("insertText")` refused: the text is set
  directly, without undo for that step (tested).
- Tests: contrast of every colour pair in both themes, labels on every control, and a Firefox
  run over geckodriver (stdlib WebDriver, no dependency, `NETCASSO_BROWSER_TESTS=1`): keys,
  copy and paste, undo, the fallback, gallery, error jump. Skipped in CI until m9.
- Bench (dev VM, warm): preview 30 nodes 0.03 s, 100 nodes 0.17 s median. Rendering grows
  faster than linearly: 10 spines and 300 nodes take 2.4 s, 600 nodes 10 s, 1000 nodes 56 s.
  **Done-when 3 uses 10 spines and 300 nodes**: at 100 nodes the 2 s switch never fires. In
  headless Firefox the 300-node spec showed the manual Render note, and one fast manual render
  turned live preview back on.
- Commits: the editor, preview, gallery and downloads went in as one commit: they share
  `app.js` and none works alone.
- Not done here: Chromium by hand (not installed on the dev VM), `check_drawio.py` (needs
  `npm install mxgraph`), the N-12 pass by hand (`docs/manual/n12-checklist.md`).
- Goldens identical throughout.

### Fix: CDP + LLDP of one host (branch `fix-cdp-lldp-merge`, 2026-12-15)
Tests on a real network (data not shareable) showed CDP + LLDP captures of one switch split in
two, with every shared neighbour duplicated as `-2`. A synthetic fixture,
`tests/fixtures/captures/cisco/cdp-lldp-radio/`, reproduces it. Decided:
- **Split rule.** A cabling contradiction counts only between two captures of the same protocol.
  A neighbour whose port id is a MAC address (four spellings) never counts; capabilities play no
  part. CDP and LLDP captures of one hostname always merge. Identity checks (management address,
  serial, chassis ID) still split. The uncaptured-neighbour split never fires between halves of
  one hostname.
- **L2 radio.** Where CDP and LLDP disagree on a port and LLDP sees exactly one MAC-port-id
  bridge, the drawing is device -> bridge -> what CDP saw (note `l2-bridge`).
- **Names.** Matching ignores domain (whole or truncated), serial suffix and case. Two untruncated
  names that differ only by domain stay two devices, with a note.
- **Vendor.** Label hints start the label or a space-separated word. CLI style and CDP platform
  beat hostname guesses; a CDP capture's style beats an LLDP capture's.
- **Info level.** Validation has an `info` level (API `Validation.info`, CLI `info`, preview
  `info`, a muted line on the page). The per-vendor neutral-icon warning is replaced by one line.
- **Vendor labels.** The most common neutral-icon vendor is stated once in the subtitle
  ("Vendor: X unless labelled"), unless the subtitle already names it (whole word, any case);
  only other vendors get a label prefix; vendors with installed icons are not mentioned. Four
  goldens changed on purpose (fw-ha-failover, fw-ha-lan, import-campus-cdp, import-dc-lldp),
  regenerated with `--update-golden` and committed as written (1970-01-01 byline).

### m6: import UI and robustness

**Goal.** Import as Phase 2 describes it: several captures, CSV, options, a review list and
clear rejections. Bad input never takes the server down.

**Scope**
- Capture slots and drop files, read in the browser as text. A CSV box (R-03). The anonymize and
  drop-endpoints options (R-04). A "load sample captures" button (the demo sets from m1).
- The review list of notes (R-06) and the rejection list naming the slot (R-07). The summary
  counts devices seen only as neighbours (R-32). A local page
  that explains how to anonymize and contribute a capture (R-25). Junos and VRP are labelled
  "experimental" (R-28).
- Running-config in the same capture passes through (R-21: the importer already supports it).
- Optional per-slot "device name" override: the name typed there replaces the hostname read
  from the capture (two lab boxes both called "Switch", a capture without a prompt). Added
  after the duplicate-hostname fix (branch `fix-duplicate-hostnames`).
- **N-13:**
  - 2 MB per file and 25 MB per request, checked in the browser first, then on the server;
  - the `compose()` pre-pass refuses more than 100 aliases or nesting deeper than 50;
  - every handler returns a known error class or "internal error in <stage>";
  - `--debug` tracebacks with the input stripped;
  - a path-traversal test on `icon:`.
- **N-03 canary test**, automated: `CANARY-7f3a` in a hostname, an address comment and a config
  line. Run every route, including failing ones, then grep the console output, `$HOME`,
  `$TMPDIR` and the package dir.

**Covers.** R-02, R-03, R-04, R-06, R-07, R-21, R-25, R-28, R-32; N-03; N-13.

**Depends on.** m4 (m5 for the shared error display).

**Done when (by hand)**
1. Import `multivendor-lldp` with the `Et1 leaf1.dc.example` line deleted from `spine1.txt`:
   the list shows a "one-sided" note naming `leaf1` and `Eth49/1`. Then leave `spine1.txt` out:
   the summary reads 6 devices, 3 with captures and 3 seen only as neighbours, `SPINE1` among
   them (R-32).
2. Paste random text in one slot and good captures in the others: one error names that slot, and
   the rest import.
3. Import `cisco-cdp` with anonymize on, download the spec, SVG and draw.io, then grep them for
   every fixture hostname, IP and serial: 0 hits.
4. Drop a 3 MB file: refused, with its name. Drop fifteen 1.9 MB files: refused, with a message
   about the total. Paste a billion-laughs spec: an error within 2 s, and the server keeps
   running.
5. The canary test is green on three OSes.
6. A port-conflict note shows the port as the capture names it (`Gi0/1`), not the internal key
   (`1g0/1`). Fixed in the engine on branch `fix-duplicate-hostnames`; m6 checks it in the UI.

**Main risk.** Anonymize (R-04) leaks through a field nobody looked at (descriptions, the
platform string in notes). Mitigation: the grep in step 3 runs over every output format, not
only the spec.

### m7: style controls and YAML round-trip (step 8)

**Goal.** Style controls change the YAML without destroying the user's comments or key order.

**Scope**
- `yamledit.py`: splice and verify (8.1), plus a test for every row of 8.2 (condition 2).
  `/api/set`.
- Controls (R-11): icon set (the four CC0 sets plus carbon), theme, layout style, label density,
  canvas. Each one owns one key. On a fallback, the R-05 warning with Cancel and Rewrite.
- Step 8: carbon removed from the public `default_sets`, with the test that default renders
  draw CC0 icons only.

**Covers.** Step 8; R-05; R-11; N-11 (default renders are CC0 only).

**Depends on.** m5.

**Done when (by hand)**
1. Open `spine-leaf-evpn` and change the theme. Every comment and the key order are unchanged;
   only `theme` differs.
2. Pick dark theme and the mono set, download the spec, render it with `netcasso render`: the
   same SVG as the app's download, byline date apart.
3. Put `theme: *th` in a spec and change the theme: the warning appears, and Cancel leaves the
   text untouched.
4. Change each control in turn: the preview and the matching YAML key both change.

**Main risk.** A splice case not in the 8.2 table produces a wrong edit. Mitigation: verify by
reload on every splice (step 7 of 8.1), so the worst case is a fallback, never a silent change.

### m8: user icons folder, skill build, animated SVG and draw.io (step 9)

**Goal.** User vendor packs work in the app, CLI and skill build. The last two download formats
that need no browser work are in place.

**Scope**
- Step 9 (ADR 0012):
  - `userdirs.py`;
  - the overlay merge in `resources.py`, with clashing ids ignored and a warning;
  - path containment (no `..`, no symlinks out of the folder);
  - `add_icons.py` moved into the package and writing to the folder;
  - tests run with `NETCASSO_ICONS_DIR` set to an empty folder.
- `tools/build_skill.py` replaces `build_release.py` (ADR 0010):
  - the public build is the default;
  - `--extra-icons` reads the user icons folder;
  - output goes to `dist/` only;
  - the personal profile is removed.
- Downloads: animated SVG (R-13) and draw.io (R-15) moved to m5 (2026-12-12).

**Covers.** Step 9; R-31 (without the UI listing, section 8); N-13 (icon path
containment).

**Depends on.** m7 (step order).

**Done when (by hand)**
1. `python -m netcasso.add_icons <folder>` with a test pack, then restart the app: the pack's
   icons render. Point `NETCASSO_ICONS_DIR` at an empty folder: they are gone.
2. A pack entry with `file: ../../etc/passwd` is refused at startup with a warning.
3. `python tools/build_skill.py`: `dist/netcasso.skill` holds no `server/`, and the skill's
   documented commands work from the unpacked build.
4. `fw-ha-failover`: the downloaded animated SVG plays in Firefox and Chrome. `spine-leaf-evpn`:
   the option is disabled, with the reason shown.
5. A draw.io download opens in draw.io desktop offline with every node editable.
   `check_drawio.py` passes.

**Main risk.** Per-OS config paths on macOS and Windows behave differently from Linux. CI covers
`userdirs.py` with the environment variable set and unset on all three OSes.

### m9: PNG and browser tests (step 10)

**Goal.** PNG download in Firefox and Chrome or Edge without Playwright at runtime, with the
browser behaviour tested automatically.

**Scope**
- Step 10: `rasterprep.py` (inline the icons, prefix their IDs, extend the background, leave
  unsafe icons embedded with a warning), plus unit tests. The new
  `tests/golden/<example>/raster.svg` files are written once and reviewed by eye.
- `png.js`:
  - warm any remaining embedded images first;
  - `decode()` then draw to a canvas at the chosen scale;
  - cap at 16.7 million pixels and 16,384 per side, with a note in the UI.
- Browser test job:
  - Playwright, dev-only and pinned (N-09);
  - Linux, on Chromium, Firefox and **WebKit**;
  - asserts: cold PNG, icon pixel count, 0 transparent pixels, stale previews dropped, and the
    editor's Tab, Enter and paste.

**Covers.** Step 10; R-14; R-30 (WebKit part); N-08 (PNG stays excluded); N-09 (Playwright
dev-only).

**Depends on.** m8 (step order); m5 (preview and editor under test).

**Done when (by hand)**
1. `fw-ha-lan` at 2× in Firefox and in Chrome or Edge: the PNG opens in an image viewer, matches
   the preview, and has no transparent rows.
2. `pip show` in the installed app's venv: no Playwright.
3. The browser job is green on all three engines.
4. `git diff --stat main` lists new `raster.svg` files and no other golden change.

**Main risk.** WebKit on Linux behaves differently from the Firefox prototype. If the WebKit
assertions can't be made stable in time, they become a known-failure job and R-30 (a should)
moves to v0.2. Chromium and Firefox stay required (R-14).

### m10: docs and v0.1 release

**Goal.** A tagged, installable v0.1 that a stranger can use from the README.

**Scope**
- Docs:
  - user guide (install, the five journeys, CLI);
  - an icon licence note (R-29);
  - `THIRD-PARTY.md` notices (N-11), and an "About / licences" page served by the app;
  - `CHANGELOG.md`.
- Release checks, by hand, from a checklist kept in `docs/`. Only checks that need the
  finished app or a clean machine are here; every other N- check was done in its feature
  milestone (N-01 and the CSP in m4, N-05 install jobs in P5 and m1, N-12 built in m5, N-13 in
  m6).
  - clean VM per OS: `pipx install` to first diagram in under 5 minutes, timed (R-01, N-05);
  - J1 and J4 in Firefox, Chrome or Edge, and Safari, including one manual Safari PNG check
    (N-04, R-30);
  - **Chrome and Edge as the Windows default browser**: the `#k=` fragment survives (the open
    point of ADR 0013);
  - **the N-07 targets**, checked by hand against the report-only bench numbers on the
    reference runner;
  - **N-12 pass, 15 minutes by hand**: J1 with the keyboard only (focus visible throughout),
    and the contrast of the light and dark theme colours with a contrast checker.
- Version `0.1.0`, a tag, and a PyPI upload. Publishing is outward-facing: you do it, or you
  approve each step. Trusted publishing from CI is an option to decide then (O-P4-4).

**Covers.** R-01 and R-29; N-04 (browser smoke test), N-05 (timed install), N-07 (targets) and
N-11 (notices), N-12 (release pass); ADR 0013's open point.

**Depends on.** m1–m9.

**Done when (by hand)**
1. On a clean VM per OS, `pipx install netcasso` then `netcasso`: the first diagram in under 5
   minutes, timed.
2. The release checklist is filled in, with every line passed or carrying a recorded,
   accepted exception.
3. The "About / licences" page lists every bundled third-party file. A CI diff against the
   bundled files is green.
4. The tag `v0.1.0` exists, and the PyPI page shows the README.

**Main risk.** A release check fails late (Safari, Windows with Edge). Mitigation: run the
browser checks once in m9 as a dry run, so m10 only confirms.

## 4. Traceability

Every must maps to at least one milestone. "Lands" is where it is built; "checked" is where its
acceptance test is first run by hand.

### Functional, must

| ID | Lands | Checked | Note |
|---|---|---|---|
| R-01 | m4 | m4, m10 | The 5-minute clean-VM timing is in m10 |
| R-02 | m3, m4, m6 | m6 | Library m3, skeleton m4, slots and drop m6 |
| R-03 | m3, m6 | m6 | |
| R-04 | m3, m6 | m6 | |
| R-05 | m7 | m7 | |
| R-06 | m3, m6 | m6 | |
| R-07 | m3, m6 | m6 | |
| R-08 | m5 | m5 | |
| R-09 | m2, m5 | m5 | |
| R-10 | m5 | m5 | |
| R-11 | m7 | m7 | |
| R-12 | m4 | m4 | |
| R-13 | m5 | m5 | Moved from m8 (2026-12-12) |
| R-14 | m9 | m9 | |
| R-15 | m5 | m5, m10 | Moved from m8; draw.io desktop check by hand |
| R-16 | m5 | m5 | |
| R-17 | m2, m4 | m4 | |

### Non-functional

| ID | Lands | Checked | Note |
|---|---|---|---|
| N-01 | m4 | m4 | (a), (b) and (c) with the server, including the CSP |
| N-02 | m4 | m4 | Every 4.4 row tested |
| N-03 | m2, m4, m6 | m6 | No cache m2, log rule m4, canary test m6 |
| N-04 | P5 | m10 | CI from P5; browser smoke test at release |
| N-05 | P5, m1, m4 | m1, m10 | CI on three OSes P5, install job m1, pipx form m4, clean-VM timing at release |
| N-06 | P5, m1 | P5 | |
| N-07 | m5 | m10 | The CI bench is report-only; targets checked by hand at release. Phase 2 updated at approval |
| N-08 | m2, m3 | m3 | PNG excluded |
| N-09 | m1 | m1 | Exact pins without hashes (O-P4-2 closed in m1); hashes via pip-tools later, if wanted |
| N-10 | P5 | P5 | |
| N-11 | P5, m1, m7, m10 | m10 | Tree P5, wheel m1, default renders m7, notices m10 |
| N-12 | m5 | m5, m10 | Built and fully checked in m5; later UI milestones keep to the checklist; a 15-minute keyboard and contrast pass at release |
| N-13 | m4, m6, m8 | m6 | Body limits m4, input robustness m6, icon paths m8 |
| N-14 | P5–m10 | every milestone | |

### Should

| ID | Milestone | Note |
|---|---|---|
| R-20 | m5 | Kept |
| R-21 | m3, m6 | No new parser: the importer already reads running-config |
| R-22 | later | Cut (section 8) |
| R-23 | later | Cut (section 8) |
| R-24 | m5 | |
| R-25 | m6 | |
| R-26 | later | Cut (section 8). The engine still has `--scene` on the CLI |
| R-27 | later | Cut (section 8) |
| R-28 | m3, m6 | |
| R-29 | m10 | |
| R-30 | m9, m10 | WebKit job m9, manual Safari check m10 |
| R-31 | m8 | Folder, overlay and `add_icons`. The read-only UI listing is cut (section 8; now R-48, later) |
| R-32 | m6 | Added in m3: neighbour-only count in the import summary |

**Flags.** No must is left without a milestone. Three Phase 2 items changed at approval
(Phase 2, section 8):
- N-07: the bench is report-only in CI; the targets are checked by hand at release.
- N-12: the checklist runs in the editor milestone and stays in force after it; the release
  check is kept as a 15-minute keyboard and contrast pass in m10.
- R-22, R-23, R-26 and R-27, plus the R-31 UI listing: moved to "later".

## 5. Done / decided / open

### Done
- Read the approved Phases 1–3, the ADRs, the engine's write paths, the golden test and the
  current repo state.
- Wrote this roadmap: Phase 5 and ten build milestones, each with a definition of done you can
  check by hand.
- Found that the current golden tests fail on Windows (E5, CRLF) until migration step 4. P5
  plans for it with a strict, Windows-only expected failure.

### Decided (proposed here, for approval)
- Phase 5 comes before any migration step, and its last step makes the repo public.
- The walking skeleton lands in m4 (paste → diagram → download SVG).
- There is no hardening milestone. Each N- check lands with its feature.
- Windows render goldens are `xfail(strict=True)` from P5 until step 4 in m2.
- The dependency floors are what a `min-versions` CI job installs (Python 3.10, Linux).
- The demo captures ship in the wheel; contributed corpus captures go to `tests/` and don't ship.
- Wheels are built with `pip wheel` (no `build` dependency).
- The N-07 bench is report-only in CI, and its targets are checked by hand at release.
- m10 stays as the release milestone, without hardening work: it holds the docs, the timed
  install, the browser and Windows-default checks, the N-07 targets and the publication.
- While the repo is private, Windows CI runs only on pull requests to `main` and on manual
  dispatch, and macOS CI only weekly, on `v*` tags and on manual dispatch, on a pinned image
  (amended 2026-12-02); Linux runs on every push. Going public at the end of P5 lifts this and
  restores macOS on pull requests.
- Cuts: R-22, R-23, R-26, R-27, and the R-31 UI listing.

### Open
- **O5 (from Phase 2)**: the project licence (recommendation: Apache-2.0) and the PyPI name.
  Decided in P5.
- **O-P4-1**: whether to reserve the PyPI name early with a placeholder release (outward-facing;
  your call).
- ~~**O-P4-2**~~: closed in m1. `constraints.txt` has exact pins without hashes, with
  Dependabot for pip later. Hashes, if wanted, come via pip-tools as a dev-only dependency,
  decided later.
- **O-P4-3**: the CI minutes left on the private plan. If P5 runs short, the public switch moves
  earlier or Windows and macOS run less often.
- **O-P4-4**: publish to PyPI by hand or by trusted publishing from CI. Decided in m10.
- ~~**O-P4-5**~~: closed after m3. Anonymized, the model from the platform field stays without
  any software version; a model guessed from the hostname is dropped, and so is the hostname
  part in the guessed-vendor note. R-04 is amended to match.
- ~~**O-P4-6**~~: closed in m5. No message quotes the spec, not even an id: path and line
  only, in the app and the CLI.
- **O-P4-7** (from m4): `load_spec` still has no alias or depth limit (N-13, m6). A YAML bomb
  pasted into the page would hold the one render thread. The server is local and token-only,
  so this is accepted until m6.
- **O-P4-8** (from m5): render time grows faster than linearly (300 nodes 2.4 s, 1000 nodes
  56 s). A huge pasted spec holds the one render lock until it finishes, and the page can't
  cancel it on the server. m6 (N-13) should cap the node and link count, or time out.
- **O-P4-9** (from m5): Chromium has not run the editor yet (not on the dev VM). Done-when 4
  and the N-12 pass need Chrome or Edge by hand before merge, or move to m9's browser job.
- **O7 (from Phase 2)**: the 10 MB wheel cap. m1 measures it; the estimate is 1–2 MB.

## 6. Total

The planned total is **12.5 weekends** (108–142 hours): P5, m1, m2 and m5–m8 at one weekend,
m3, m4 and m9 at 1.5, and m10 at one now that it holds no hardening work. Solo work with a day
job slips, and the three 1.5-weekend milestones carry most of the uncertainty. **Plan on 15
weekends** (about 20 % contingency), close to four months at one weekend a week with a few weeks
off.

## 7. What I would cut to shorten the path

Already applied (section 8): R-22, R-23, R-26, R-27 and the R-31 UI listing, about 1.5 weekends
saved.

Further cuts, in the order I'd take them:
1. **R-24 and R-25** (unsaved-edits warning, contribute page): small, but they are polish. About
   2 hours.
2. **R-28 experimental labels**: the parsers stay, and the docs carry the label only. About 1
   hour.
3. **R-31 entirely** (step 9): saves about half a weekend. It needs a new ADR superseding ADR
   0012, and `--extra-icons` in the skill build would need another source. I would **not** cut
   it: vendor packs are how many users will want their diagrams to look.
4. **Python 3.10** (N-06): dropping it removes the oldest floors and the 22.04 job, but breaks
   the 5-minute install on Ubuntu 22.04. I would not cut it either.

Things I would **not** cut, even under pressure: the server checks and their tests (N-02), the
canary test (N-03), and the browser test job. Each one guards a claim the README makes.

## 8. Changes at approval (2026-12-02)

1. No hardening milestone. Each N- check lands with its feature: N-01 offline and the CSP in m4,
   N-13 in m6, N-05 install jobs in P5 and m1, the N-12 pass in m5. m10 stays as the final
   milestone, docs and v0.1 release, and keeps only the checks that need the finished app: the
   timed clean-VM install, Safari, Chrome and Edge as the Windows default browser, and the N-07
   targets, plus a 15-minute N-12 keyboard and contrast pass (amended 2026-12-02: the
   per-release N-12 check stays). m10 drops to one weekend; no renumbering was needed.
2. Cuts to "later": R-22, R-23, R-26, R-27, and the R-31 UI listing. R-20, the manual render
   mode and WebKit in the browser job are kept.
3. P5 has the CI-minutes note: while the repo is private, Windows runs only on pull requests
   to `main` and on manual dispatch, macOS only weekly, on `v*` tags and on manual dispatch
   (amended 2026-12-02), and Linux runs on every push. P5's last step makes
   the repo public, after the licence, README and CONTRIBUTING exist, which removes the limit.
4. The N-07 bench in CI is report-only (prints numbers, never fails); the target is checked by
   hand at release.
5. Total recomputed: 12.5 weekends planned, 15 with contingency (section 6).

Updated in the same commit:
- `phase-2-requirements.md`: N-07's and N-12's checks, and the cuts moved to "later";
- `CLAUDE.md`: the current-state line, and the fixture exception extended to
  `tests/fixtures/captures/`.
