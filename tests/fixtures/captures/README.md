# Contributed captures

Neighbour-table captures (CDP, LLDP and the like) contributed to grow the importer's test
corpus. They are test data only and **never ship**: the package and the skill build don't
include `tests/` (`tools/check_wheel.py` fails if they do).

- One folder per platform: `tests/fixtures/captures/<platform>/<name>.txt`.
- Anonymize before committing, as CONTRIBUTING.md ("Contributing a capture") describes. Hostnames,
  addresses and MACs are generic. Vendor platform strings may stay, because vendor detection
  reads them (CLAUDE.md data hygiene). `python tools/check_data.py` must pass.
- Files are stored byte for byte (`-text` in `.gitattributes`), so line endings stay as
  captured.

The two demo sets, `cisco-cdp/` and `multivendor-lldp/`, aren't here. They live in
`src/netcasso/data/examples/import/` and ship with the package, because they feed the app's
sample captures, the R-02 acceptance test and `references/import.md`.
