# Animation vocabulary

Animated SVG only: SMIL (`<animateMotion>`, `<animate>`) plus CSS keyframes. No JavaScript, so
the file plays inside an `<img>` tag, in slides, and in browsers. Every animation loops.

## Implementation status (render_anim_svg.py)
Done: packet, stream, message (handshake), arrival ring, fail/failover (state overlays per
scene + double flash on change), drop (`action: drop`), deliver (`action: deliver`), nat
(`nat:`), per-flow `start` offsets, table-row highlight per scene, captions with scene counter,
handshake step labels (counter shown only when a flow has several messages), loop reset,
prefers-reduced-motion still. Not yet: encapsulation at tunnel entry, reroute fade.
Check a frame with `scripts/export.py file.anim.svg --png f.png --at <seconds>`.

## Primitives
| primitive | used for | look |
|---|---|---|
| packet | data-plane hop-by-hop | rounded rect 14×9, flow colour, travels along links |
| stream | continuous traffic | dashed stroke with moving `stroke-dashoffset` |
| message | handshake step | pill with label, travels endpoint → endpoint, label stays 0.6 s |
| arrival ring | packet reaches node | ring scales 1 → 1.8, fades out, 0.4 s |
| encapsulate | entering a tunnel | packet gains an outer rect in tunnel colour; removed at exit |
| drop | firewall deny / ACL | packet turns red, shrinks, × overlay, 0.5 s |
| nat | address rewrite | small label swap above the packet at the NAT node |
| fail | node/link goes down | red flash ×2, then red overlay; links: cut mark (two slashes) |
| failover | standby → active | amber → green halo on the new active node |
| reroute | path change | old path fades to 20 %, new path highlights |

## Planes and colours
- data = `blue`, control = `violet`, mgmt = `teal`. State colours: `green` / `amber` / `red`.
- Never use a state colour for a flow.

## Timing
- Packet speed: one hop ≈ 0.6 s regardless of drawn length (readability beats realism).
- Handshake: 0.8 s per message + 0.4 s pause.
- Scene: its `duration`, plus 0.6 s crossfade of the caption. Total loop = sum of scenes.
- On loop restart, reset all states to scene 1 with a 0.5 s fade, never a hard jump.
- Respect `prefers-reduced-motion`: CSS media query that freezes on the final frame of scene 1.

## Captions
- Bottom-centre caption bar, one line per scene, from `scenes[].caption`.
- For handshakes, a step counter "2/4" on the left of the caption.
