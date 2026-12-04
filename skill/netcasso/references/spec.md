# Netcasso topology spec (v1)

One YAML file = one diagram (and its animation scenes). Validated by
`lib/netcasso/data/schema/topology.schema.json` plus the cross-reference checks in `scripts/validate.py`.

```yaml
netcasso: 1                 # spec version, required
meta:      { ... }          # title, theme, canvas
layout:    { ... }          # how nodes are placed
groups:    [ ... ]          # zones, sites, racks, VLANs, VRFs, slices
nodes:     [ ... ]          # devices
links:     [ ... ]          # connections between node ports
flows:     [ ... ]          # traffic / message sequences to animate
scenes:    [ ... ]          # ordered states for animation (optional)
annotations: [ ... ]        # note panels and tables (optional)
outputs:   [svg, anim-svg, drawio, png]
```

## meta
| field | type | default | notes |
|---|---|---|---|
| `title` | string | — | required |
| `subtitle` | string | — | |
| `author` | string | — | shown in title block |
| `date` | `"YYYY-MM-DD"` | today | byline date. First one set wins: `--date` on `render_svg.py` / `render_anim_svg.py`, then `meta.date`, then `SOURCE_DATE_EPOCH` (UTC), then today. Pin it for byte-identical renders |
| `theme` | `light` \| `dark` | `light` | |
| `canvas` | `"16:9"` \| `A4-landscape` \| `A3-landscape` \| `A4-portrait` | `16:9` | **quote `"16:9"`**: unquoted, YAML reads it as the number 969. A shape hint: the layout spreads towards it and the frame hugs the drawing (padded only when the drawing is far off that shape, so text is never lost in blank margins). Big drawings grow the canvas instead of shrinking text. Tall drawings get the legend beside them |
| `legend` | bool | `true` | auto-built from link kinds / colours used |
| `labels` | `hostname` \| `hostname+ip` \| `full` | `hostname+ip` | node label density |
| `icons` | `netcasso` \| `netcasso-mono` \| `netcasso-glass` \| `netcasso-neon` \| `carbon` \| `generic` \| a vendor name | `netcasso-glass` | a set name styles every node, vendor devices included; a vendor name (`cisco`, `fortinet`...) works when that vendor's icons are installed |

## layout
| field | type | notes |
|---|---|---|
| `style` | `hierarchical` \| `spine-leaf` \| `hub-spoke` \| `ring` \| `mesh` \| `zones` \| `manual` | see `layout.md` |
| `direction` | `TB` \| `LR` | top→bottom (default) or left→right |
| `tiers` | list of strings | order of tiers for `hierarchical`, e.g. `[internet, edge, core, distribution, access, endpoints]` |
| `link_routing` | `straight` \| `orthogonal` | default `straight` |

`manual` uses each node's `pos: [x, y]` (grid units, origin top-left). Any style
accepts `pos` on individual nodes as an override.

## groups
```yaml
- id: dmz
  label: DMZ
  kind: zone          # zone | site | datacenter | rack | vlan | vrf | slice | region | cloud | ha
  parent: dc1         # optional, nesting
  color: amber        # optional token from style.md
```

## nodes
```yaml
- id: fw-a
  type: firewall      # see node types below
  label: FW-A
  sublabel: 10.10.0.1 # usually mgmt IP
  icon: netcasso-mono/firewall  # optional override; default = the vendor's or the Netcasso icon for `type`
  vendor: fortinet    # picks this vendor's icon set (inferred from model/label when omitted)
  model: "<model>"    # optional; shown with labels: full, also used to infer vendor
  tier: edge          # for hierarchical / spine-leaf placement
  group: dmz          # group id
  ha: { group: fw-ha, role: primary }   # primary | secondary | active | standby | member; static renders show active/standby halos
  pos: [4, 1]         # optional override
  size: large         # optional: small | normal | large | xl (default: by type, clouds big, endpoints small)
  notes: "OS 7.x"
```

**Node types**: `router`, `switch-l2`, `switch-l3`, `firewall`, `load-balancer`, `server`,
`vm`, `container`, `storage`, `database`, `wlc`, `ap`, `cloud`, `internet`, `isp`,
`vpn-gateway`, `dns`, `dhcp`, `aaa`, `siem`, `log-collector`, `user`, `pc`, `phone`, `iot`,
`enodeb`, `gnodeb`, `rru`, `bbu`, `du`, `cu`, `amf`, `smf`, `upf`, `mme`, `sgw`, `pgw`,
`microwave`, `vsat`, `satellite`, `tower`, `fex`, `generic`.

## links
```yaml
- id: l-fw-core-1
  a: { node: fw-a, port: port1 }
  b: { node: core-1, port: Eth1/1 }
  kind: physical      # physical | lag | vpc-peer | vpc-keepalive | ha-heartbeat |
                      # tunnel | wireless | wan | logical | mgmt
  medium: fiber       # fiber | copper | dac | microwave | satellite | radio | virtual
  speed: 10G
  label: "Po10"       # optional mid-link label
  members: 2          # lag / vpc-peer: number of member links drawn
  vlan: [10, 20]      # optional: drawn on the link as "VLANs 10,20" (ranges compressed: 10-12)
  label_pos: 0.3      # optional: where label/VLANs/speed sit along the link (0.5 = middle);
                      # omitted = automatic, slid away from other labels, icons and links
  tunnel:             # only for kind: tunnel
    type: ipsec       # ipsec | gre | vxlan | wireguard | mpls-lsp
    over: [l-wan-a]   # underlay link ids (drawn as a sleeve around them)
```

## flows
A flow is an ordered thing to animate.
```yaml
- id: f-web
  label: "User → Internet"
  plane: data         # data | control | mgmt
  kind: packet        # packet | stream | handshake
  color: blue         # token from style.md
  path: [user-1, access-1, core-1, fw-a, isp]    # consecutive nodes must share a link
- id: f-ike
  label: IKEv2 + ML-KEM
  plane: control
  kind: handshake
  messages:           # handshake only: each message travels between two endpoints
    - { from: site-a, to: site-b, label: "IKE_SA_INIT (KE: ML-KEM-768)" }
    - { from: site-b, to: site-a, label: "IKE_SA_INIT resp" }
    - { from: site-a, to: site-b, label: "IKE_AUTH" }
    - { from: site-b, to: site-a, label: "IKE_AUTH resp" }
```
For `handshake`, `from`/`to` need not be adjacent: the renderer follows the shortest path.

Optional on any flow:
```yaml
  start: 1.5          # seconds after the scene starts (sequence flows inside one scene)
  action: drop        # packet flows: drop (red x + DROPPED at the last node) | deliver (green ring + DELIVERED)
  nat: { at: fw, text: "DNAT 203.0.113.10 → 172.16.10.10" }   # pill shown when the packet reaches `at`
```

## scenes (animation states)
```yaml
- id: normal
  caption: "Normal: FW-A active"
  duration: 4          # seconds
  flows: [f-web]
- id: failure
  caption: "FW-A loses port1 — HA failover"
  duration: 3
  changes:
    - { target: fw-a, state: down }          # node states: up | down | degraded | active | standby
    - { target: l-fw-core-1, state: cut }    # link states: up | cut | degraded | blocked
- id: recovered
  caption: "FW-B active, traffic resumes"
  duration: 4
  changes:
    - { target: fw-b, state: active }
  flows: [f-web-b]
```
Changes are cumulative: each scene starts from the previous scene's state. No `scenes` →
all flows play together in one loop. A scene can also light up a table row while it plays:
`highlight: [{ note: policy, row: 2 }]` (rows count from 0).

## annotations
Panels that explain the drawing: a policy table, a design note, an addressing plan.
```yaml
- id: policy
  kind: table                 # table | note
  title: Firewall policy (top-down)
  header: ["#", Name, Service, Action]
  rows: [[1, ALLOW-WEB-HTTPS, HTTPS, ACCEPT], [3, DENY-INBOUND, ALL, DENY]]
  highlight: [1]              # rows always highlighted (static)
  at: fw                      # node or group to sit beside ...
  side: below                 # right (default) | left | above | below
  # pos: [6, 4]               # ... or a grid position instead of `at`
  color: red                  # token from style.md (default slate)
- { id: why, kind: note, title: Why, text: "Only the web service is published.", at: dmz, width: 360 }
```
Keep it to one or two panels; they are context, not the diagram.
