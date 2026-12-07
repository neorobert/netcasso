#!/usr/bin/env python3
"""Render a Netcasso spec with flows/scenes to a looping animated SVG (SMIL, no JavaScript).

Usage:
  python3 scripts/render_anim_svg.py spec.yaml [-o out.svg]

  -o   output path (default: <spec>.anim.svg next to the spec)

The base drawing comes from render_svg.py (same layout). On top of it, one global timeline
plays every scene in order, then a short reset, then loops:
  - packet     a small rect travels hop by hop (0.6 s per hop), arrival ring at each node
  - stream     dashed line flowing along the path for the whole scene
  - handshake  one pill per message, endpoint to endpoint, with "n/N label" above the caption
  - states     cumulative per scene: halos (active/standby/degraded/down), link cut/blocked/
               degraded overlays; elements that change in a scene flash twice when it starts
  - captions   bottom-centre bar per scene
The file plays inside <img>, slides and browsers. prefers-reduced-motion shows scene 1 still.
A scene shorter than its flows need is lengthened (reported on stdout).
"""
import sys
from collections import deque

from . import render_svg as R

HOP = 0.6          # seconds per hop
MSG = 0.8          # seconds per handshake message
MSG_GAP = 0.4      # pause after each message
PACKET_EVERY = 1.2 # spacing between packets of the same flow
RESET = 0.6        # quiet time at the end of the loop
FADE = 0.25
PLANE_COLOR = {"data": "blue", "control": "violet", "mgmt": "teal"}


def f(x):
    return f"{x:.4f}".rstrip("0").rstrip(".") if x else "0"


class Timeline:
    def __init__(self, total):
        self.T = total

    def k(self, t):
        return f(min(max(t / self.T, 0.0), 1.0))

    def window(self, t0, t1, fade=FADE):
        """opacity 0 -> 1 during [t0, t1] (with fades), 0 elsewhere."""
        a, d = max(t0, 0), min(t1, self.T)
        fade = min(fade, (d - a) / 3)
        kt = [0, a, a + fade, d - fade, d, self.T]
        return (f'<animate attributeName="opacity" dur="{f(self.T)}s" repeatCount="indefinite" '
                f'calcMode="linear" keyTimes="{";".join(self.k(t) for t in kt)}" values="0;0;1;1;0;0"/>')

    def flash(self, t0, length=0.8):
        kt = [0, t0, t0 + length * 0.25, t0 + length * 0.5, t0 + length * 0.75, t0 + length, self.T]
        return (f'<animate attributeName="opacity" dur="{f(self.T)}s" repeatCount="indefinite" '
                f'calcMode="linear" keyTimes="{";".join(self.k(t) for t in kt)}" values="0;0;1;0;1;0;0"/>')


# ---------------------------------------------------------------- geometry helpers
def shortest_path(adj, a, b):
    prev, q = {a: None}, deque([a])
    while q:
        n = q.popleft()
        if n == b:
            break
        for m in adj.get(n, []):
            if m not in prev:
                prev[m] = n
                q.append(m)
    if b not in prev:
        return [a, b]
    path = [b]
    while prev[path[-1]] is not None:
        path.append(prev[path[-1]])
    return path[::-1]


def polyline(points):
    return "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points)


def cumulative(points):
    acc = [0.0]
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        acc.append(acc[-1] + ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5)
    total = acc[-1] or 1
    return [a / total for a in acc]


# ---------------------------------------------------------------- primitives
def route(pos, geom, path):
    """Points a packet or stream follows along path (node ids): node centres, plus the waypoints
    of a link the renderer bent around another node. Returns (points, index of each node in them)."""
    bent = {}
    for g in geom.values():
        if g.get("via"):
            bent.setdefault((g["a"], g["b"]), [tuple(w) for w in g["via"]])
            bent.setdefault((g["b"], g["a"]), [tuple(w) for w in reversed(g["via"])])
    pts, at = [pos[path[0]]], [0]
    for n0, n1 in zip(path, path[1:]):
        pts.extend(bent.get((n0, n1), []))
        pts.append(pos[n1])
        at.append(len(pts) - 1)
    return pts, at


def packet(tl, pts, t_start, col, hop=HOP, at=None):
    """One packet along pts starting at t_start; returns (svg, arrival times per node).
    at: indexes of the nodes in pts (None: every point is a node). A waypoint between two nodes
    is reached in proportion to the distance, so each hop still takes `hop` seconds."""
    fracs = cumulative(pts)
    at = list(range(len(pts))) if at is None else at
    times = [t_start + i * hop for i in range(len(at))]
    every = list(times)
    if len(at) != len(pts):
        every = []
        for k, (i0, i1) in enumerate(zip(at, at[1:])):
            span = (fracs[i1] - fracs[i0]) or 1
            every.extend(times[k] + hop * (fracs[i] - fracs[i0]) / span for i in range(i0, i1))
        every.append(times[-1])
    kt = [0] + every + [tl.T]
    kp = [0] + fracs + [1]
    motion = (f'<animateMotion dur="{f(tl.T)}s" repeatCount="indefinite" calcMode="linear" rotate="auto" '
              f'path="{polyline(pts)}" keyTimes="{";".join(tl.k(t) for t in kt)}" '
              f'keyPoints="{";".join(f(p) for p in kp)}"/>')
    svg = (f'<g opacity="0" class="nc-anim">{tl.window(t_start, times[-1] + 0.05, fade=0.08)}'
           f'<g>{motion}<rect x="-8" y="-5" width="16" height="10" rx="3" fill="{col}" '
           f'stroke="#FFFFFF" stroke-width="1.2"/></g></g>')
    return svg, times


def arrival_ring(tl, x, y, t, col, s=72):
    r0, r1 = s / 2 + 2, s / 2 + 22
    kt = ";".join(tl.k(v) for v in (0, t, t, t + 0.45, tl.T))
    return (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r0:.0f}" fill="none" stroke="{col}" stroke-width="3" '
            f'opacity="0" class="nc-anim">'
            f'<animate attributeName="opacity" dur="{f(tl.T)}s" repeatCount="indefinite" '
            f'keyTimes="{kt}" values="0;0;0.75;0;0"/>'
            f'<animate attributeName="r" dur="{f(tl.T)}s" repeatCount="indefinite" '
            f'keyTimes="{kt}" values="{r0:.0f};{r0:.0f};{r0:.0f};{r1:.0f};{r1:.0f}"/></circle>')


def pill_at(tl, x, y, t, dur, text, fill, fg="#FFFFFF", size=13):
    """A labelled pill that pops up at (x, y) at time t for `dur` seconds."""
    w = R.text_w(text, size, True) + 24
    return (f'<g opacity="0" class="nc-anim">{tl.window(t, t + dur, fade=0.12)}'
            f'<rect x="{x - w / 2:.1f}" y="{y - 13:.1f}" width="{w:.1f}" height="26" rx="13" fill="{fill}"/>'
            f'<text x="{x:.1f}" y="{y + 4.5:.1f}" text-anchor="middle" font-size="{size}" font-weight="700" '
            f'letter-spacing="0.5" fill="{fg}">{R.esc(text)}</text></g>')


def drop_mark(tl, C, x, y, t, s):
    """Packet dropped at a node: a red packet that shrinks and fades, a red x, and a DROPPED pill."""
    kt = ";".join(tl.k(v) for v in (0, t, t, t + 0.7, tl.T))
    red = C["red"]
    burst = (f'<rect x="-9" y="-6" width="18" height="12" rx="3" fill="{red}" transform="translate({x:.1f},{y:.1f})" '
             f'opacity="0" class="nc-anim"><animate attributeName="opacity" dur="{f(tl.T)}s" repeatCount="indefinite" '
             f'keyTimes="{kt}" values="0;0;1;0;0"/></rect>')
    cross = (f'<g opacity="0" class="nc-anim">{tl.window(t, t + 1.4, fade=0.1)}'
             f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{s / 2 + 6:.0f}" fill="{red}" fill-opacity="0.12" stroke="{red}" '
             f'stroke-width="3"/><path d="M{x - 12:.1f},{y - 12:.1f} L{x + 12:.1f},{y + 12:.1f} M{x + 12:.1f},{y - 12:.1f} '
             f'L{x - 12:.1f},{y + 12:.1f}" stroke="{red}" stroke-width="5" stroke-linecap="round"/></g>')
    return burst + cross + pill_at(tl, x, y - s / 2 - 22, t, 1.6, "DROPPED", red)


def stream(tl, pts, t0, t1, col):
    return (f'<path d="{polyline(pts)}" fill="none" stroke="{col}" stroke-width="3.5" stroke-linecap="round" '
            f'stroke-dasharray="10 8" opacity="0" class="nc-anim">{tl.window(t0, t1)}'
            f'<animate attributeName="stroke-dashoffset" from="0" to="-36" dur="0.6s" repeatCount="indefinite"/>'
            f'</path>')


def node_overlay(C, x, y, st, s):
    halo = {"active": "green", "standby": "amber", "degraded": "amber", "down": "red"}.get(st)
    if not halo:
        return ""
    dash = ' stroke-dasharray="5 4"' if st == "degraded" else ""
    out = (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{s / 2 + 8}" fill="{C[halo]}" fill-opacity="0.10" '
           f'stroke="{C[halo]}" stroke-width="{4 if st == "down" else 3}"{dash}/>')
    if st == "down":
        out += R.down_pill(C, x, y - s / 2 - 12)
    return out


def link_overlay(C, g, st):
    if g.get("tunnel") or st == "up":
        return ""
    col = C["amber"] if st == "degraded" else C["red"]
    sx, sy, ex, ey, ux, uy, px, py = (g[k] for k in ("sx", "sy", "ex", "ey", "ux", "uy", "px", "py"))
    if g["kind"] == "wan":
        m1 = (sx + (ex - sx) * 0.44, sy + (ey - sy) * 0.44)
        m2 = (sx + (ex - sx) * 0.56, sy + (ey - sy) * 0.56)
        d = (f"M{sx:.1f},{sy:.1f} L{m1[0]:.1f},{m1[1]:.1f} L{m1[0] + px * 9:.1f},{m1[1] + py * 9:.1f} "
             f"L{m2[0] - px * 9:.1f},{m2[1] - py * 9:.1f} L{m2[0]:.1f},{m2[1]:.1f} L{ex:.1f},{ey:.1f}")
    else:
        d = f"M{sx:.1f},{sy:.1f} L{ex:.1f},{ey:.1f}"
    mx, my = (sx + ex) / 2, (sy + ey) / 2
    if g.get("via"):                       # bent around a node: overlay and marks follow it
        pts = [(sx, sy), *map(tuple, g["via"]), (ex, ey)]
        d = R.poly_d(pts)
        mx, my, ux, uy = R.poly_at(pts, 0.5)
        px, py = -uy, ux
    out = f'<path d="{d}" fill="none" stroke="{col}" stroke-width="3" stroke-linejoin="round"/>'
    if st == "cut":
        for o in (-5, 5):
            cx, cy = mx + ux * o, my + uy * o
            out += (f'<line x1="{cx + px * 9 - ux * 4:.1f}" y1="{cy + py * 9 - uy * 4:.1f}" '
                    f'x2="{cx - px * 9 + ux * 4:.1f}" y2="{cy - py * 9 + uy * 4:.1f}" '
                    f'stroke="{C["red"]}" stroke-width="3" stroke-linecap="round"/>')
    elif st == "blocked":
        out += f'<rect x="{mx - 7:.1f}" y="{my - 7:.1f}" width="14" height="14" rx="3" fill="{C["red"]}"/>'
    return out


def flash_ring(C, tl, x, y, t0, col, s=None):
    return (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{(s or R.ICON) / 2 + 14}" fill="none" stroke="{col}" '
            f'stroke-width="5" opacity="0" class="nc-anim">{tl.flash(t0)}</circle>')


# ---------------------------------------------------------------- main build
def build(spec, byline_date=None):
    R.iconlib.apply_vendor_labels(spec)
    meta = spec["meta"]
    C = R.THEMES[meta.get("theme", "light")]
    nodes = {n["id"]: n for n in spec["nodes"]}
    flows = {fl["id"]: fl for fl in spec.get("flows", [])}
    adj = R.build_adjacency(spec)
    notes = []

    scenes = spec.get("scenes") or [{"id": "all", "flows": list(flows), "duration": 0}]
    referenced = {fid for s in scenes for fid in s.get("flows", [])}
    for fid in flows:
        if fid not in referenced:
            notes.append(f"flow '{fid}' is not used by any scene (not animated)")

    def flow_need(fl):
        if fl["kind"] == "handshake":
            return 0.3 + fl.get("start", 0) + len(fl.get("messages", [])) * (MSG + MSG_GAP)
        if fl["kind"] == "packet":
            tail = 1.6 if (fl.get("action") == "drop" or fl.get("nat")) else 0.3
            return 0.2 + fl.get("start", 0) + (len(fl["path"]) - 1) * HOP + tail
        return 2.0 + fl.get("start", 0)

    # timeline
    plan, t = [], 0.0
    for s in scenes:
        need = max([flow_need(flows[fid]) for fid in s.get("flows", []) if fid in flows] + [0])
        d = max(s.get("duration") or 4.0, need)
        if s.get("duration") and d > s["duration"] + 1e-6:
            notes.append(f"scene '{s['id']}' lengthened {s['duration']}s -> {d:.1f}s to fit its flows")
        plan.append((s, t, t + d))
        t += d
    T = t + RESET
    tl = Timeline(T)
    has_caption = any(s.get("caption") for s in scenes) or any(
        flows[fid]["kind"] == "handshake" for s in scenes for fid in s.get("flows", []) if fid in flows)

    # first pass: geometry
    reserve = 96 if has_caption else 0
    all_states = {c["state"] for s in scenes for c in s.get("changes", [])}
    _, layout, _ = R.render(spec, ha_halos=False, layers={"css": " "}, legend_states=all_states, reserve_bottom=reserve,
                          byline_date=byline_date)
    pos = {k: (v["x"], v["y"]) for k, v in layout["nodes"].items()}
    size = {k: v.get("s", R.ICON) for k, v in layout["nodes"].items()}
    geom = layout["links"]
    capx, capy = layout["caption"]

    under, over, top, still = [], [], [], []
    state = {}
    for si, (s, t0, t1) in enumerate(plan):
        changed = set()
        for c in s.get("changes", []):
            state[c["target"]] = c["state"]
            changed.add(c["target"])
        # ---- cumulative state overlays for this scene
        parts = []
        for target, st in state.items():
            if target in nodes:
                parts.append(node_overlay(C, *pos[target], st, size[target]))
            elif target in geom:
                parts.append(link_overlay(C, geom[target], st))
        body = "".join(p for p in parts if p)
        if body:
            over.append(f'<g opacity="0" class="nc-anim">{tl.window(t0, t1)}{body}</g>')
            if si == 0:
                still.append(f'<g class="nc-still">{body}</g>')
        for target in sorted(changed):  # flash what changed, in a hash-independent order
            st = state[target]
            col = C[{"active": "green", "standby": "amber", "degraded": "amber", "up": "green"}.get(st, "red")]
            if target in nodes:
                over.append(flash_ring(C, tl, *pos[target], t0, col, size[target]))
            elif target in geom and not geom[target].get("tunnel"):
                g = geom[target]
                mx, my = ((g["sx"] + g["ex"]) / 2, (g["sy"] + g["ey"]) / 2) if not g.get("via") else \
                    R.poly_at([(g["sx"], g["sy"]), *map(tuple, g["via"]), (g["ex"], g["ey"])], 0.5)[:2]
                over.append(flash_ring(C, tl, mx, my, t0, col))

        # ---- flows
        for fid in s.get("flows", []):
            fl = flows.get(fid)
            if not fl:
                continue
            col = C.get(fl.get("color") or PLANE_COLOR.get(fl.get("plane", "data"), "blue"), fl.get("color"))
            if fl["kind"] == "packet":
                pts, at = route(pos, geom, fl["path"])
                travel = (len(at) - 1) * HOP
                start = t0 + 0.2 + fl.get("start", 0)
                action = fl.get("action")
                nat = fl.get("nat")
                # a drop or a NAT needs time to read: send fewer packets, spaced further apart
                every = 2.2 if (action == "drop" or nat) else PACKET_EVERY
                while True:
                    svg, times = packet(tl, pts, start, col, at=at)
                    under.append(svg)
                    last = fl["path"][-1]
                    for n, ta in zip(fl["path"][1:], times[1:]):
                        if n == last and action == "drop":
                            over.append(drop_mark(tl, C, *pos[n], ta, size[n]))
                        elif n == last and action == "deliver":
                            under.append(arrival_ring(tl, *pos[n], ta, C["green"], size[n]))
                            over.append(pill_at(tl, pos[n][0], pos[n][1] - size[n] / 2 - 22, ta, 1.2,
                                                "DELIVERED", C["green"]))
                        else:
                            under.append(arrival_ring(tl, *pos[n], ta, col, size[n]))
                        if nat and n == nat["at"]:
                            over.append(pill_at(tl, pos[n][0], pos[n][1] - size[n] / 2 - 22, ta, 1.3,
                                                nat["text"], C["amber"], "#111827", 12))
                    start += every
                    if start + travel > t1 - 0.2:
                        break
            elif fl["kind"] == "stream":
                under.append(stream(tl, route(pos, geom, fl["path"])[0], t0 + fl.get("start", 0), t1, col))
            else:  # handshake
                msgs = fl.get("messages", [])
                for mi, m in enumerate(msgs):
                    ts = t0 + 0.3 + fl.get("start", 0) + mi * (MSG + MSG_GAP)
                    path = shortest_path(adj, m["from"], m["to"])
                    pts = [pos[n] for n in path]
                    svg, times = packet(tl, pts, ts, col, hop=MSG / max(len(pts) - 1, 1))
                    under.append(svg.replace('width="16" height="10" rx="3"', 'width="26" height="14" rx="7"')
                                 .replace('x="-8" y="-5"', 'x="-13" y="-7"'))
                    under.append(arrival_ring(tl, *pos[m["to"]], times[-1], col, size[m["to"]]))
                    label = (f'{mi + 1}/{len(msgs)}   ' if len(msgs) > 1 else "") + m.get("label", "")
                    label = label.strip()
                    end = ts + MSG + MSG_GAP - 0.05 if mi < len(msgs) - 1 else t1
                    top.append(f'<text x="{capx:.1f}" y="{capy - 30:.1f}" text-anchor="middle" font-size="15" '
                               f'font-weight="600" fill="{col}" class="halo nc-anim" opacity="0">'
                               f'{tl.window(ts, end, fade=0.12)}{R.esc(label)}</text>')

        # ---- table rows highlighted during this scene (e.g. the policy rule that matched)
        for hl in s.get("highlight", []):
            ng = layout.get("annotations", {}).get(hl["note"])
            if ng and hl["row"] < len(ng.get("row_tops", [])):
                top.append(f'<rect x="{ng["row_x"]:.1f}" y="{ng["row_tops"][hl["row"]]:.1f}" width="{ng["row_w"]:.1f}" '
                           f'height="{ng["row_h"]:.1f}" rx="4" fill="{ng["color"]}" fill-opacity="0.22" '
                           f'stroke="{ng["color"]}" stroke-width="1.5" opacity="0" class="nc-anim">'
                           f'{tl.window(t0, t1)}</rect>')

        # ---- caption
        cap = s.get("caption")
        if cap:
            w = R.text_w(cap, 16) + 56
            bar = (f'<rect x="{capx - w / 2:.1f}" y="{capy + 2:.1f}" width="{w:.1f}" height="34" rx="17" '
                   f'fill="{C["ink"]}" fill-opacity="0.92"/>'
                   f'<text x="{capx:.1f}" y="{capy + 24.5:.1f}" text-anchor="middle" font-size="16" '
                   f'font-weight="500" fill="{C["bg"]}">'
                   f'<tspan fill-opacity="0.6">{si + 1}/{len(plan)}  </tspan>{R.esc(cap)}</text>')
            top.append(f'<g opacity="0" class="nc-anim">{tl.window(t0, t1)}{bar}</g>')
            if si == 0:
                still.append(f'<g class="nc-still">{bar}</g>')

    css = (" .nc-still{display:none}"
           " @media (prefers-reduced-motion: reduce){.nc-anim{display:none}.nc-still{display:inline}}")
    n_sc = len(plan) if spec.get("scenes") else 0
    note = f"Animated · {n_sc} scene{'s' if n_sc != 1 else ''} · {T:.1f} s loop" if n_sc else f"Animated · {T:.1f} s loop"
    svg, layout2, warnings = R.render(spec, ha_halos=False, layers={"css": css, "under_nodes": under, "over_nodes": over,
                                                     "top": top + still},
                                      legend_states=all_states, reserve_bottom=reserve, byline_note=note,
                                      byline_date=byline_date)
    return svg, plan, T, notes, warnings


if __name__ == "__main__":  # python -m netcasso.engine.render_anim_svg: the CLI lives in netcasso.cli
    from ..cli import render_anim_main
    raise SystemExit(render_anim_main(sys.argv[1:]))
