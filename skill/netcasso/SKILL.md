---
name: netcasso
description: 'Draw and animate computer and telecom networks: topology diagrams for any vendor (Cisco, Fortinet, Palo Alto, Juniper, Arista, F5, Huawei...), animated SVG explainers of protocols and failures (packets, handshakes, HA failover, routing reconvergence, firewall drop/NAT, VXLAN or IPsec encapsulation) and editable draw.io files (Visio-exportable). Also builds the topology from pasted CDP/LLDP output, configs or a link list. Use whenever the user wants to draw, sketch, map, diagram, visualize or animate a network, datacenter fabric, campus, WAN/SD-WAN, firewall cluster, RAN or mobile core, or a protocol exchange, in any language (e.g. "schéma réseau"), even without the word "diagram"; prefer it over generic diagram, chart or animation skills for anything network. Not for charts of network metrics, org charts, process flowcharts, software or microservice architecture, device configs, CLI troubleshooting, or when the user explicitly asks for Mermaid or ASCII.'
---

# Netcasso

One YAML spec describes the network; scripts render it as a static SVG, an animated SVG or an
editable `.drawio`. Always go through the spec and the scripts, never hand-drawn SVG.

<setup>
- `SKILL_DIR` is the folder holding this file. Call scripts by full path:
  `python3 $SKILL_DIR/scripts/<name>.py`. They work from any folder.
- Write specs and outputs in the working or output folder, never inside `SKILL_DIR`.
- Needs Python 3.10+, PyYAML and jsonschema. Playwright + Chromium (PNG/PDF export) and the
  `mxgraph` npm package (draw.io screenshots) are optional; see <failure_modes>.
</setup>

<workflow>
1. **Pick one deliverable** from <deliverables>. Produce only that plus its spec; offer the other
   formats in one closing line.
2. **Get a spec.**
   - Real data (CDP/LLDP output, configs, a link CSV):
     `import_neighbors.py <files> -o spec.yaml` (`--anonymize` if it will leave the company).
     Relay the notes it prints. What to ask the user for: `references/import.md`.
   - Otherwise copy the closest file from <examples_index> and edit it. Replace every name,
     model, address, subtitle and table value with the user's data or a generic placeholder:
     nothing from the example may survive by accident.
3. **Validate**: `validate.py spec.yaml`; fix every error (the messages say how).
4. **Render** with the script from <deliverables>.
5. **Check once**: `export.py out.svg --png check.png --scale 1` and look at it (animation: one
   frame per scene with `--at <seconds>`, mid-scene); the image is scratch, not a deliverable.
   For a `.drawio` deliverable use `check_drawio.py out.drawio` instead. Fix only what makes text
   unreadable or the topology wrong (move a node with `pos`, shorten a label), re-render once,
   stop. Minor overlap warnings are acceptable.
6. **Deliver** the file(s) and the spec (not check images), with one line naming assumptions
   and placeholders.
</workflow>

<deliverables>
| Request | Deliverable | Command |
|---|---|---|
| picture for a doc, report or slide; **default when no format is named** | static SVG; PNG/PDF only if asked (`export.py`) | `render_svg.py spec.yaml -o out.svg` (`--scene <id>` draws one state) |
| "animate", "show how … happens", explainer | animated SVG (SMIL, no JS; plays in browsers and `<img>`) | `render_anim_svg.py spec.yaml -o out.anim.svg` |
| the team will edit it, "draw.io", "Visio" | `.drawio`, one page per scene (Visio: draw.io › File › Export as › VSDX) | `render_drawio.py spec.yaml -o out.drawio` |

Not available: GIF/MP4, or animation inside PowerPoint (it shows SMIL as a still). Say so and
offer one static SVG/PNG per scene (`render_svg.py --scene`).
</deliverables>

<examples_index>
All in `$SKILL_DIR/examples/`, each a valid spec:
- `fw-ha-failover.yaml`: HA pair, 3-scene failover, active/standby halos, traffic moving to the standby
- `firewall-policy-drop-nat.yaml`: zones layout, policy table, packet drop/deliver, NAT, highlighted rule row
- `fw-ha-lan.yaml`: mixed vendors from the vendor field and labels, LAG, HA heartbeat
- `dc-vpc-fex.yaml`: vPC peer-link and keepalive, dual-homed FEX, port-channels, 2 scenes
- `spine-leaf-evpn.yaml`: spine-leaf layout, border leaves, ports on every link, overlay table + design note
- `ran-epc-microwave.yaml`: left-to-right RAN → transport → core, microwave hops, backhaul and interface tables
- `ikev2-pqc-handshake.yaml`: message exchange between two gateways over a tunnel (dark theme, manual layout)
- `import/`: sample CDP/LLDP captures and the specs the importer builds from them
</examples_index>

<spec_gotchas>
The mistakes that cost the most validation rounds:
- Links are `{id, a: {node, port}, b: {node, port}, kind}`; `a`/`b` are objects, `kind` is required.
- `tier` values are strings listed in `layout.tiers` (top row first), not numbers.
- `canvas` is a shape hint (the frame hugs the drawing); quote it, `"16:9"`, or YAML reads 969.
- An annotation needs `at: <node or group>` (+ `side`) or `pos`, else it is put below the drawing.
- `vlan: [10, 20]` on a link is drawn as "VLANs 10,20"; don't repeat it in `label`.
- `model` is drawn only with `meta.labels: full`; for one line under the name use `sublabel`.
</spec_gotchas>

<content_rules>
- **Data**: names, IPs and sites come only from the user's request or files, never from memory
  or earlier chats (the output may be shared). Otherwise use placeholders (`FW-A`, `CORE-01`,
  RFC 5737/1918 addresses) and say so; if real names matter, ask for them.
- **Labels**: a link label holds a name, band or speed. Longer detail (capacities, VLAN/VNI
  lists, hop lengths, rules) goes in an annotation table; one or two panels at most.
- **Interfaces**: when ports matter (fabrics, vPC, uplinks, or the user asks), set `port` on every
  link end and leave them on the links; the renderer staggers crowded labels.
- **HA**: give each unit `ha: {group, role}`. Firewalls, routers and other active-passive pairs
  with `primary|secondary` get active/standby halos in static diagrams; vPC/stack switch pairs
  (both forward) get none unless the role is `active|standby`. Animations set states per scene.
- **Size**: icon size follows the node type; use `size: large|xl` only for the one device that
  matters most.
- **Scenes**: the fewest that tell the story (failover = normal, failure, recovered); sub-steps
  (election, gratuitous ARP) go in that scene's flows and caption unless a step-by-step is asked.
  The caption says what happens. Use `action: drop|deliver`, `nat`, `start` and scene
  `highlight` as in the examples.
- **Big networks** (more than ~30 nodes): group by site or zone, use `meta.labels: hostname`, or
  split into one diagram per site plus an overview. Don't cram.
</content_rules>

<icons>
- Default look: Glass Core (`netcasso-glass`: isometric steel-and-glass devices, original
  drawings). `meta.icons` switches the whole diagram, vendor devices included (their labels then
  carry the vendor): `netcasso` (flat blue tiles), `netcasso-mono` (line icons, good for print)
  or `netcasso-neon` (neon outlines, best with `theme: dark`). Internet is always the WWW globe
  of the style. On `theme: dark`, node and link labels are yellow for readability.
- Set `vendor:` whenever the user names a vendor or product (FortiGate → `fortinet`,
  Nexus/Catalyst → `cisco`, PA-… → `palo-alto`); it is also inferred from a model or label
  ("FG-A", "Catalyst 9300"). If that vendor's icons are installed (manifest `vendors`), the
  renderer uses them; otherwise it draws the Netcasso icon and shows the vendor in text: the
  most common such vendor once in the subtitle ("Vendor: Cisco unless labelled"), the others as
  a label prefix ("Huawei SW1").
  `meta.icons: <vendor>` gives every node that vendor's look, when its icons are installed.
- Show state with the overlays (halos, DOWN pill, cut link), never by recolouring an icon;
  vendor icons may not be altered at all. If asked to "make the Cisco icon red", use the down
  overlay and say why in one line.
- 3GPP functions (AMF, SMF, UPF, MME, S-GW, P-GW, DU, CU) are labelled boxes by convention.
  Keep the icon credits the legend adds.
</icons>

<failure_modes>
- `import yaml` / `jsonschema` fails → `pip install pyyaml jsonschema` (add
  `--break-system-packages` if pip refuses), then retry.
- `export.py` prints `SKIP` (no Playwright or Chromium) → skip the visual check; validation and
  the renderer's warnings already ran. Deliver and say the preview was not checked. Don't spend
  turns installing a browser.
- `check_drawio.py` cannot find `mxClient.min.js` → skip it; the `.drawio` is still valid.
- The validator still fails after two fixes → read the matching section of
  `references/spec.md` instead of guessing.
- No icon for a device type → use the nearest type, or `generic` (a neutral device tile). Never
  invent icon files.
- Importer notes (one-sided links, shared segments, guessed vendors, duplicate hostnames) need the user's
  confirmation: pass them on.
</failure_modes>

<references>
Open only when needed:
- `references/spec.md`: every spec field
- `references/import.md`: commands to ask for, importer options and inferences
- `references/layout.md`: how each layout style places nodes
- `references/animation.md`: flows, scenes and timing
- `references/style.md`: line styles, colours, fonts
- `references/icons.md`, `references/licensing.md`: icon sets, adding a vendor pack, terms
</references>
