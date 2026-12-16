# Importing a real network (CDP / LLDP / configs)

`scripts/import_neighbors.py` turns neighbour tables into a spec, so the diagram documents what
is actually cabled instead of what someone remembers.

## What to ask the user for
One text file per device (or paste per device), each starting with the CLI prompt so the
hostname is known. Run on every switch/router you want drawn; devices without a capture still
appear as neighbours.

| Platform | Commands (detail commands preferred; short tables work but names may be truncated) |
|---|---|
| Cisco IOS / IOS-XE / NX-OS | `show cdp neighbors detail` (or `show lldp neighbors detail`) |
| Cisco, for LAG / vPC / link IPs | add `show running-config` in the same file |
| Arista EOS | `show lldp neighbors detail` |
| Juniper Junos | `show lldp neighbors` |
| Huawei VRP | `display lldp neighbor brief` |
| anything else | a CSV `a,a_port,b,b_port[,kind]` via `--csv` |

File order doesn't matter: captures are sorted by hostname before they are merged.
A file with no neighbour table and no config (or an empty one) is **rejected by name**, with the
accepted formats; a link list given as a capture is told to use `--csv`. The others still
import; if nothing imports, no file is written and the exit code is 1. A CSV row with an empty
`a` or `b` is rejected by line number. Relay every `rejected` line to the user.

CDP and LLDP are both read: Cisco-only sites often run CDP alone, and mixed sites need LLDP.
Entries from both ends of a cable merge into one link; interface spellings are normalised
(`TenGigabitEthernet1/0/1` = `Ten 1/0/1` = `Te1/0/1`).

## Run
```bash
python3 scripts/import_neighbors.py caps/*.txt -o topology.yaml --title "Site A"
python3 scripts/validate.py topology.yaml
```
Options: `--anonymize` (R1/SW1/FW1..., no IPs or software versions; platform models stay: for
anything shared outside the company),
`--no-endpoints` (drop phones/PCs), `--keep-domain`, `--csv extra-links.csv`.

## What it infers (review it)
- **Type and vendor** from the platform string and capabilities (CDP R/S/I, LLDP B/R/W/T),
  the CLI style of the capture, then hostname words (spine, core, acc, fw, rtr...).
  A platform that names a router family (ISR, C2900, C8300...) wins over capabilities, so
  an ISR advertising Router Switch stays a router; a Catalyst is L2 or L3 by capabilities.
- **Tiers:** edge (routers/firewalls/border), core (L3, spine, agg), access (L2, leaf),
  endpoints (APs, phones, servers). Devices without a capture that hang directly below a
  captured access device (switches, APs, phones) move to a `downstream` row right under it,
  so no link skips a row; members of a shared segment go one row further down (`remote`).
- **LAG / vPC** from configs (`channel-group`, `vpc peer-link`): members merge into one link
  labelled `Po<n>` with `members:`. Without configs, parallel links are reported as a note.
- **Radios:** an LLDP bridge with no platform that sends a MAC as its port id is drawn as a
  tower (usually a microwave/radio site); a name with TO/LINK/PTP/MW is drawn as a radio link.
- **Shared segments:** several neighbours on one local port are drawn behind one segment node.
- **Names** match without domain (even a truncated one), NX-OS serial suffix or case; the label
  is the fullest spelling seen. The same hostname in two full domains stays two devices.
- **Duplicate hostnames:** captures with the same hostname are one device unless they
  contradict each other: a different management address, serial or chassis ID, or one local
  port where the same protocol sees different neighbours. Then they become `Name`, `Name-2`.
  CDP and LLDP captures of one hostname always merge, and a neighbour whose port id is a MAC
  address never counts as a contradiction. A neighbour nobody captured that two differently
  named captured devices see on the same remote port (two lab switches both called "Switch")
  becomes two devices.
- **L2 radio between protocols:** on a port where LLDP sees one bridge sending a MAC as port id
  and CDP sees a device behind it, the drawing is device -> bridge -> that device.
- **Notes printed** for one-sided entries (a device that did not report the link back), for
  duplicate hostnames (merged or split, and why; a split neighbour may really be a hub), for an
  L2 radio drawn between CDP and LLDP neighbours (`l2-bridge`) and for a port with several
  neighbours (hub, unmanaged switch, stale entry). Mention them to the user.

After import, the spec is normal: add groups (sites, HA), flows or scenes, then render.
Example captures and results: `examples/import/`.
