#!/usr/bin/env python3
"""Draw the two futuristic Netcasso icon sets (original artwork, CC0) from code.

  python3 tools/make_futuristic.py                  # write src/netcasso/data/icons/netcasso-{glass,neon}/ + manifest
  python3 tools/make_futuristic.py --sheet out.svg  # also a contact sheet (both sets, light and dark)
  python3 tools/make_futuristic.py --no-write --sheet out.svg

netcasso-glass  "Glass Core": isometric devices with brushed-steel sides, glass tops and glyphs
                drawn as light; services are holograms projected above a 1U host.
netcasso-neon   "Neon HUD": dark bodies with neon outlines and HUD corner marks; the same
                drawings as the Netcasso set (tools/make_icons.py), repainted.
Firewalls burn light orange in both. Glows are layered strokes, not SVG filters, so they survive
draw.io, Visio and PowerPoint. Same names and node types as the Netcasso set.
"""
import argparse
import base64
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import make_icons as MI  # noqa: E402  (stroke font, Netcasso drawings, Pen)

ROOT = Path(__file__).resolve().parent.parent           # the repo
ICONS = ROOT / "src" / "netcasso" / "data" / "icons"

ICE, CYAN, CYAN2 = "#E6FBFF", "#38BDF8", "#22D3EE"
STEEL_LINE = "#6B7C90"
FIRE = dict(core="#FFF4EA", halo="#FB923C", edge="#FDBA74", panel="#1C0E07",
            glass=[(0, "#6B4A3A", 1), (0.55, "#33221A", 1), (1, "#160E0A", 1)],
            body=[(0, "#2A160C", 1), (1, "#0E0704", 1)])


# ================================================================== primitives
def f(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def path(d, **a):
    attrs = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in a.items())
    return f'<path d="{d}" {attrs}/>'


def line_d(*pts):
    return "M" + " L".join(f"{f(x)},{f(y)}" for x, y in pts)


def poly_d(*pts):
    return line_d(*pts) + " Z"


def stroke(d, color, w, op=1.0, cap="round", dash=None):
    extra = {"stroke_dasharray": dash} if dash else {}
    return path(d, fill="none", stroke=color, stroke_width=f(w), stroke_opacity=f(op),
                stroke_linecap=cap, stroke_linejoin="round", **extra)


def glow(d, w, core=ICE, halo=CYAN, strength=1.0, dash=None):
    """A line of light: two soft halos under a bright core."""
    return (stroke(d, halo, w * 3.4, 0.13 * strength, dash=dash) + stroke(d, halo, w * 2.1, 0.32 * strength, dash=dash)
            + stroke(d, core, w, dash=dash))


def glow_fill(d, w, core=ICE, halo=CYAN):
    return (stroke(d, halo, w * 2.4, 0.13) + stroke(d, halo, w * 1.4, 0.32)
            + path(d, fill=core, stroke=core, stroke_width=f(w * 0.4), stroke_linejoin="round"))


HOLO_EDGE, HOLO_CORE = "#0369A1", "#BAE6FD"


def hglow(d, w, halo=CYAN, edge=HOLO_EDGE, core=HOLO_CORE, dash=None):
    """Light floating over the background: a dark edge so it reads on white, a bright core and
    a halo so it glows on dark."""
    return (stroke(d, halo, w * 3.2, 0.12, dash=dash) + stroke(d, edge, w * 1.45, 0.95, dash=dash)
            + stroke(d, core, w * 0.7, dash=dash))


def hdot(x, y, r, halo=CYAN):
    return (f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r * 2)}" fill="{halo}" fill-opacity="0.16"/>'
            f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r * 1.25)}" fill="{HOLO_EDGE}"/>'
            f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r * 0.7)}" fill="{HOLO_CORE}"/>')


def glow_dot(x, y, r, core=ICE, halo=CYAN):
    return (f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r * 2.2)}" fill="{halo}" fill-opacity="0.16"/>'
            f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r * 1.5)}" fill="{halo}" fill-opacity="0.32"/>'
            f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r)}" fill="{core}"/>')


def arrow(x1, y1, x2, y2, hl=6.5, hw=4.6):
    L = math.hypot(x2 - x1, y2 - y1)
    ux, uy = (x2 - x1) / L, (y2 - y1) / L
    bx, by = x2 - ux * hl, y2 - uy * hl
    nx, ny = -uy, ux
    return (line_d((x1, y1), (bx + ux * 0.8, by + uy * 0.8)),
            poly_d((x2, y2), (bx + nx * hw, by + ny * hw), (bx - nx * hw, by - ny * hw)))


def glow_arrow(x1, y1, x2, y2, w=2.4, hl=6.5, hw=4.6, core=ICE, halo=CYAN):
    s, h = arrow(x1, y1, x2, y2, hl, hw)
    return glow(s, w, core, halo) + glow_fill(h, w * 0.9, core, halo)


def arc_d(cx, cy, r, a0, a1):
    p0 = (cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0)))
    p1 = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
    large = 1 if (a1 - a0) % 360 > 180 else 0
    return f"M{f(p0[0])},{f(p0[1])} A{f(r)},{f(r)} 0 {large} 1 {f(p1[0])},{f(p1[1])}"


def glow_text(s, cx, cy, cap, core=ICE, halo=CYAN, w=None):
    d, width = MI.text_path(s, cap)
    return glow(MI.shift(d, cx - width / 2, cy - cap / 2), w or cap * 0.2, core, halo)


def lin(id_, stops, x1=0, y1=0, x2=0, y2=1):
    s = "".join(f'<stop offset="{o}" stop-color="{c}"' + ("" if op == 1 else f' stop-opacity="{op}"') + "/>"
                for o, c, op in stops)
    return f'<linearGradient id="{id_}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">{s}</linearGradient>'


def rad(id_, stops, cx=0.5, cy=0.5, r=0.5):
    s = "".join(f'<stop offset="{o}" stop-color="{c}" stop-opacity="{op}"/>' for o, c, op in stops)
    return f'<radialGradient id="{id_}" cx="{cx}" cy="{cy}" r="{r}">{s}</radialGradient>'


def svg(w, h, body, defs, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">\n'
            f"<title>{title}</title>\n<defs>{defs}</defs>\n{body}\n</svg>\n")


# ================================================================== Glass Core
STEEL_DARK = [(0, "#3A4757", 1), (1, "#141A22", 1)]
STEEL_LIGHT = [(0, "#556579", 1), (1, "#1E2630", 1)]
GLASS = [(0, "#2B78B3", 1), (0.55, "#123A5E", 1), (1, "#0A1F35", 1)]
SIDE = [(0, "#151B23", 1), (0.35, "#4E5E70", 1), (0.7, "#2A3441", 1), (1, "#11161D", 1)]


class G:
    """One Glass Core drawing: collects elements and the gradients they use (ids prefixed)."""

    def __init__(self, name, halo=CYAN, glass=GLASS):
        self.p = f"g-{name}-"
        self.out, self.halo = [], halo
        self.defs = (lin(self.p + "s1", STEEL_DARK) + lin(self.p + "s2", STEEL_LIGHT)
                     + lin(self.p + "gl", glass, 0, 0, 1, 1) + lin(self.p + "side", SIDE, 0, 0, 1, 0)
                     + rad(self.p + "g", [(0, halo, 0.45), (0.6, halo, 0.12), (1, halo, 0)])
                     + lin(self.p + "beam", [(0, halo, 0.30), (1, halo, 0)], 0, 1, 0, 0)
                     + lin(self.p + "vg", [(0, "#7DD3FC", 0.45), (1, "#0EA5E9", 0.18)], 0, 0, 1, 1))

    def u(self, id_):
        return f"url(#{self.p}{id_})"

    def add(self, *s):
        self.out.extend(s)

    def ground(self, cx, cy, rx, ry):
        self.add(f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(rx)}" ry="{f(ry)}" fill="{self.u("g")}"/>')

    def svg(self, w, h, title):
        return svg(w, h, "".join(self.out), self.defs, title)


class Iso:
    """2:1 isometric frame: (u, v, h) -> screen, origin (u=v=h=0) at (X0, Y0)."""

    def __init__(self, X0, Y0):
        self.X0, self.Y0 = X0, Y0

    def P(self, u, v, h=0):
        return (self.X0 + u - v, self.Y0 + (u + v) / 2 - h)

    def top(self, h):                     # (u, v) on the plane at height h
        return f"matrix(1 0.5 -1 0.5 {f(self.X0)} {f(self.Y0 - h)})"

    def left(self, D, hb=0):              # (u, h) on the face v = D
        return f"matrix(1 0.5 0 -1 {f(self.X0 - D)} {f(self.Y0 + D / 2 - hb)})"

    def right(self, L, hb=0):             # (v, h) on the face u = L
        return f"matrix(-1 0.5 0 -1 {f(self.X0 + L)} {f(self.Y0 + L / 2 - hb)})"


def box(g, iso, L, D, H, hb=0, top=None, left=None, right=None, rim=True, edge="#0B0F14"):
    P = iso.P
    lf = poly_d(P(0, D, hb), P(L, D, hb), P(L, D, hb + H), P(0, D, hb + H))
    rf = poly_d(P(L, 0, hb), P(L, D, hb), P(L, D, hb + H), P(L, 0, hb + H))
    tf = poly_d(P(0, 0, hb + H), P(L, 0, hb + H), P(L, D, hb + H), P(0, D, hb + H))
    g.add(path(lf, fill=left or g.u("s1"), stroke=edge, stroke_width="0.8", stroke_linejoin="round"),
          path(rf, fill=right or g.u("s2"), stroke=edge, stroke_width="0.8", stroke_linejoin="round"),
          path(tf, fill=top or g.u("gl"), stroke="#9FB3C8", stroke_width="0.8", stroke_linejoin="round"))
    if rim:
        g.add(stroke(line_d(P(0, D, hb + H), P(L, D, hb + H), P(L, 0, hb + H)), "#C9D6E3", 0.7, 0.8))


def puck(g, cx, cy, R, H, top=None, ring=True, rim_top=True):
    """Cylinder: top ellipse centred (cx, cy), face radius R, height H. Returns (rx, ry)."""
    rx, ry = R * math.sqrt(2), R * math.sqrt(2) / 2
    side = (f"M{f(cx - rx)},{f(cy)} L{f(cx - rx)},{f(cy + H)} A{f(rx)},{f(ry)} 0 0 0 {f(cx + rx)},{f(cy + H)} "
            f"L{f(cx + rx)},{f(cy)} A{f(rx)},{f(ry)} 0 0 1 {f(cx - rx)},{f(cy)} Z")
    g.add(path(side, fill=g.u("side"), stroke="#0B0F14", stroke_width="0.8"))
    if ring:
        g.add(glow(f"M{f(cx - rx + 2.5)},{f(cy + H * 0.62)} A{f(rx - 1)},{f(ry - 0.5)} 0 0 0 {f(cx + rx - 2.5)},{f(cy + H * 0.62)}",
                   1.0, ICE, g.halo, 0.9))
    if rim_top:
        g.add(f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(rx)}" ry="{f(ry)}" fill="{g.u("s2")}" stroke="#9FB3C8" stroke-width="0.8"/>',
              f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(rx - 3.5)}" ry="{f(ry - 1.75)}" fill="{top or g.u("gl")}" '
              f'stroke="#7DD3FC" stroke-width="0.7" stroke-opacity="0.8"/>')
    else:
        g.add(f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(rx)}" ry="{f(ry)}" fill="{top or g.u("gl")}" stroke="#9FB3C8" stroke-width="0.8"/>')
    return rx, ry


def beams(g, x, y0, y1, wb, wt):
    """A projection cone from a device top (y0) up to a hologram (y1)."""
    g.add(path(poly_d((x - wb, y0), (x + wb, y0), (x + wt, y1), (x - wt, y1)), fill=g.u("beam")),
          stroke(line_d((x - wb, y0), (x - wt, y1)), g.halo, 0.6, 0.35),
          stroke(line_d((x + wb, y0), (x + wt, y1)), g.halo, 0.6, 0.35))


def holo_panel(g, cx, cy, w, h):
    g.add(f'<rect x="{f(cx - w / 2)}" y="{f(cy - h / 2)}" width="{f(w)}" height="{f(h)}" rx="4" fill="#0B2540" '
          f'fill-opacity="0.55" stroke="{g.halo}" stroke-width="0.8" stroke-opacity="0.85"/>')


def holo_tag(g, x, y, text, cap=7.5):
    d, width = MI.text_path(text, cap)
    w, h = width + cap * 1.4, cap * 1.9
    g.add(f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(h)}" rx="{f(h / 2)}" fill="#06121F" fill-opacity="0.9" '
          f'stroke="{g.halo}" stroke-width="0.9"/>',
          glow_text(text, x + w / 2, y + h / 2, cap, ICE, g.halo))


def top_glyph(g, iso, H, svg_):
    g.add(f'<g transform="{iso.top(H)}">{svg_}</g>')


# ---------------------------------------------------------------- holo glyphs (flat, centred)
def hg_wifi(cx, cy, s, halo=CYAN):
    out = "".join(hglow(arc_d(cx, cy, r * s, -135, -45), 2.0 * s ** 0.5, halo) for r in (5, 10, 15))
    return out + hdot(cx, cy, 2.0 * s ** 0.5, halo)


def hg_lock(cx, cy, s, halo=CYAN):
    body = f"M{f(cx - 9 * s)},{f(cy - 2 * s)} h{f(18 * s)} v{f(13 * s)} h{f(-18 * s)} Z"
    shackle = f"M{f(cx - 5.5 * s)},{f(cy - 2 * s)} v{f(-5 * s)} a{f(5.5 * s)},{f(5.5 * s)} 0 0 1 {f(11 * s)},0 v{f(5 * s)}"
    return (path(body, fill=halo, fill_opacity="0.16") + hglow(body, 1.9 * s, halo) + hglow(shackle, 2.1 * s, halo)
            + hdot(cx, cy + 3.5 * s, 1.6 * s, halo))


def hg_key(cx, cy, s, halo=CYAN):
    ring = f"M{f(cx - 12 * s)},{f(cy)} a{f(5.5 * s)},{f(5.5 * s)} 0 1 0 {f(11 * s)},0 a{f(5.5 * s)},{f(5.5 * s)} 0 1 0 {f(-11 * s)},0"
    shaft = line_d((cx - 1 * s, cy), (cx + 13 * s, cy)) + " " + line_d((cx + 7 * s, cy), (cx + 7 * s, cy + 5 * s)) \
        + " " + line_d((cx + 11.5 * s, cy), (cx + 11.5 * s, cy + 4 * s))
    return (f'<g transform="rotate(-30 {f(cx)} {f(cy)})">' + hglow(ring, 2.1 * s, halo) + hglow(shaft, 2.1 * s, halo) + "</g>")


def hg_shield(cx, cy, s, halo=CYAN):
    sh = (f"M{f(cx)},{f(cy - 13 * s)} L{f(cx + 11 * s)},{f(cy - 9 * s)} L{f(cx + 11 * s)},{f(cy - 1 * s)} "
          f"Q{f(cx + 11 * s)},{f(cy + 9 * s)} {f(cx)},{f(cy + 14 * s)} Q{f(cx - 11 * s)},{f(cy + 9 * s)} {f(cx - 11 * s)},{f(cy - 1 * s)} "
          f"L{f(cx - 11 * s)},{f(cy - 9 * s)} Z")
    pulse = line_d((cx - 8 * s, cy), (cx - 4 * s, cy), (cx - 2 * s, cy - 5 * s), (cx + 1.5 * s, cy + 5 * s),
                   (cx + 4 * s, cy - 2 * s), (cx + 5.5 * s, cy), (cx + 8 * s, cy))
    return path(sh, fill=halo, fill_opacity="0.16") + hglow(sh, 1.9 * s, halo) + hglow(pulse, 1.6 * s, halo)


def hg_doc(cx, cy, s, halo=CYAN):
    pg = (f"M{f(cx - 9 * s)},{f(cy - 13 * s)} L{f(cx + 4 * s)},{f(cy - 13 * s)} L{f(cx + 9 * s)},{f(cy - 8 * s)} "
          f"L{f(cx + 9 * s)},{f(cy + 13 * s)} L{f(cx - 9 * s)},{f(cy + 13 * s)} Z")
    fold = line_d((cx + 4 * s, cy - 13 * s), (cx + 4 * s, cy - 8 * s), (cx + 9 * s, cy - 8 * s))
    lines = " ".join(line_d((cx - 5 * s, cy + y * s), (cx + 5 * s, cy + y * s)) for y in (-2, 3, 8))
    return path(pg, fill=halo, fill_opacity="0.16") + hglow(pg, 1.8 * s, halo) + hglow(fold, 1.5 * s, halo) + hglow(lines, 1.6 * s, halo)


def hg_nodes(cx, cy, s, halo=CYAN):
    pts = [(cx, cy - 10 * s), (cx - 11 * s, cy + 8 * s), (cx + 11 * s, cy + 8 * s)]
    out = []
    for (ax, ay), (bx, by) in [(pts[0], pts[1]), (pts[0], pts[2]), (pts[1], pts[2])]:
        L = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / L, (by - ay) / L
        out.append(hglow(line_d((ax + ux * 5 * s, ay + uy * 5 * s), (bx - ux * 5 * s, by - uy * 5 * s)), 1.7 * s, halo))
    for (x, y) in pts:
        c = f"M{f(x - 4.2 * s)},{f(y)} a{f(4.2 * s)},{f(4.2 * s)} 0 1 0 {f(8.4 * s)},0 a{f(4.2 * s)},{f(4.2 * s)} 0 1 0 {f(-8.4 * s)},0"
        out.append(path(c, fill=halo, fill_opacity="0.18") + hglow(c, 1.7 * s, halo))
    return "".join(out)


# ---------------------------------------------------------------- Glass Core drawings
def gc_router():
    g = G("router")
    cx, cy, H, R = 50, 33, 13, 29
    g.ground(50, 50, 47, 21)
    rx, ry = puck(g, cx, cy, R, H)
    m = f"matrix(1 0.5 -1 0.5 {cx} {cy})"
    traces = [line_d((-16, -9), (-9, -9), (-6, -12)), line_d((9, 14), (14, 14), (17, 11)),
              line_d((12, -15), (12, -10), (16, -6)), line_d((-14, 12), (-10, 16))]
    g.add(f'<g transform="{m}">' + "".join(stroke(t, CYAN, 0.8, 0.35) for t in traces) + "</g>")
    arrows = [(0, -5.5, 0, -21), (5.5, 0, 21, 0), (0, 5.5, 0, 21), (-5.5, 0, -21, 0)]
    g.add(f'<g transform="{m}">' + "".join(glow_arrow(*a, w=2.6, hl=7, hw=5.2) for a in arrows) + "</g>")
    g.add(stroke(f"M{f(cx - rx + 9)},{f(cy - 4)} A{f(rx - 6)},{f(ry - 3)} 0 0 1 {f(cx - 12)},{f(cy - ry + 3.6)}", "#FFFFFF", 1, 0.45))
    for dx in (-14, 0, 14):
        y = cy + H + ry - 6.2 - abs(dx) * 0.06
        g.add(glow(line_d((cx + dx - 2, y), (cx + dx + 2, y)), 0.9))
    return g.svg(100, 76, "Router")


def _switch(g, X0, Y0, L, D, H, lanes=(9, 7), ports=6, strength=1.0, short=0):
    iso = Iso(X0, Y0)
    box(g, iso, L, D, H)
    a, b = D * 0.33, D * 0.67
    lane = (glow_arrow(lanes[0], a, L - lanes[1] - short, a, w=2.6, hl=7, hw=5)
            + glow_arrow(L - lanes[0] - short, b, lanes[1], b, w=2.6, hl=7, hw=5))
    top_glyph(g, iso, H, lane)
    pts = []
    step = (L - 12) / ports
    for i in range(ports):
        u = 6 + i * step
        pts.append(f'<rect x="{f(u)}" y="{f(H * 0.25)}" width="{f(step * 0.68)}" height="{f(H * 0.42)}" rx="0.8" '
                   f'fill="#070B10" stroke="#3E4C5D" stroke-width="0.6"/>')
        pts.append(glow(line_d((u + 1.1, H * 0.8), (u + step * 0.55, H * 0.8)), 0.8, ICE, CYAN, strength))
    g.add(f'<g transform="{iso.left(D)}">{"".join(pts)}</g>')
    g.add(glow(line_d(iso.P(L + 0.1, 3, 2.2), iso.P(L + 0.1, D - 3, 2.2)), 1, ICE, CYAN, strength))
    return iso


def gc_switch_l2():
    g = G("switch-l2")
    g.ground(51, 55, 48, 19)
    _switch(g, 35, 24, 56, 26, 13)
    return g.svg(100, 76, "Layer 2 switch")


def gc_switch_l3():
    g = G("switch-l3")
    g.ground(51, 59, 48, 19)
    _switch(g, 35, 28, 56, 26, 13)
    holo_tag(g, 70, 4, "L3", 8)
    return g.svg(100, 80, "Layer 3 switch")


def gc_fex():
    g = G("fex")
    g.ground(51, 53, 42, 15)
    _switch(g, 37, 27, 48, 20, 9, lanes=(8, 6), ports=5, strength=0.85)
    return g.svg(100, 72, "Fabric extender")


def gc_firewall():
    g = G("firewall", halo=FIRE["halo"], glass=FIRE["glass"])
    c = FIRE
    X0, Y0, L, D, H = 29, 42, 50, 8, 34
    rows, joints = [3, 12.5, 22, 31.5], ((17, 33), (9, 25, 41))
    g.ground(50, 61, 38, 13)
    iso = Iso(X0, Y0)
    box(g, iso, L, D, H)
    w = [f'<rect x="2.5" y="2.5" width="{L - 5}" height="{H - 5}" rx="1.2" fill="{c["panel"]}" fill-opacity="0.88" '
         f'stroke="{c["edge"]}" stroke-width="0.6" stroke-opacity="0.8"/>']
    for hgt in rows[1:-1]:
        w.append(glow(line_d((4.5, hgt), (L - 4.5, hgt)), 1.1, c["core"], c["halo"]))
    for i, (lo, hi) in enumerate(zip(rows, rows[1:])):
        for x in joints[i % 2]:
            w.append(glow(line_d((x, lo + 1.2 if i == 0 else lo), (x, hi - 1.2 if i == len(rows) - 2 else hi)),
                          1.1, c["core"], c["halo"]))
    g.add(f'<g transform="{iso.left(D)}">{"".join(w)}</g>')
    vents = "".join(stroke(line_d((2, hh), (D - 2, hh)), "#0B0F14", 1.2, 0.8) for hh in (H - 11, H - 8, H - 5))
    g.add(f'<g transform="{iso.right(L)}">{vents}</g>')
    g.add(glow(line_d(iso.P(L - 2, D / 2, H), iso.P(2, D / 2, H)), 0.9, c["core"], c["halo"]))
    return g.svg(100, 80, "Firewall")


def gc_load_balancer():
    g = G("load-balancer")
    X0, Y0, L, D, H = 43, 24, 44, 30, 12
    g.ground(50, 56, 46, 18)
    iso = Iso(X0, Y0)
    box(g, iso, L, D, H)
    gl = (glow(line_d((5, 15), (17, 15)), 2.4) + glow_dot(18.5, 15, 2.6)
          + "".join(glow_arrow(20.5, 15, x2, y2, w=2.3, hl=6.3, hw=4.6) for x2, y2 in ((38, 5.5), (39.5, 15), (38, 24.5))))
    top_glyph(g, iso, H, gl)
    ports = "".join(f'<rect x="{f(6 + i * 9)}" y="3" width="6" height="5" rx="0.8" fill="#070B10" stroke="#3E4C5D" stroke-width="0.6"/>'
                    + glow(line_d((7.2 + i * 9, 10), (10.8 + i * 9, 10)), 0.8) for i in range(4))
    g.add(f'<g transform="{iso.left(D)}">{ports}</g>')
    return g.svg(100, 74, "Load balancer")


def _host(g, X0=35, Y0=48, L=50, D=20, H=8):
    """A 1U appliance that projects a hologram; returns the top centre (x, y)."""
    iso = Iso(X0, Y0)
    box(g, iso, L, D, H)
    front = (f'<rect x="5" y="{f(H * 0.3)}" width="18" height="{f(H * 0.4)}" rx="0.8" fill="#070B10" stroke="#3E4C5D" stroke-width="0.6"/>'
             f'<rect x="25" y="{f(H * 0.3)}" width="18" height="{f(H * 0.4)}" rx="0.8" fill="#070B10" stroke="#3E4C5D" stroke-width="0.6"/>'
             + glow(line_d((46, H * 0.5), (L - 5, H * 0.5)), 0.9))
    g.add(f'<g transform="{iso.left(D)}">{front}</g>')
    emitter = f'<ellipse cx="{f(L / 2)}" cy="{f(D / 2)}" rx="7" ry="7" fill="{g.halo}" fill-opacity="0.35" stroke="{ICE}" stroke-width="0.8"/>'
    top_glyph(g, iso, H, emitter)
    return iso.P(L / 2, D / 2, H)


def _projected(name, title, glyph, gy=21, tag=None, size=(100, 88), halo=CYAN, s=1.3):
    g = G(name, halo=halo)
    g.ground(50, 69, 42, 14)
    tx, ty = _host(g)
    beams(g, tx, ty, gy + 15, 6, 16)
    g.add(glyph(tx, gy, s, halo) if callable(glyph) else glyph)
    if tag:
        holo_tag(g, *tag)
    return g.svg(*size, title)


def gc_wlc():
    return _projected("wlc", "Wireless LAN controller", lambda x, y, s, h: hg_wifi(x, y + 9, 1.3, h))


def gc_dns():
    return _projected("dns", "DNS server", lambda x, y, s, h: holo_panel_text(x, y, "DNS", 14, h))


def gc_dhcp():
    return _projected("dhcp", "DHCP server", lambda x, y, s, h: holo_panel_text(x, y, "DHCP", 12, h))


def holo_panel_text(cx, cy, text, cap, halo=CYAN):
    d, width = MI.text_path(text, cap)
    w, h = width + 12, cap + 11
    d2 = MI.shift(d, cx - width / 2, cy - cap / 2)
    return (f'<rect x="{f(cx - w / 2)}" y="{f(cy - h / 2)}" width="{f(w)}" height="{f(h)}" rx="4" fill="{halo}" fill-opacity="0.14" '
            f'stroke="{HOLO_EDGE}" stroke-width="1" stroke-opacity="0.9"/>' + hglow(d2, cap * 0.2, halo))


def gc_aaa():
    return _projected("aaa", "AAA / RADIUS / TACACS+", hg_key)


def gc_siem():
    return _projected("siem", "SIEM", hg_shield)


def gc_log_collector():
    return _projected("log-collector", "Log collector", hg_doc)


def gc_generic():
    return _projected("generic", "Generic device", hg_nodes)


def gc_vpn_gateway():
    g = G("vpn-gateway")
    g.ground(50, 70, 44, 16)
    rx, ry = puck(g, 50, 56, 24, 10)
    g.add(f'<ellipse cx="50" cy="56" rx="9" ry="4.5" fill="{CYAN}" fill-opacity="0.35" stroke="{ICE}" stroke-width="0.8"/>')
    beams(g, 50, 56, 36, 7, 15)
    g.add(hg_lock(50, 22, 1.4))
    return g.svg(100, 86, "VPN gateway")


def gc_ap():
    g = G("ap")
    g.ground(50, 70, 40, 13)
    rx, ry = puck(g, 50, 60, 20, 6, top="#1A2B3C")
    g.add(glow(f"M{50 - 10},60 a10,5 0 1 0 20,0 a10,5 0 1 0 -20,0", 1.2))
    beams(g, 50, 58, 38, 6, 14)
    g.add(hg_wifi(50, 40, 1.45))
    return g.svg(100, 82, "Wireless access point")


def _tower_server(g, X0, Y0, L=26, D=18, H=44, glass=False):
    iso = Iso(X0, Y0)
    if glass:
        P = iso.P
        lf = poly_d(P(0, D), P(L, D), P(L, D, H), P(0, D, H))
        rf = poly_d(P(L, 0), P(L, D), P(L, D, H), P(L, 0, H))
        tf = poly_d(P(0, 0, H), P(L, 0, H), P(L, D, H), P(0, D, H))
        for d_ in (lf, rf, tf):
            g.add(path(d_, fill=g.u("vg"), stroke="none"))
            g.add(hglow(d_, 1.0, dash="3 2.2"))
    else:
        box(g, iso, L, D, H)
    bays = []
    for i, h in enumerate((35, 27, 19, 11)):
        if not glass:
            bays.append(f'<rect x="3" y="{h - 2.6}" width="{L - 6}" height="5.2" rx="0.8" fill="#070B10" stroke="#3E4C5D" stroke-width="0.6"/>')
        bays.append((hglow if glass else glow)(line_d((5, h), (L - 10, h)), 1.1))
        bays.append((hdot if glass else glow_dot)(L - 6, h, 0.9))
    g.add(f'<g transform="{iso.left(D)}">{"".join(bays)}</g>')
    if not glass:
        vents = "".join(stroke(line_d((3, hh), (D - 3, hh)), "#0B0F14", 1.1, 0.8) for hh in (36, 33, 30))
        g.add(f'<g transform="{iso.right(L)}">{vents}</g>')
    return iso


def gc_server():
    g = G("server")
    g.ground(41, 70, 28, 10)
    _tower_server(g, 37, 51)
    return g.svg(80, 82, "Server")


def gc_vm():
    g = G("vm")
    g.ground(41, 70, 28, 10)
    _tower_server(g, 37, 51, glass=True)
    return g.svg(80, 82, "Virtual machine")


def gc_container():
    g = G("container")
    X0, Y0, L, D, H = 38, 30, 46, 22, 22
    g.ground(50, 60, 44, 15)
    iso = Iso(X0, Y0)
    box(g, iso, L, D, H)
    ribs = "".join(stroke(line_d((u, 2.5), (u, H - 2.5)), "#0B0F14", 1.4, 0.7) for u in range(6, L - 2, 5))
    ribs += glow(line_d((2.5, H - 2.5), (L - 2.5, H - 2.5)), 0.9) + glow(line_d((2.5, 2.5), (L - 2.5, 2.5)), 0.9, ICE, CYAN, 0.7)
    g.add(f'<g transform="{iso.left(D)}">{ribs}</g>')
    doors = (stroke(line_d((D / 2, 2.5), (D / 2, H - 2.5)), "#0B0F14", 1.2, 0.8)
             + glow(line_d((D / 2 - 3, H * 0.35), (D / 2 - 3, H * 0.65)), 0.9) + glow(line_d((D / 2 + 3, H * 0.35), (D / 2 + 3, H * 0.65)), 0.9))
    g.add(f'<g transform="{iso.right(L)}">{doors}</g>')
    return g.svg(100, 74, "Container")


def gc_storage():
    g = G("storage")
    X0, Y0, L, D, H = 41, 36, 44, 26, 8
    g.ground(50, 66, 46, 16)
    iso = Iso(X0, Y0)
    for k, hb in enumerate((0, 11, 22)):
        box(g, iso, L, D, H, hb=hb, top=g.u("gl") if k == 2 else g.u("s2"))
        strip = (glow(line_d((4, H / 2), (L - 14, H / 2)), 1.0)
                 + "".join(glow_dot(L - 10 + j * 3.2, H / 2, 0.75) for j in range(3)))
        g.add(f'<g transform="{iso.left(D, hb)}">{strip}</g>')
    return g.svg(100, 78, "Storage")


def gc_database():
    g = G("database")
    g.ground(50, 70, 44, 16)
    for k, cy in enumerate((50, 39, 28)):
        puck(g, 50, cy, 24, 8, top=g.u("gl") if k == 2 else g.u("s2"), ring=True, rim_top=k == 2)
    g.add(stroke("M30,24 A28,14 0 0 1 56,15", "#FFFFFF", 1, 0.4))
    return g.svg(100, 80, "Database")


def gc_pc():
    g = G("pc")
    g.ground(50, 70, 40, 12)
    base = Iso(46, 50)
    box(g, base, 26, 16, 2.5, top=g.u("s2"))
    neck = Iso(*base.P(10, 6, 2.5))
    box(g, neck, 6, 4, 13, top=g.u("s2"))
    L, D, H = 46, 4, 30
    tx, ty = neck.P(3, 2, 13)
    scr = Iso(tx - (L / 2 - D / 2), ty - (L / 2 + D / 2) / 2 + 6)
    box(g, scr, L, D, H, hb=0, left="#0B1A2B", top=g.u("s2"))
    screen = (f'<rect x="2.5" y="2.5" width="{L - 5}" height="{H - 5}" rx="1" fill="{g.u("gl")}" stroke="#7DD3FC" stroke-width="0.6"/>'
              + glow(line_d((7, 20), (24, 20)), 1.1) + glow(line_d((7, 15), (32, 15)), 1.1, ICE, CYAN, 0.8)
              + glow(line_d((7, 10), (18, 10)), 1.1, ICE, CYAN, 0.8))
    g.add(f'<g transform="{scr.left(D)}">{screen}</g>')
    return g.svg(100, 80, "Workstation")


def gc_phone():
    g = G("phone")
    g.ground(29, 60, 17, 6)
    iso = Iso(20, 46)
    L, D, H = 22, 3, 42
    box(g, iso, L, D, H, left="#0B1A2B", top=g.u("s2"))
    scr = (f'<rect x="2" y="5" width="{L - 4}" height="{H - 11}" rx="1" fill="{g.u("gl")}" stroke="#7DD3FC" stroke-width="0.6"/>'
           + glow(line_d((6, 2.5), (L - 6, 2.5)), 0.9) + glow(line_d((5, 27), (14, 27)), 1.0, ICE, CYAN, 0.8)
           + glow(line_d((5, 22), (11, 22)), 1.0, ICE, CYAN, 0.8))
    g.add(f'<g transform="{iso.left(D)}">{scr}</g>')
    return g.svg(52, 66, "Mobile phone / UE")


def gc_phone_ip():
    g = G("phone-ip")
    g.ground(48, 54, 42, 14)
    iso = Iso(43, 30)
    L, D = 38, 28
    box(g, iso, L, D, 9)
    box(g, iso, L, 8, 5, hb=9, top=g.u("s2"))
    keys = "".join(glow_dot(u, v, 1.3) for u in (12, 19, 26) for v in (13, 18.5, 24))
    top_glyph(g, iso, 9, keys + glow(line_d((31, 12), (34, 12)), 0.9))
    return g.svg(100, 70, "IP desk phone")


def gc_iot():
    g = G("iot")
    g.ground(50, 68, 36, 12)
    iso = Iso(50, 47)
    L = D = 26
    box(g, iso, L, D, 5, top=g.u("s2"))
    pins = "".join(glow(line_d((u, 1.2), (u, 3.8)), 0.8) for u in (5, 10, 15, 20))
    g.add(f'<g transform="{iso.left(D)}">{pins}</g><g transform="{iso.right(L)}">{pins}</g>')
    core = f'<rect x="7" y="7" width="12" height="12" rx="1.5" fill="{g.u("gl")}" stroke="#7DD3FC" stroke-width="0.7"/>'
    top_glyph(g, iso, 5, core)
    tx, ty = iso.P(13, 13, 5)
    beams(g, tx, ty, 32, 4, 9)
    g.add(hg_wifi(tx, 33, 1.2))
    return g.svg(100, 80, "IoT device")


def _lattice(g, X0=50, Y0=62, S=18, top=(6, 12), Ht=46, tag=None):
    iso = Iso(X0, Y0)
    P = iso.P
    a, b = top
    legs = [((0, S), (a, b)), ((S, S), (b, b)), ((S, 0), (b, a))]
    for (u0, v0), (u1, v1) in legs:
        g.add(stroke(line_d(P(u0, v0, 0), P(u1, v1, Ht)), "#8FA1B5", 2.2))
    g.add(stroke(line_d(P(0, 0, 0), P(a, a, Ht)), "#5B6B7D", 1.4, 0.6))

    def at(c0, c1, t):
        return (c0[0] + (c1[0] - c0[0]) * t, c0[1] + (c1[1] - c0[1]) * t)
    levels = [0, 0.3, 0.55, 0.78, 1.0]
    for face in (((0, S), (S, S)), ((S, S), (S, 0))):
        (p0, q0) = face
        tp0 = (a, b) if p0 == (0, S) else (b, b)
        tq0 = (b, b) if q0 == (S, S) else (b, a)
        for t0, t1 in zip(levels, levels[1:]):
            L0 = at(p0, tp0, t0); R0 = at(q0, tq0, t0)
            L1 = at(p0, tp0, t1); R1 = at(q0, tq0, t1)
            g.add(stroke(line_d(P(*L0, Ht * t0), P(*R1, Ht * t1)), "#6B7C90", 1.1, 0.9),
                  stroke(line_d(P(*R0, Ht * t0), P(*L1, Ht * t1)), "#6B7C90", 1.1, 0.9))
            g.add(stroke(line_d(P(*L1, Ht * t1), P(*R1, Ht * t1)), "#8FA1B5", 1.2))
    mx, my = P(9, 9, Ht)
    g.add(stroke(line_d((mx, my), (mx, my - 9)), "#8FA1B5", 2))
    for dx in (-7, 7):
        g.add(f'<rect x="{f(mx + dx - 2.2)}" y="{f(my - 11)}" width="4.4" height="10" rx="1.2" fill="#0B1A2B" stroke="{ICE}" stroke-width="0.6"/>',
              glow(line_d((mx + dx, my - 9), (mx + dx, my - 3)), 1.0))
    for r in (13, 19):
        g.add(hglow(arc_d(mx, my - 6, r, -38, 38), 1.4), hglow(arc_d(mx, my - 6, r, 142, 218), 1.4))
    if tag:
        holo_tag(g, 69, 50, tag, 8)


def gc_tower():
    g = G("tower")
    g.ground(50, 75, 30, 9)
    _lattice(g)
    return g.svg(100, 84, "Radio tower")


def gc_enodeb():
    g = G("enodeb")
    g.ground(50, 75, 30, 9)
    _lattice(g, tag="4G")
    return g.svg(100, 84, "eNodeB (4G cell site)")


def gc_gnodeb():
    g = G("gnodeb")
    g.ground(50, 75, 30, 9)
    _lattice(g, tag="5G")
    return g.svg(100, 84, "gNodeB (5G cell site)")


def _dish(g, cx, cy, rot=0):
    out = (f'<g transform="rotate({rot} {cx} {cy})">'
           f'<ellipse cx="{cx - 2}" cy="{cy}" rx="12" ry="22" fill="{g.u("side")}" stroke="#0B0F14" stroke-width="0.8"/>'
           f'<ellipse cx="{cx}" cy="{cy}" rx="11" ry="21" fill="{g.u("s2")}" stroke="#9FB3C8" stroke-width="0.8"/>'
           f'<ellipse cx="{cx + 1.5}" cy="{cy}" rx="7" ry="15" fill="{g.u("gl")}" stroke="#7DD3FC" stroke-width="0.6"/>'
           + hglow(line_d((cx + 2, cy), (cx + 20, cy)), 1.4) + hdot(cx + 22, cy, 2.3) + "</g>")
    g.add(out)


def gc_microwave():
    g = G("microwave")
    g.ground(36, 66, 26, 7)
    g.add(stroke(line_d((30, 46), (26, 64)), "#8FA1B5", 2.6), stroke(line_d((17, 65), (38, 65)), "#8FA1B5", 2.6))
    _dish(g, 30, 34)
    g.add(hglow(arc_d(52, 34, 8, -40, 40), 1.4), hglow(arc_d(52, 34, 13.5, -40, 40), 1.4))
    return g.svg(80, 72, "Microwave radio")


def gc_vsat():
    g = G("vsat")
    g.ground(36, 66, 28, 7)
    g.add(stroke(line_d((34, 46), (31, 63)), "#8FA1B5", 2.6), stroke(line_d((19, 64), (44, 64)), "#8FA1B5", 2.6))
    _dish(g, 32, 36, rot=-40)
    g.add(hglow(arc_d(50, 18, 8, -85, -5), 1.4), hglow(arc_d(50, 18, 13.5, -85, -5), 1.4))
    return g.svg(80, 72, "VSAT terminal")


def gc_satellite():
    g = G("satellite")
    g.add(f'<g transform="rotate(-25 40 36)">')
    g.add(f'<rect x="33" y="25" width="14" height="22" rx="2.5" fill="{g.u("side")}" stroke="#0B0F14" stroke-width="0.8"/>',
          glow(line_d((36, 31), (44, 31)), 0.9))
    for x0 in (8, 51):
        g.add(f'<rect x="{x0}" y="29" width="21" height="14" rx="1.5" fill="{g.u("gl")}" stroke="#9FB3C8" stroke-width="0.8"/>',
              stroke(line_d((x0 + 7, 29), (x0 + 7, 43)) + " " + line_d((x0 + 14, 29), (x0 + 14, 43)) + " " + line_d((x0, 36), (x0 + 21, 36)),
                     CYAN, 0.8, 0.8))
    g.add(stroke(line_d((29, 36), (33, 36)) + " " + line_d((47, 36), (51, 36)), "#8FA1B5", 1.8),
          stroke(line_d((40, 47), (40, 52)), "#8FA1B5", 1.8), hglow("M34.5,52 Q40,57.5 45.5,52", 1.3))
    g.add("</g>")
    return g.svg(80, 72, "Satellite")


def _glass_cloud(g):
    g.add(path(MI.CLOUD, fill=g.u("gl"), stroke="none"),
          path(MI.CLOUD, fill="none", stroke="#FFFFFF", stroke_width="0.8", stroke_opacity="0.25", transform="translate(0,-1.5)"),
          glow(MI.CLOUD, 1.7))


def gc_cloud():
    g = G("cloud")
    _glass_cloud(g)
    return g.svg(160, 96, "Cloud")


def gc_isp():
    g = G("isp")
    _glass_cloud(g)
    g.add(glow_text("ISP", 80, 55, 22))
    return g.svg(160, 96, "Service provider")


def gc_internet():
    g = G("internet")
    g.defs += rad(g.p + "sph", [(0, "#3A8FD0", 1), (0.55, "#14476F", 1), (1, "#0A1F35", 1)], 0.38, 0.32, 0.75)
    g.defs += ('<clipPath id="' + g.p + 'm"><rect x="0" y="0" width="100" height="36"/>'
               '<rect x="0" y="64" width="100" height="36"/></clipPath>')
    g.add(f'<circle cx="50" cy="50" r="44" fill="{g.u("sph")}"/>', glow("M50,6 A44,44 0 1 1 49.99,6", 1.4))
    mer = ('<path d="M50,6 A19,44 0 1 1 49.99,6"/><path d="M50,6 L50,94"/>'
           '<path d="M14,24 Q50,40 86,24"/><path d="M14,76 Q50,60 86,76"/>')
    g.add(f'<g clip-path="{g.u("m")}" fill="none" stroke-linecap="round">'
          f'<g stroke="{CYAN}" stroke-width="5" stroke-opacity="0.18">{mer}</g>'
          f'<g stroke="{ICE}" stroke-width="1.6" stroke-opacity="0.85">{mer}</g></g>')
    g.add(f'<rect x="5" y="36" width="90" height="28" rx="14" fill="#06121F" fill-opacity="0.9"/>', glow("M19,36 L81,36 A14,14 0 0 1 81,64 L19,64 A14,14 0 0 1 19,36 Z", 1.3))
    g.add(glow("M23.0,43.5 L26.8,56.5 L30.5,47.1 L34.2,56.5 L38.0,43.5 M42.0,43.5 L45.8,56.5 L49.5,47.1 L53.2,56.5 "
               "L57.0,43.5 M61.0,43.5 L64.8,56.5 L68.5,47.1 L72.2,56.5 L76.0,43.5", 2.2))
    g.add(stroke("M18,30 A36,36 0 0 1 40,12", "#FFFFFF", 1.4, 0.35))
    return g.svg(100, 100, "Internet")


def gc_user():
    g = G("user")
    g.ground(50, 80, 30, 8)
    puck(g, 50, 72, 14, 5, top="#1A2B3C")
    g.add(f'<ellipse cx="50" cy="72" rx="9" ry="4.5" fill="{CYAN}" fill-opacity="0.35" stroke="{ICE}" stroke-width="0.8"/>')
    beams(g, 50, 72, 30, 9, 20)
    head = "M38.5,22 a11.5,11.5 0 1 0 23,0 a11.5,11.5 0 1 0 -23,0"
    body = "M27,64 Q27,38 50,38 Q73,38 73,64 Z"
    g.add(path(head, fill=CYAN, fill_opacity="0.2"), hglow(head, 1.6), path(body, fill=CYAN, fill_opacity="0.2"), hglow(body, 1.6))
    for y in (46, 52, 58):
        g.add(stroke(line_d((31, y), (69, y)), CYAN, 0.6, 0.35))
    return g.svg(100, 92, "User")


GLASS_DRAWINGS = {
    "router": gc_router, "switch-l2": gc_switch_l2, "switch-l3": gc_switch_l3, "fex": gc_fex,
    "firewall": gc_firewall, "load-balancer": gc_load_balancer, "vpn-gateway": gc_vpn_gateway,
    "wlc": gc_wlc, "ap": gc_ap, "server": gc_server, "vm": gc_vm, "container": gc_container,
    "storage": gc_storage, "database": gc_database, "cloud": gc_cloud, "internet": gc_internet,
    "isp": gc_isp, "dns": gc_dns, "dhcp": gc_dhcp, "aaa": gc_aaa, "siem": gc_siem,
    "log-collector": gc_log_collector, "user": gc_user, "pc": gc_pc, "phone": gc_phone,
    "phone-ip": gc_phone_ip, "iot": gc_iot, "tower": gc_tower, "enodeb": gc_enodeb,
    "gnodeb": gc_gnodeb, "microwave": gc_microwave, "vsat": gc_vsat, "satellite": gc_satellite,
    "generic": gc_generic,
}


# ================================================================== Neon HUD
BODY = [(0, "#12223A", 1), (1, "#070D18", 1)]
NEON_CORE = "#CFFAFE"
NO_CORNERS = {"cloud", "internet", "isp", "user", "tower", "enodeb", "gnodeb", "microwave", "vsat", "satellite"}


def hud_corners(x0, y0, x1, y1, n=7, color=CYAN2, w=1.3):
    d = (f"M{f(x0)},{f(y0 + n)} L{f(x0)},{f(y0)} L{f(x0 + n)},{f(y0)} M{f(x1 - n)},{f(y0)} L{f(x1)},{f(y0)} L{f(x1)},{f(y0 + n)} "
         f"M{f(x1)},{f(y1 - n)} L{f(x1)},{f(y1)} L{f(x1 - n)},{f(y1)} M{f(x0 + n)},{f(y1)} L{f(x0)},{f(y1)} L{f(x0)},{f(y1 - n)}")
    return stroke(d, color, w, 0.75, cap="square")


class NeonPen(MI.Pen):
    """Repaints a Netcasso drawing: dark bodies with neon outlines, glyphs as light."""
    GLOW = {"glyph", "ink", "badge-text", "badge-solid-text", "glyph-solid"}
    FILLGLOW = {"glyph-fill", "ink-fill", "hole"}
    BODY = {"body", "body-hl", "badge-solid", "disc-white", "badge", "soft", "soft-dash", "screen"}

    def __init__(self, halo=CYAN2, core=NEON_CORE, k=1.0):
        super().__init__("colour")
        self.halo, self.core, self.k = halo, core, k

    def add(self, tag, role, w=None, **a):
        attrs = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in a.items() if k != "stroke_linejoin")

        def el(paint):
            return f"<{tag} {attrs} {paint}/>"
        h, c = self.halo, self.core
        if role in ("ink", "ink-fill"):           # light over the background: dark edge + bright core
            if role == "ink":
                ww = (w or 3) * 0.85
                for width, op, col in ((ww * 3.0, 0.12, h), (ww * 1.45, 0.95, "#0E7490"), (ww * 0.7, 1, "#A5F3FC")):
                    self.out.append(el(f'fill="none" stroke="{col}" stroke-width="{f(width)}" stroke-opacity="{op}" '
                                       f'stroke-linecap="round" stroke-linejoin="round"'))
            else:
                self.out.append(el(f'fill="#A5F3FC" stroke="#0E7490" stroke-width="1.1" stroke-linejoin="round"'))
            return
        if role in self.GLOW:
            ww = w or (2 if role == "glyph-solid" else 3)
            ww = ww * 0.8
            for width, op, col in ((ww * 3.2, 0.13, h), (ww * 2.0, 0.32, h), (ww, 1, c)):
                self.out.append(el(f'fill="none" stroke="{col}" stroke-width="{f(width)}" stroke-opacity="{op}" '
                                   f'stroke-linecap="round" stroke-linejoin="round"'))
        elif role in self.FILLGLOW:
            self.out.append(el(f'fill="{h}" stroke="{h}" stroke-width="2.6" stroke-opacity="0.18" fill-opacity="0.18" stroke-linejoin="round"'))
            self.out.append(el(f'fill="{c}" stroke="{c}" stroke-width="0.5" stroke-linejoin="round"'))
        elif role in self.BODY:
            dash = ' stroke-dasharray="6 4"' if role == "soft-dash" else ""
            fill = {"screen": 'fill="#0E2A44"', "badge": 'fill="#0A1322"',
                    "soft-dash": 'fill="#0A1322" fill-opacity="0.6"'}.get(role, 'fill="url(#nb)"')
            self.out.append(el(fill))
            if role == "screen":
                self.out.append(el(f'fill="none" stroke="{h}" stroke-width="0.8" stroke-opacity="0.7"'))
                return
            core_w = (1.2 if role in ("badge", "badge-solid") else 1.5) * self.k
            for width, op, col in ((core_w * 3.2, 0.13, h), (core_w * 2.0, 0.3, h), (core_w, 1, c)):
                self.out.append(el(f'fill="none" stroke="{col}" stroke-width="{f(width)}" stroke-opacity="{op}" '
                                   f'stroke-linejoin="round"{dash}'))
        else:
            super().add(tag, role, w, **a)


def neon_from_netcasso(name):
    fn, _, title = MI.DRAWINGS[name]
    w, h = fn(NeonPen())                                     # first pass: the drawing's size
    k = min(2.0, max(1.0, (w * h) ** 0.5 / 64))
    p = NeonPen(k=k)
    fn(p)
    if name in NO_CORNERS:
        return svg(w, h, "".join(p.out), lin("nb", BODY), title)
    pad = round(min(w, h) * 0.12)
    W, H = w + 2 * pad, h + 2 * pad
    body = (f'<g transform="translate({pad},{pad})">' + "".join(p.out) + "</g>"
            + hud_corners(2, 2, W - 2, H - 2, n=min(W, H) * 0.09, w=min(W, H) / 80 * 1.3))
    return svg(W, H, body, lin("nb", BODY), title)


def nh_router():
    b = [hud_corners(5, 5, 75, 75)]
    b.append('<circle cx="40" cy="40" r="27" fill="url(#nb)" fill-opacity="0.95"/>')
    b.append(glow("M40,13 A27,27 0 1 1 39.99,13", 1.6, NEON_CORE, CYAN2))
    b.append(f'<circle cx="40" cy="40" r="21" fill="none" stroke="{CYAN2}" stroke-width="0.9" stroke-opacity="0.55" stroke-dasharray="2.2 3.2"/>')
    for a in (45, 135, 225, 315):
        ca, sa = math.cos(math.radians(a)), math.sin(math.radians(a))
        b.append(stroke(line_d((40 + 27 * ca, 40 + 27 * sa), (40 + 31 * ca, 40 + 31 * sa)), CYAN2, 1.2, 0.8))
    for (x1, y1, x2, y2) in [(40, 34.5, 40, 20), (45.5, 40, 60, 40), (40, 45.5, 40, 60), (34.5, 40, 20, 40)]:
        b.append(glow_arrow(x1, y1, x2, y2, w=2.5, hl=6.2, hw=4.6, core="#ECFEFF", halo=CYAN2))
    return svg(80, 80, "".join(b), lin("nb", BODY), "Router")


def _nh_switch(title, badge=None, small=False):
    b = []
    if small:
        x0, y0, w, h = 16, 25, 64, 26
        b.append(hud_corners(10, 19, 86, 57))
    else:
        x0, y0, w, h = 10, 21, 76, 34
        b.append(hud_corners(4, 15, 92, 61))
    r = 6 if small else 7
    rect = (f"M{x0 + r},{y0} L{x0 + w - r},{y0} Q{x0 + w},{y0} {x0 + w},{y0 + r} L{x0 + w},{y0 + h - r} "
            f"Q{x0 + w},{y0 + h} {x0 + w - r},{y0 + h} L{x0 + r},{y0 + h} Q{x0},{y0 + h} {x0},{y0 + h - r} "
            f"L{x0},{y0 + r} Q{x0},{y0} {x0 + r},{y0} Z")
    b.append(path(rect, fill="url(#nb)", fill_opacity="0.95"))
    b.append(glow(rect, 1.3 if small else 1.6, NEON_CORE, CYAN2))
    right = x0 + w - (30 if badge else 12)
    ya, yb = y0 + h * 0.31, y0 + h * 0.66
    b.append(glow_arrow(x0 + 12, ya, right, ya, w=2.3, hl=6.2, hw=4.4, core="#ECFEFF", halo=CYAN2))
    b.append(glow_arrow(right + 2, yb, x0 + 14, yb, w=2.3, hl=6.2, hw=4.4, core="#ECFEFF", halo=CYAN2))
    if not small:
        b.append("".join(stroke(line_d((x, y0 + h - 5), (x, y0 + h - 2.5)), CYAN2, 1.3, 0.7) for x in range(x0 + 12, x0 + w - 8, 7)))
    if badge:
        cx, cy = x0 + w - 15, y0 + h / 2 - 1
        b.append(f'<circle cx="{cx}" cy="{cy}" r="10.5" fill="#0A1322"/>' + glow(f"M{cx - 10.5},{cy} a10.5,10.5 0 1 0 21,0 a10.5,10.5 0 1 0 -21,0", 1.2, NEON_CORE, CYAN2))
        b.append(glow_text(badge, cx, cy, 8.5, "#ECFEFF", CYAN2, 1.7))
    return svg(96, 76, "".join(b), lin("nb", BODY), title)


def nh_firewall():
    c = FIRE
    shield = "M40,9 L64,18 L64,38 Q64,58 40,71 Q16,58 16,38 L16,18 Z"
    b = [hud_corners(5, 5, 75, 75, color=c["halo"])]
    b.append(path(shield, fill="url(#nf)", fill_opacity="0.95"))
    rows = [22, 33, 44, 55]
    gl = [stroke(line_d((14, y), (66, y)), c["edge"], 1.1, 0.8) for y in rows]
    tops = [9] + rows
    for i, (y0, y1) in enumerate(zip(tops, rows + [72])):
        for x in ((32, 48) if i % 2 == 0 else (24, 40, 56)):
            gl.append(stroke(line_d((x, y0), (x, y1)), c["edge"], 1.1, 0.8))
    b.append('<g clip-path="url(#nc)">' + "".join(gl) + stroke(line_d((14, 38.5), (66, 38.5)), c["core"], 1.4, 0.95)
             + stroke(line_d((14, 38.5), (66, 38.5)), c["halo"], 4.2, 0.28) + "</g>")
    b.append(glow(shield, 1.7, c["core"], c["halo"]))
    defs = lin("nf", c["body"]) + f'<clipPath id="nc"><path d="{shield}"/></clipPath>'
    return svg(80, 80, "".join(b), defs, "Firewall")


NEON_SPECIAL = {
    "router": nh_router,
    "switch-l2": lambda: _nh_switch("Layer 2 switch"),
    "switch-l3": lambda: _nh_switch("Layer 3 switch", badge="L3"),
    "fex": lambda: _nh_switch("Fabric extender", small=True),
    "firewall": nh_firewall,
}


def neon(name):
    return NEON_SPECIAL[name]() if name in NEON_SPECIAL else neon_from_netcasso(name)


# ================================================================== output
SETS = {
    "netcasso-glass": ("Glass Core", lambda n: GLASS_DRAWINGS[n]()),
    "netcasso-neon": ("Neon HUD", neon),
}
CC0 = """Netcasso futuristic icons (assets/icons/netcasso-glass, assets/icons/netcasso-neon)

Original drawings made for Netcasso, generated by tools/make_futuristic.py.

To the extent possible under law, the author has waived all copyright and related or
neighboring rights to these icons (Creative Commons CC0 1.0 Universal:
https://creativecommons.org/publicdomain/zero/1.0/). Use, change and redistribute them for
any purpose; diagrams that contain them carry no licence obligations and need no credit.
"""


def write_sets():
    entries = []
    for s, (_, draw) in SETS.items():
        d = ICONS / s
        d.mkdir(parents=True, exist_ok=True)
        for old in d.glob("*.svg"):
            old.unlink()
        (d / "LICENSE").write_text(CC0, encoding="utf-8", newline="\n")
        for name, (_, types, title) in MI.DRAWINGS.items():
            (d / f"{name}.svg").write_text(draw(name), encoding="utf-8", newline="\n")
            entries.append({"id": f"{s}/{name}", "file": f"{s}/{name}.svg", "types": types,
                            "source": "Netcasso (original drawing, tools/make_futuristic.py)",
                            "license": "CC0-1.0", "attribution": "", "alterable": False, "dark_ok": True})
    mp = ICONS / "manifest.json"
    m = json.loads(mp.read_text(encoding="utf-8"))
    keep = [i for i in m["icons"] if i["id"].split("/")[0] not in SETS]
    pos = next((k for k, i in enumerate(keep) if not i["id"].startswith(("netcasso/", "netcasso-mono/"))), len(keep))
    m["icons"] = keep[:pos] + entries + keep[pos:]
    pref = m.setdefault("preferred", {}).setdefault("internet", {})
    if isinstance(pref, dict):
        for s in SETS:
            pref[s] = f"{s}/internet"
    mp.write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"OK   {len(entries)} icons in {', '.join(SETS)}; manifest updated")


def sheet(path_):
    names = list(MI.DRAWINGS)
    cols, cell, pad = 9, 120, 24
    rows = math.ceil(len(names) / cols)
    panels = [(s, bg, ink) for s in SETS for bg, ink in (("#FFFFFF", "#1F2933"), ("#111827", "#E4E7EB"))]
    ph = rows * cell + 40
    W, H = cols * cell + 2 * pad, len(panels) * (ph + pad) + pad
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
           f'font-family="Segoe UI, Arial, sans-serif">', f'<rect width="{W}" height="{H}" fill="#E5E7EB"/>']
    for k, (s, bg, ink) in enumerate(panels):
        y0 = pad + k * (ph + pad)
        out.append(f'<rect x="{pad}" y="{y0}" width="{cols * cell}" height="{ph}" rx="8" fill="{bg}"/>')
        out.append(f'<text x="{pad + 12}" y="{y0 + 24}" font-size="15" font-weight="700" fill="{ink}">{s}</text>')
        for i, n in enumerate(names):
            sv = SETS[s][1](n)
            w, h = (float(v) for v in sv.split('viewBox="0 0 ')[1].split('"')[0].split())
            a = w / h
            S = 72
            iw, ih = S * a ** 0.5, S / a ** 0.5
            if iw > 1.7 * S:
                iw, ih = 1.7 * S, 1.7 * S / a
            cx = pad + (i % cols) * cell + cell / 2
            cy = y0 + 40 + (i // cols) * cell + 48
            uri = "data:image/svg+xml;base64," + base64.b64encode(sv.encode()).decode()
            out.append(f'<image x="{cx - iw / 2:.1f}" y="{cy - ih / 2:.1f}" width="{iw:.1f}" height="{ih:.1f}" href="{uri}"/>')
            out.append(f'<text x="{cx:.1f}" y="{cy + 56:.1f}" font-size="12" text-anchor="middle" fill="{ink}">{n}</text>')
    out.append("</svg>")
    Path(path_).write_text("\n".join(out), encoding="utf-8", newline="\n")
    print(f"OK   sheet {path_}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sheet")
    ap.add_argument("--no-write", action="store_true")
    a = ap.parse_args()
    if not a.no_write:
        write_sets()
    if a.sheet:
        sheet(a.sheet)
