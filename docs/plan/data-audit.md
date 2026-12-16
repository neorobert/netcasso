# Data audit — decisions (m0-bootstrap)

Status: decided 2026-12-01. Applied to the public tree before it entered git, so no finding is
in the history. The working report with file/line findings stayed local (`audit/`, ignored).

Scope: `skill/netcasso/` public tree. Addresses: whole tree. Names and vendors: `examples/`,
`references/`, `evals/`, `SKILL.md`, `README.md`. Importer fixtures reviewed separately.

## Decisions by category

| Category | Found | Decision |
|---|---|---|
| Public IPv4/IPv6 outside RFC 5737, RFC 3849, 127/8 | 0 | — |
| Private ranges (RFC 1918) | 38 | Keep all. Reviewed by the maintainer; realistic inside a LAN, and CLAUDE.md allows RFC 1918. |
| Real hostnames, domains, site names, serials, secrets | 0 | — (domains in use are `*.example`) |
| Product and model names in example content (models, labels, titles, subtitles, captions, eval prompts, SKILL.md examples index) | ~45 | Removed. Plain vendor names and the `vendor:` field stay (supported feature). Technology terms stay (FEX, vPC, `fex`, `vpc-peer`). |
| Product-like device labels (FortiGate and Nexus abbreviations) | 2 pairs | Renamed to FW-A/FW-B and DC-SW-01/02. `vendor: fortinet` set explicitly where a label hint used to supply it; the static render now shows the vendor prefix ("Forti FW-A"), by design of `iconlib.vendor_short`. Since fix-cdp-lldp-merge (2026-12-15) a single-vendor diagram states the vendor once in the subtitle instead ("Vendor: Fortinet"); prefixes are kept for the other vendors of a multi-vendor diagram. |
| Vendor names in file names (3 examples, 2 eval graders) | 5 | Renamed to role names (`fw-ha-failover`, `fw-ha-lan`, `dc-vpc-fex`); every reference updated. The two Cisco-icon graders now test "vendor label on a neutral icon", which the public tree can pass. |
| `references/spec.md` node example | 1 snippet | `model: "<model>"` placeholder, `notes: "OS 7.x"`, FW-A/FW-B in captions. No invented product-like model. |
| Vendor / OS names that describe supported platforms and icon packs (SKILL.md description, `references/import.md` table, `references/icons.md`) | ~40 | Keep (compatibility statements). |
| SKILL.md guidance mapping product names to vendors | 3 lines | Keep (feature description for the model). |
| Importer fixtures: vendor platform strings | 40 | Keep: vendor detection reads them. Recorded as an exception in CLAUDE.md. |
| Importer fixtures: vendor-prefixed hostnames | 3 | Renamed to generic placeholders; capture file renamed so input order (and output) is unchanged apart from the names. |
| Importer fixtures: MACs on real vendor OUIs | 3 | Replaced with locally administered MACs. The importer never reads OUIs. |

## Importer specs
- `dc-lldp.yaml` regenerated after the fixture changes: only host names changed; vendor, type,
  tier, ports and link ids identical.
- `campus-cdp.yaml` was stale before the audit (generated an hour before the importer's last
  change). Regenerated with the current importer: two nodes move from tier `endpoints` to
  `downstream` (intended behaviour, now documented in `references/import.md`) and one model
  loses its `/K9` suffix.
- The importer test freezes the importer's behaviour as of the m0-bootstrap commit; it is a
  regression baseline, not a statement that this output is correct.

## Guard
`scripts/check_clean.py` enforces the licence side (manifest licences, icon folders, markers,
tracked artefacts). The data side has no automated guard yet (open for a later phase).
