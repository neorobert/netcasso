# Visual style

Target look: clean Visio network diagram. Flat icons, no drop shadows, no gradients,
thin lines, generous whitespace.

## Link styles (by `kind`)
| kind | stroke | width | dash |
|---|---|---|---|
| physical | `ink` | 2 | solid |
| lag | `ink` | 2 × members, 3 px apart | solid + ellipse "bundle" mark |
| vpc-peer | `ink` | double line | solid |
| vpc-keepalive / ha-heartbeat | `muted` | 1.5 | `4 3` |
| tunnel | flow colour | 4, 35 % opacity sleeve over underlay | solid |
| wireless | `ink` | 1.5 | `2 4` + radio arcs at AP |
| wan | `ink` | 2 | lightning-bolt zig-zag in the middle |
| logical | `ink` | 1.5 | `6 4` |
| mgmt | `muted` | 1 | `1 3` |

Medium marks: fiber = small circle at midpoint; microwave = zig-zag; satellite = arc via sky.

## Colour tokens
| token | light | dark | use |
|---|---|---|---|
| ink | #1F2933 | #E4E7EB | default lines and text |
| muted | #7B8794 | #9AA5B1 | secondary lines, sublabels |
| label | #1F2933 | #FDE047 | node names, port labels |
| label_muted | #7B8794 | #FACC15 | sublabels (IPs), mid-link text |
| bg | #FFFFFF | #111827 | canvas |
| blue | #2563EB | #60A5FA | data plane |
| violet | #7C3AED | #A78BFA | control plane |
| teal | #0D9488 | #2DD4BF | management |
| green | #16A34A | #4ADE80 | state: up / active / allowed |
| amber | #D97706 | #FBBF24 | state: degraded / standby / DMZ |
| red | #DC2626 | #F87171 | state: down / cut / dropped |
| slate | #475569 | #CBD5E1 | groups |

Netcasso colour icons need no help on the dark theme (`dark_ok`). Other non-alterable icons
(vendor packs) sit on a #F3F4F6 rounded plate (radius 10, 6 px padding). Alterable icons
(netcasso-mono, Carbon, generic) take the theme's `ink` colour.

Group fills: token colour at 6 % opacity, stroke at 40 %. VLAN/VRF/slice colours are
assigned in token order: blue, violet, teal, amber, then hex values from the spec.

## Typography
- Font stack: `"Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif` (Segoe UI matches Visio
  on Windows; SVGs must not depend on web fonts).
- Hostname 14 px semibold · sublabel 12 px regular `muted` · interface 10 px · group label
  13 px semibold uppercase · title 22 px · caption (animation) 16 px.

## Title block and legend
- Title block top-left: title, subtitle, author, date.
- Legend bottom-right: only the link kinds, colours and overlays actually used.
