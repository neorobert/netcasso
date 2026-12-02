# Contributing to Netcasso

Thanks for helping. Netcasso is small and run by one maintainer, so a short issue before a large
change saves everyone time.

## Dev setup

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e . -r requirements-dev.txt -c constraints.txt
python -m pytest -q                                   # golden tests
python tools/check_clean.py                           # licence and tree hygiene
python tools/check_data.py                            # no real addresses, MACs, secrets
python skill/netcasso/scripts/validate.py src/netcasso/data/examples/*.yaml
```

The engine is the `netcasso` package in `src/netcasso/` (installed editable above). The
scripts in `skill/netcasso/scripts/` are thin shims over it, so the commands `SKILL.md`
documents keep working. Use `pip install -e .`, not `pip install .`: the shims prefer an
installed package, and a non-editable copy would hide your changes from the tests.

Python 3.10 to 3.14 are supported. CI runs the same commands on Linux, Windows and macOS.

## Golden tests

`tests/golden/` holds the reference output of every example: static SVG, animated SVG and
draw.io. A change to the engine must keep them byte-identical.

- If an output change is intended, regenerate with `python -m pytest -q --update-golden`, and
  explain the diff in the commit message: what changed and why.
- Never edit a golden file by hand.
- A golden diff nobody explained is a bug, even if the picture looks the same.
- The renderers are reused as a library, not rewritten. Refactor only to make them importable
  and testable.

## Data hygiene

Everything committed must be generic:

- names: placeholders such as `CORE-01`, `FW-A`, `SW1`;
- addresses: RFC 5737 (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`), RFC 1918 and
  RFC 3849 (`2001:db8::/32`);
- MACs: locally administered (first octet `02`, for example `02:00:00:00:01:01`);
- domains in examples and tests: `example.com`, `.example`, `.test`, `.invalid`, `.local`,
  `.lab`;
- no real hostnames, sites, serials, device models (except the vendor platform strings in
  importer fixtures, which vendor detection reads), emails, passwords, keys or SNMP communities.

`tools/check_data.py` enforces most of this in CI. If it flags something that is really
synthetic, add a line to `tools/check_data.allow` with a reason, in the same pull request.

Never commit `*.skill`, `*.tar`, `Bin/`, `dist/`, `*.layout.json`, scratch renders, vendor icon
folders, or anything from a real network.

## Contributing a capture

The importer improves with every capture it has seen. To contribute one:

1. Capture `show cdp neighbors detail`, `show lldp neighbors detail` or the equivalent on your
   platform.
2. Anonymize it **before** it leaves your machine:
   - replace every hostname with a placeholder, consistently across all captures of the set;
   - move every address into a documentation range, keeping the subnet structure;
   - make every MAC locally administered (`02:…`), consistently;
   - remove serials, system descriptions that name your organisation, and any config lines
     with passwords, keys, hashes or SNMP communities;
   - keep the platform string (for example the model name): the importer needs it.
3. Run `python tools/check_data.py <your files>`: it must pass.
4. Open an issue with the **Capture not recognised** template, or a pull request adding the files
   under `tests/fixtures/captures/<platform>/`.

If in doubt, don't paste it. Describe the format instead, and the maintainer will ask.

## Branches and commits

- One branch per change, named after its milestone or topic (`m3-importer`, `fix-drawio-label`).
- Small commits, each with the tests green.
- Commit messages: a short imperative subject line, then why, not only what.
- Pull requests go to `main` and use the template checklist.

## Plan before code

For anything touching more than one file, open an issue or a draft pull request with a short
plan first: what changes, which files, how it will be tested. Documentation-only changes don't
need one. Approved decisions live in `docs/adr/`; changing one needs a new ADR.

## Licence

Netcasso is licensed under Apache-2.0. By contributing, you agree that your contribution is
licensed under the same terms (section 5 of the licence). There is no CLA.

## Conduct and security

See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Report vulnerabilities privately, as described in
[SECURITY.md](SECURITY.md), never in a public issue.
