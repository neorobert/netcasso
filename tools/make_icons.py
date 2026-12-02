#!/usr/bin/env python3
"""Draw the Netcasso icon sets (original artwork, CC0) from code.

  python3 tools/make_icons.py                 # write src/netcasso/data/icons/netcasso{,-mono}/ + manifest entries
  python3 tools/make_icons.py --sheet out.svg # also write a contact sheet (light and dark)

One drawing per node type the skill knows, except the 3GPP functions (amf, smf, upf, mme, sgw,
pgw, du, cu, rru, bbu), which stay labelled boxes by convention. Each drawing is written twice:
  netcasso/       blue tiles with white glyphs (the default set; works on light and dark themes)
  netcasso-mono/  line art in currentColor (alterable: follows the theme ink; good for print)
Badge text uses a small built-in stroke font, so icons never depend on installed fonts.
Change the palette below and re-run to restyle the whole set.
"""
import argparse
import base64
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent           # the repo
ICONS = ROOT / "src" / "netcasso" / "data" / "icons"

# ------------------------------------------------------------------ palette (colour set)
TOP, BOTTOM, EDGE = "#2E86C6", "#17619A", "#0F4A73"   # body gradient and outline
LIGHT, INK, HL = "#EAF3FB", "#1F78B4", "#4A9AD4"     # light fill, blue line art, highlight
WHITE = "#FFFFFF"
MONO_GLYPH = 0.85                                     # mono glyph strokes are a bit lighter

ROLES = {
    "colour": {
        "body": f'fill="url(#b)" stroke="{EDGE}" stroke-width="1.6" stroke-linejoin="round"',
        "body-hl": f'fill="{HL}" stroke="{EDGE}" stroke-width="1.6"',
        "soft": f'fill="{LIGHT}" stroke="{INK}" stroke-width="{{w}}" stroke-linejoin="round"',
        "soft-dash": f'fill="{LIGHT}" stroke="{INK}" stroke-width="{{w}}" stroke-dasharray="6 4" stroke-linejoin="round"',
        "screen": f'fill="{LIGHT}"',
        "disc-white": f'fill="{WHITE}" stroke="{INK}" stroke-width="{{w}}"',
        "glyph": f'fill="none" stroke="{WHITE}" stroke-width="{{w}}" stroke-linecap="round" stroke-linejoin="round"',
        "glyph-fill": f'fill="{WHITE}"',
        "glyph-solid": f'fill="{WHITE}"',
        "hole": f'fill="{BOTTOM}"',
        "ink": f'fill="none" stroke="{INK}" stroke-width="{{w}}" stroke-linecap="round" stroke-linejoin="round"',
        "ink-fill": f'fill="{INK}"',
        "badge": f'fill="{WHITE}"',
        "badge-text": f'fill="none" stroke="{BOTTOM}" stroke-width="{{w}}" stroke-linecap="round" stroke-linejoin="round"',
        "badge-solid": f'fill="url(#b)" stroke="{EDGE}" stroke-width="1.4"',
        "badge-solid-text": f'fill="none" stroke="{WHITE}" stroke-width="{{w}}" stroke-linecap="round" stroke-linejoin="round"',
    },
    "mono": {
        "body": 'fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"',
        "body-hl": 'fill="none" stroke="currentColor" stroke-width="3"',
        "soft": 'fill="none" stroke="currentColor" stroke-width="{w}" stroke-linejoin="round"',
        "soft-dash": 'fill="none" stroke="currentColor" stroke-width="{w}" stroke-dasharray="6 4" stroke-linejoin="round"',
        "screen": 'fill="none" stroke="currentColor" stroke-width="2"',
        "disc-white": 'fill="none" stroke="currentColor" stroke-width="{w}"',
        "glyph": 'fill="none" stroke="currentColor" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"',
        "glyph-fill": 'fill="currentColor"',
        "glyph-solid": 'fill="none" stroke="currentColor" stroke-width="3" stroke-linejoin="round"',
        "hole": 'fill="currentColor"',
        "ink": 'fill="none" stroke="currentColor" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"',
        "ink-fill": 'fill="currentColor"',
        "badge": 'fill="none" stroke="currentColor" stroke-width="2.6"',
        "badge-text": 'fill="none" stroke="currentColor" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"',
        "badge-solid": 'fill="none" stroke="currentColor" stroke-width="2.6"',
        "badge-solid-text": 'fill="none" stroke="currentColor" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"',
    },
}


class Pen:
    """Collects SVG elements; `role` picks the paint for the current style."""

    def __init__(self, style):
        self.style, self.out = style, []

    def paint(self, role, w=None):
        if self.style == "mono" and role in ("glyph", "ink", "badge-text", "badge-solid-text") and w:
            w = round(w * MONO_GLYPH, 2)
        return ROLES[self.style][role].replace("{w}", f"{w or 3}")

    def add(self, tag, role, w=None, **a):
        attrs = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in a.items())
        self.out.append(f"<{tag} {attrs} {self.paint(role, w)}/>")

    def path(self, d, role, w=None, **a):
        self.add("path", role, w, d=d, **a)

    def raw(self, s):
        self.out.append(s)

    # -------------------------------------------------------------- helpers
    def arrow(self, x1, y1, x2, y2, w=4.2, hl=7.5, hw=5.5, role="glyph"):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        bx, by = x2 - ux * hl, y2 - uy * hl
        self.path(f"M{x1:.2f},{y1:.2f} L{bx + ux:.2f},{by + uy:.2f}", role, w)
        nx, ny = -uy, ux
        pts = [(x2, y2), (bx + nx * hw, by + ny * hw), (bx - nx * hw, by - ny * hw)]
        fill = "glyph-fill" if role == "glyph" else ("ink-fill" if role == "ink" else role)
        self.path("M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z", fill, stroke_linejoin="round")

    def arc(self, cx, cy, r, a0, a1, role="glyph", w=4):
        p0 = (cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0)))
        p1 = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
        large = 1 if (a1 - a0) % 360 > 180 else 0
        self.path(f"M{p0[0]:.2f},{p0[1]:.2f} A{r},{r} 0 {large} 1 {p1[0]:.2f},{p1[1]:.2f}", role, w)

    def wifi(self, cx, cy, radii, w=4, role="glyph", dot=None):
        for r in radii:
            self.arc(cx, cy, r, -135, -45, role, w)
        self.add("circle", "glyph-fill" if role == "glyph" else "ink-fill", cx=cx, cy=cy, r=dot or w * 0.8)

    def text(self, s, cx, cy, cap, role="glyph", w=None):
        d, width = text_path(s, cap)
        x0, y0 = cx - width / 2, cy - cap / 2
        self.path(shift(d, x0, y0), role, w or round(cap * 0.21, 2))


# ------------------------------------------------------------------ stroke font (cap height 10)
FONT = {
    "A": (6, "M0,10 L3,0 L6,10 M1.1,6.6 L4.9,6.6"),
    "C": (5.8, "M5.8,1.8 Q4.9,0 3.1,0 Q0,0 0,5 Q0,10 3.1,10 Q4.9,10 5.8,8.2"),
    "D": (5.8, "M0,0 L0,10 L2.4,10 Q5.8,10 5.8,5 Q5.8,0 2.4,0 Z"),
    "E": (5, "M5,0 L0,0 L0,10 L5,10 M0,5 L4,5"),
    "G": (6, "M5.8,1.8 Q4.9,0 3.1,0 Q0,0 0,5 Q0,10 3.1,10 Q6,10 6,6.4 L6,5.4 L3.4,5.4"),
    "H": (5.8, "M0,0 L0,10 M5.8,0 L5.8,10 M0,5 L5.8,5"),
    "I": (0, "M0,0 L0,10"),
    "L": (5, "M0,0 L0,10 L5,10"),
    "M": (7, "M0,10 L0,0 L3.5,6.4 L7,0 L7,10"),
    "N": (5.8, "M0,10 L0,0 L5.8,10 L5.8,0"),
    "O": (6, "M3,0 Q6,0 6,5 Q6,10 3,10 Q0,10 0,5 Q0,0 3,0 Z"),
    "P": (5.4, "M0,10 L0,0 L3,0 Q5.4,0 5.4,2.8 Q5.4,5.6 3,5.6 L0,5.6"),
    "S": (5.4, "M5.2,1.6 Q4.4,0 2.7,0 Q0.2,0 0.2,2.6 Q0.2,4.4 2.7,5 Q5.4,5.6 5.4,7.4 Q5.4,10 2.7,10 Q0.9,10 0,8.4"),
    "W": (8, "M0,0 L2,10 L4,2.6 L6,10 L8,0"),
    "3": (5.4, "M0.2,1.4 Q1.1,0 2.8,0 Q5.3,0 5.3,2.5 Q5.3,4.9 2.6,4.9 M2.6,4.9 Q5.6,4.9 5.6,7.4 Q5.6,10 2.8,10 Q1,10 0,8.6"),
    "4": (5.8, "M4.4,10 L4.4,0 L0,7 L5.8,7"),
    "5": (5.4, "M5.2,0 L0.8,0 L0.4,4.4 Q1.4,3.7 2.8,3.7 Q5.6,3.7 5.6,6.85 Q5.6,10 2.8,10 Q1,10 0,8.6"),
}


def _nums(seg):
    return [float(x) for x in seg.replace(",", " ").split()]


def shift(d, dx, dy, k=1.0):
    """Scale by k then translate absolute M/L/Q/Z path data."""
    out, cmd, buf = [], None, ""
    for ch in d + " ":
        if ch in "MLQZ":
            if cmd:
                out.append((cmd, buf))
            cmd, buf = ch, ""
        else:
            buf += ch
    out.append((cmd, buf))
    s = []
    for c, b in out:
        if c == "Z":
            s.append("Z")
            continue
        n = _nums(b)
        pts = [f"{n[i] * k + dx:.2f},{n[i + 1] * k + dy:.2f}" for i in range(0, len(n), 2)]
        s.append(c + " ".join(pts))
    return " ".join(s)


def text_path(s, cap):
    k, gap = cap / 10, cap * 0.3
    x, parts = 0.0, []
    for i, ch in enumerate(s):
        w, d = FONT[ch]
        parts.append(shift(d, x, 0, k))
        x += w * k + (gap if i < len(s) - 1 else 0)
    return " ".join(parts), x


# ------------------------------------------------------------------ drawings
# Each returns (width, height); viewBox is 0 0 w h. Square icons use a 64 grid.
def tile(p, x=4, y=4, w=56, h=56, r=10):
    p.add("rect", "body", x=x, y=y, width=w, height=h, rx=r)


def d_router(p):
    p.add("circle", "body", cx=32, cy=32, r=28)
    for (x1, y1, x2, y2) in [(32, 25, 32, 11), (39, 32, 53, 32), (32, 39, 32, 53), (25, 32, 11, 32)]:
        p.arrow(x1, y1, x2, y2)
    return 64, 64


def _switch_body(p):
    p.add("rect", "body", x=2, y=8, width=84, height=40, rx=9)


def d_switch_l2(p):
    _switch_body(p)
    p.arrow(18, 21, 70, 21)
    p.arrow(70, 35, 18, 35)
    return 88, 56


def d_switch_l3(p):
    _switch_body(p)
    p.arrow(12, 21, 50, 21)
    p.arrow(50, 35, 12, 35)
    p.add("circle", "badge", cx=69, cy=28, r=13)
    p.text("L3", 69, 28, 10, "badge-text")
    return 88, 56


def d_fex(p):
    p.add("rect", "soft", w=2.6, x=6, y=12, width=76, height=32, rx=7)
    p.arrow(22, 23.5, 66, 23.5, w=3.4, hl=6.5, hw=4.6, role="ink")
    p.arrow(66, 32.5, 22, 32.5, w=3.4, hl=6.5, hw=4.6, role="ink")
    return 88, 56


def d_firewall(p):
    tile(p)
    w = 3
    for y in (18, 32, 46):
        p.path(f"M9,{y} L55,{y}", "glyph", w)
    for x in (24, 40):
        p.path(f"M{x},9 L{x},18", "glyph", w)
        p.path(f"M{x},32 L{x},46", "glyph", w)
    for x in (16, 32, 48):
        p.path(f"M{x},18 L{x},32", "glyph", w)
        p.path(f"M{x},46 L{x},55", "glyph", w)
    return 64, 64


def d_load_balancer(p):
    tile(p)
    p.path("M11,32 L27,32", "glyph", 4)
    p.add("circle", "glyph-fill", cx=27, cy=32, r=4.2)
    for (x2, y2) in [(51, 15), (53, 32), (51, 49)]:
        p.arrow(29, 32, x2, y2, w=3.8, hl=7, hw=5)
    return 64, 64


def d_vpn_gateway(p):
    p.add("circle", "body", cx=32, cy=32, r=28)
    p.path("M24.5,30 L24.5,24.5 A7.5,7.5 0 0 1 39.5,24.5 L39.5,30", "glyph", 4.4)
    p.add("rect", "glyph-solid", x=19, y=29, width=26, height=19, rx=4)
    p.add("circle", "hole", cx=32, cy=36.5, r=3)
    p.add("rect", "hole", x=30.6, y=37, width=2.8, height=6.5, rx=1.2)
    return 64, 64


def d_wlc(p):
    tile(p)
    p.wifi(32, 34, (6.5, 13, 19.5), w=4, dot=3.2)
    p.text("WLC", 32, 49, 9, "glyph")
    return 64, 64


def d_ap(p):
    p.add("circle", "body", cx=32, cy=32, r=26)
    p.wifi(32, 42, (7, 14, 21), w=4.2, dot=3.4)
    return 64, 64


def _server(p, role="body", bay="glyph", dot="glyph-fill"):
    p.add("rect", role, w=2.6, x=5, y=3, width=38, height=58, rx=6)
    for y in (15, 27, 39):
        p.path(f"M11,{y} L28,{y}", bay, 3.6)
        p.add("circle", dot, cx=35, cy=y, r=2.6)
    p.path("M11,51 L37,51", bay, 2.4)


def d_server(p):
    _server(p)
    return 48, 64


def d_vm(p):
    _server(p, role="soft-dash", bay="ink", dot="ink-fill")
    return 48, 64


def d_container(p):
    tile(p)
    top, ur, lr, bot, ll, ul, c = (32, 13), (49, 22.5), (49, 42), (32, 51.5), (15, 42), (15, 22.5), (32, 32)
    pts = [top, ur, lr, bot, ll, ul]
    p.path("M" + " L".join(f"{x},{y}" for x, y in pts) + " Z", "glyph", 3.6)
    for q in (ul, ur, bot):
        p.path(f"M{c[0]},{c[1]} L{q[0]},{q[1]}", "glyph", 3.6)
    return 64, 64


def d_storage(p):
    tile(p)
    for y in (12.5, 27.5, 42.5):
        p.add("rect", "glyph", w=3, x=12, y=y, width=40, height=9, rx=3)
        p.add("circle", "glyph-fill", cx=45, cy=y + 4.5, r=2)
    return 64, 64


def d_database(p):
    p.path("M4,12 L4,52 A22,8 0 0 0 48,52 L48,12", "body")
    p.add("ellipse", "body-hl", cx=26, cy=12, rx=22, ry=8)
    p.path("M4,25.5 A22,8 0 0 0 48,25.5", "glyph", 2.8)
    p.path("M4,39 A22,8 0 0 0 48,39", "glyph", 2.8)
    return 52, 64


CLOUD = ("M38,86 C20,88 6,78 8,63 C9,52 17,46 27,46 C24,32 34,20 49,22 C55,10 70,4 84,9 "
         "C93,3 109,5 115,16 C129,13 142,22 140,36 C152,38 157,50 152,61 C156,74 146,86 131,84 "
         "C124,91 110,92 101,86 C91,92 76,92 67,86 C58,91 46,91 38,86 Z")


def d_cloud(p):
    p.path(CLOUD, "soft", 3.4)
    return 160, 96


def d_isp(p):
    p.path(CLOUD, "soft", 3.4)
    p.text("ISP", 80, 55, 22, "ink", 4.2)
    return 160, 96


def d_internet(p):
    p.raw('<defs><clipPath id="m"><rect x="0" y="0" width="100" height="36"/>'
          '<rect x="0" y="64" width="100" height="36"/></clipPath></defs>')
    p.add("circle", "disc-white", w=4.2, cx=50, cy=50, r=44)
    p.raw('<g clip-path="url(#m)">')
    p.add("ellipse", "ink", w=4.2, cx=50, cy=50, rx=19, ry=44)
    p.path("M50,6 L50,94", "ink", 4.2)
    p.path("M14,24 Q50,40 86,24", "ink", 4.2)
    p.path("M14,76 Q50,60 86,76", "ink", 4.2)
    p.raw("</g>")
    p.add("rect", "body", x=5, y=36, width=90, height=28, rx=14)
    p.path("M23.0,43.5 L26.8,56.5 L30.5,47.1 L34.2,56.5 L38.0,43.5 M42.0,43.5 L45.8,56.5 L49.5,47.1 "
           "L53.2,56.5 L57.0,43.5 M61.0,43.5 L64.8,56.5 L68.5,47.1 L72.2,56.5 L76.0,43.5", "glyph", 4)
    return 100, 100


def _text_tile(p, s, cap):
    tile(p)
    p.text(s, 32, 29, cap, "glyph")
    p.path("M17,45 L47,45", "glyph", 3)
    return 64, 64


def d_dns(p):
    return _text_tile(p, "DNS", 14)


def d_dhcp(p):
    return _text_tile(p, "DHCP", 12)


def d_aaa(p):
    tile(p)
    p.raw('<g transform="rotate(-35 32 32)">')
    p.add("circle", "glyph", w=4.4, cx=21, cy=32, r=8.5)
    p.path("M29.5,32 L53,32 M44,32 L44,40 M50.5,32 L50.5,38", "glyph", 4.4)
    p.raw("</g>")
    return 64, 64


def d_siem(p):
    tile(p)
    p.path("M32,11 L48,17 L48,31 Q48,45 32,53 Q16,45 16,31 L16,17 Z", "glyph", 3.6)
    p.path("M20.5,33 L26,33 L29,25.5 L33.5,40 L37,30 L39,33 L43.5,33", "glyph", 3.2)
    return 64, 64


def d_log_collector(p):
    tile(p)
    p.path("M20,10 L37,10 L45,18 L45,54 L20,54 Z M37,10 L37,18 L45,18", "glyph", 3.4)
    for y in (27, 35, 43):
        p.path(f"M26,{y} L39,{y}", "glyph", 3.2)
    return 64, 64


def d_user(p):
    p.add("circle", "body", cx=32, cy=19, r=11)
    p.path("M9,59 Q9,35 32,35 Q55,35 55,59 Z", "body")
    return 64, 64


def d_pc(p):
    p.add("rect", "body", x=4, y=7, width=56, height=40, rx=5)
    p.add("rect", "screen", x=9, y=12, width=46, height=30, rx=2)
    p.path("M27,47 L37,47 L39,54 L25,54 Z", "body")
    p.add("rect", "body", x=16, y=54, width=32, height=5, rx=2.5)
    return 64, 64


def d_phone(p):
    p.add("rect", "body", x=4, y=2, width=32, height=60, rx=7)
    p.add("rect", "screen", x=8, y=10, width=24, height=40, rx=2)
    p.path("M16,6 L24,6", "glyph", 2.2)
    p.add("circle", "glyph-fill", cx=20, cy=56, r=2.6)
    return 40, 64


def d_phone_ip(p):
    p.path("M8,58 L12,31 Q13,27 17,27 L47,27 Q51,27 52,31 L56,58 Z", "body")
    p.path("M8,21 Q8,10 18,10 L46,10 Q56,10 56,21 L56,23 L45,23 L43,17 L21,17 L19,23 L8,23 Z", "body")
    for x in (24, 32, 40):
        for y in (35, 42, 49):
            p.add("circle", "glyph-fill", cx=x, cy=y, r=2.2)
    return 64, 64


def d_iot(p):
    p.add("rect", "body", x=16, y=16, width=32, height=32, rx=5)
    for t in (24, 32, 40):
        p.path(f"M{t},9 L{t},16 M{t},48 L{t},55 M9,{t} L16,{t} M48,{t} L55,{t}", "ink", 3.2)
    p.wifi(32, 39, (5.5, 11), w=3, dot=2.6)
    return 64, 64


def _tower(p, badge=None):
    def lx(y):
        return 20 + (61 - y) / 48 * 9

    def rx(y):
        return 44 - (61 - y) / 48 * 9
    p.path(f"M20,61 L29,13 M44,61 L35,13", "ink", 3.4)
    levels = [61, 49, 37, 25]
    for a, b in zip(levels, levels[1:]):
        p.path(f"M{lx(a):.2f},{a} L{rx(b):.2f},{b} M{rx(a):.2f},{a} L{lx(b):.2f},{b}", "ink", 2.2)
    for y in levels[1:]:
        p.path(f"M{lx(y):.2f},{y} L{rx(y):.2f},{y}", "ink", 2.4)
    p.path("M27,13 L37,13 M32,13 L32,4", "ink", 3)
    p.add("rect", "ink-fill", x=23, y=5, width=4.5, height=11, rx=1.2)
    p.add("rect", "ink-fill", x=36.5, y=5, width=4.5, height=11, rx=1.2)
    for r in (13, 19):
        p.arc(32, 10.5, r, -38, 38, "ink", 2.8)
        p.arc(32, 10.5, r, 142, 218, "ink", 2.8)
    if badge:
        p.add("rect", "badge-solid", x=45.5, y=44, width=18, height=15, rx=4)
        p.text(badge, 54.5, 51.5, 8, "badge-solid-text", 2)
    return 64, 64


def d_tower(p):
    return _tower(p)


def d_enodeb(p):
    return _tower(p, "4G")


def d_gnodeb(p):
    return _tower(p, "5G")


def _dish(p):
    p.add("ellipse", "body", cx=24, cy=27, rx=11, ry=21)
    p.add("ellipse", "body-hl", cx=26.5, cy=27, rx=5.5, ry=12)
    p.path("M26,27 L45,27", "ink", 3)
    p.add("circle", "ink-fill", cx=47, cy=27, r=3.6)


def d_microwave(p):
    _dish(p)
    p.path("M20,47 L16,60 M8,60 L30,60", "ink", 3.2)
    p.arc(47, 27, 8, -40, 40, "ink", 2.6)
    p.arc(47, 27, 13.5, -40, 40, "ink", 2.6)
    return 64, 64


def d_vsat(p):
    p.raw('<g transform="rotate(-40 30 30)">')
    _dish(p)
    p.raw("</g>")
    p.path("M24,44 L21,58 M10,59 L34,59", "ink", 3.2)
    p.arc(46, 15, 8, -85, -5, "ink", 2.6)
    p.arc(46, 15, 13.5, -85, -5, "ink", 2.6)
    return 64, 64


def d_satellite(p):
    p.raw('<g transform="rotate(-25 32 32)">')
    p.add("rect", "body", x=26, y=22, width=12, height=20, rx=2.5)
    for x0 in (4, 42):
        p.add("rect", "body", x=x0, y=26, width=18, height=12, rx=1.5)
        p.path(f"M{x0 + 6},26 L{x0 + 6},38 M{x0 + 12},26 L{x0 + 12},38 M{x0},32 L{x0 + 18},32", "glyph", 1.6)
    p.path("M22,32 L26,32 M38,32 L42,32 M32,42 L32,47", "ink", 2.4)
    p.path("M26.5,47 Q32,52.5 37.5,47", "ink", 2.6)
    p.raw("</g>")
    return 64, 64


def d_generic(p):
    tile(p)
    nodes = [(32, 18), (18, 44), (46, 44)]
    for (ax, ay), (bx, by) in [(nodes[0], nodes[1]), (nodes[0], nodes[2]), (nodes[1], nodes[2])]:
        L = math.hypot(bx - ax, by - ay)
        ux, uy = (bx - ax) / L, (by - ay) / L
        p.path(f"M{ax + ux * 6.5:.2f},{ay + uy * 6.5:.2f} L{bx - ux * 6.5:.2f},{by - uy * 6.5:.2f}", "glyph", 3.2)
    for (x, y) in nodes:
        p.add("circle", "glyph", w=3.4, cx=x, cy=y, r=5.5)
    return 64, 64


# name -> (drawing, node types it is the default for, title)
DRAWINGS = {
    "router": (d_router, ["router"], "Router"),
    "switch-l2": (d_switch_l2, ["switch-l2"], "Layer 2 switch"),
    "switch-l3": (d_switch_l3, ["switch-l3"], "Layer 3 switch"),
    "fex": (d_fex, ["fex"], "Fabric extender"),
    "firewall": (d_firewall, ["firewall"], "Firewall"),
    "load-balancer": (d_load_balancer, ["load-balancer"], "Load balancer"),
    "vpn-gateway": (d_vpn_gateway, ["vpn-gateway"], "VPN gateway"),
    "wlc": (d_wlc, ["wlc"], "Wireless LAN controller"),
    "ap": (d_ap, ["ap"], "Wireless access point"),
    "server": (d_server, ["server"], "Server"),
    "vm": (d_vm, ["vm"], "Virtual machine"),
    "container": (d_container, ["container"], "Container"),
    "storage": (d_storage, ["storage"], "Storage"),
    "database": (d_database, ["database"], "Database"),
    "cloud": (d_cloud, ["cloud"], "Cloud"),
    "internet": (d_internet, ["internet"], "Internet"),
    "isp": (d_isp, ["isp"], "Service provider"),
    "dns": (d_dns, ["dns"], "DNS server"),
    "dhcp": (d_dhcp, ["dhcp"], "DHCP server"),
    "aaa": (d_aaa, ["aaa"], "AAA / RADIUS / TACACS+"),
    "siem": (d_siem, ["siem"], "SIEM"),
    "log-collector": (d_log_collector, ["log-collector"], "Log collector"),
    "user": (d_user, ["user"], "User"),
    "pc": (d_pc, ["pc"], "Workstation"),
    "phone": (d_phone, ["phone"], "Mobile phone / UE"),
    "phone-ip": (d_phone_ip, [], "IP desk phone"),
    "iot": (d_iot, ["iot"], "IoT device"),
    "tower": (d_tower, ["tower"], "Radio tower"),
    "enodeb": (d_enodeb, ["enodeb"], "eNodeB (4G cell site)"),
    "gnodeb": (d_gnodeb, ["gnodeb"], "gNodeB (5G cell site)"),
    "microwave": (d_microwave, ["microwave"], "Microwave radio"),
    "vsat": (d_vsat, ["vsat"], "VSAT terminal"),
    "satellite": (d_satellite, ["satellite"], "Satellite"),
    "generic": (d_generic, ["generic"], "Generic device"),
}

GRADIENT = (f'<defs><linearGradient id="b" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{TOP}"/><stop offset="1" stop-color="{BOTTOM}"/>'
            f'</linearGradient></defs>')


def render(name, style):
    fn, _, title = DRAWINGS[name]
    p = Pen(style)
    w, h = fn(p)
    head = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
    body = "\n".join(p.out)
    defs = GRADIENT if style == "colour" and "url(#b)" in body else ""
    return f"{head}\n<title>{title}</title>\n{defs}{body}\n</svg>\n"


SETS = {"netcasso": "colour", "netcasso-mono": "mono"}
CC0 = """Netcasso icons (assets/icons/netcasso, assets/icons/netcasso-mono)

Original drawings made for Netcasso, generated by tools/make_icons.py.

To the extent possible under law, the author has waived all copyright and related or
neighboring rights to these icons (Creative Commons CC0 1.0 Universal:
https://creativecommons.org/publicdomain/zero/1.0/). Use, change and redistribute them for
any purpose; diagrams that contain them carry no licence obligations and need no credit.
"""


def write_sets():
    entries = []
    for s, style in SETS.items():
        d = ICONS / s
        d.mkdir(parents=True, exist_ok=True)
        for old in d.glob("*.svg"):
            old.unlink()
        (d / "LICENSE").write_text(CC0, encoding="utf-8", newline="\n")
        for name, (_, types, title) in DRAWINGS.items():
            (d / f"{name}.svg").write_text(render(name, style), encoding="utf-8", newline="\n")
            e = {"id": f"{s}/{name}", "file": f"{s}/{name}.svg", "types": types,
                 "source": "Netcasso (original drawing, tools/make_icons.py)",
                 "license": "CC0-1.0", "attribution": "", "alterable": style == "mono"}
            if style == "colour":
                e["dark_ok"] = True       # self-contained colours: no light plate on dark themes
            entries.append(e)
    mp = ICONS / "manifest.json"
    m = json.loads(mp.read_text(encoding="utf-8"))
    keep = [i for i in m["icons"] if i["id"].split("/")[0] not in SETS]
    m["icons"] = entries + keep          # first in the list = searched first within a set
    mp.write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"OK   {len(entries)} icons in {', '.join(SETS)}; manifest updated")


def sheet(path):
    names = list(DRAWINGS)
    cols, cell, pad = 9, 120, 24
    rows = math.ceil(len(names) / cols)
    panels = [("netcasso", "#FFFFFF", "#1F2933"), ("netcasso", "#111827", "#E4E7EB"),
              ("netcasso-mono", "#FFFFFF", "#1F2933"), ("netcasso-mono", "#111827", "#E4E7EB")]
    ph = rows * cell + 40
    W, H = cols * cell + 2 * pad, len(panels) * (ph + pad) + pad
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
           f'font-family="Segoe UI, Arial, sans-serif">', f'<rect width="{W}" height="{H}" fill="#E5E7EB"/>']
    for k, (s, bg, ink) in enumerate(panels):
        y0 = pad + k * (ph + pad)
        out.append(f'<rect x="{pad}" y="{y0}" width="{cols * cell}" height="{ph}" rx="8" fill="{bg}"/>')
        out.append(f'<text x="{pad + 12}" y="{y0 + 24}" font-size="15" font-weight="700" fill="{ink}">'
                   f'{s} on {"dark" if bg != "#FFFFFF" else "light"}</text>')
        for i, n in enumerate(names):
            svg = render(n, SETS[s])
            if SETS[s] == "mono":
                svg = svg.replace("<svg ", f'<svg color="{ink}" ', 1)
            w, h = (float(v) for v in svg.split('viewBox="0 0 ')[1].split('"')[0].split())
            a = w / h
            S = 72
            iw, ih = S * a ** 0.5, S / a ** 0.5
            if iw > 1.7 * S:
                iw, ih = 1.7 * S, 1.7 * S / a
            cx = pad + (i % cols) * cell + cell / 2
            cy = y0 + 40 + (i // cols) * cell + 48
            uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
            out.append(f'<image x="{cx - iw / 2:.1f}" y="{cy - ih / 2:.1f}" width="{iw:.1f}" height="{ih:.1f}" href="{uri}"/>')
            out.append(f'<text x="{cx:.1f}" y="{cy + 56:.1f}" font-size="12" text-anchor="middle" fill="{ink}">{n}</text>')
    out.append("</svg>")
    Path(path).write_text("\n".join(out), encoding="utf-8", newline="\n")
    print(f"OK   sheet {path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sheet", help="also write a contact sheet SVG here")
    ap.add_argument("--no-write", action="store_true", help="only the sheet; leave the skill untouched")
    a = ap.parse_args()
    if not a.no_write:
        write_sets()
    if a.sheet:
        sheet(a.sheet)
