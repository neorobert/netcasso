# Layout rules

Grid-based. One grid unit = 120 px at 16:9 (1920×1080 canvas → 16×9 units, minus margins).
Icon box 64×64 px, centred in its cell. Labels below the icon.

## Global rules
1. **Flow direction**: outside → inside. Internet / WAN at the top (TB) or left (LR); endpoints
   at the bottom / right.
2. **HA pairs and vPC pairs sit side by side on the same row**, primary on the left. The
   peer-link / heartbeat is drawn horizontally between them; keepalive offset slightly below.
3. **Symmetry**: redundant paths are mirrored around the vertical centre line. A diagram of a
   redundant design that looks asymmetric reads as broken.
4. **Minimum spacing**: 1.5 units between icon centres on a row; 1 unit between rows.
5. **Crossings**: before rendering, reorder nodes within each tier to minimise link crossings
   (barycentre ordering: sort each tier by the mean position of its neighbours in the tier
   above, repeat top→bottom then bottom→top, 4 passes).
6. **Labels**: hostname bold, sublabel (IP) regular, 2 lines max. Interface names sit at the
   link end, 18 px from the icon edge, rotated with the link only if the link angle is < 30°.
7. **Groups** are rounded rectangles (radius 12) with the label top-left inside the box. A
   group's padding is 0.4 units. Nested groups indent by 0.25 units.
8. **Margins**: 0.5 units on all sides; title block top-left, legend bottom-right.

## Per style

### hierarchical
- One row per entry in `layout.tiers`. Nodes without `tier` go to the last row.
- Typical tiers: `internet, edge, core, distribution, access, endpoints`.
- Core is centred; access fans out to full width.

### spine-leaf
- Spines on the top row, leaves on the second, servers/FEX below their leaf.
- Every leaf links to every spine: draw spine-leaf links as straight lines, no bundling.
- vPC leaf pairs: adjacent, with the peer-link drawn as a short horizontal double line.
- Border leaves on the far right, labelled.

### hub-spoke
- Hub at the centre (or top-centre for TB), spokes on an arc of 120–180°.
- WAN/tunnel links drawn as curves; underlay in grey, tunnel overlay coloured.

### ring
- Nodes evenly spaced on a circle; ring links follow the circle (arcs, not chords).
- Mark the blocked port (e.g. ERPS RPL, STP) with a `blocked` overlay.

### mesh
- Circle placement; links as straight chords; prefer `labels: hostname` to reduce clutter.

### zones
- For firewall/security views. Nodes not in a zone (the firewall, routers on the boundary)
  sit in the centre column. The first zone in `groups` (usually Untrust) goes on the left;
  the other zones stack on the right, each as one row, in `groups` order.
- `direction: TB` rotates it: Untrust on top, firewall in the middle, other zones below.

### manual
- Use `pos` on every node. Use it for RAN / transmission maps where geography matters.

## Telecom-specific
- RAN on the left, transport in the middle, core on the right (LR), with labelled interfaces
  (S1, X2, N2, N3).
- Microwave links: zig-zag line; satellite: dashed arc via a satellite icon above the row.
