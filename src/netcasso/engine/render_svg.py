#!/usr/bin/env python3
"""Render a Netcasso spec to a static, self-contained SVG.

Usage:
  python3 scripts/render_svg.py spec.yaml [-o out.svg] [--scene SCENE_ID] [--no-cache]

  -o          output path (default: <spec>.svg next to the spec)
  --scene     draw the network as it is at the end of that scene (cumulative changes)
  --no-cache  accepted and ignored: no layout cache is written (kept so old commands work)

Icons are embedded as data URIs, so the SVG has no external dependencies. Vendor icons
that are not alterable are embedded byte-for-byte; alterable ones take the theme ink colour.
Prints layout warnings (label overlaps) after rendering; exit code 1 on spec errors.
"""
import base64
import html
import math
from collections import defaultdict
import re
import sys

from . import iconlib
from ..resources import ICON_DIR, MANIFEST

# ---------------------------------------------------------------- style tokens
THEMES = {
    "light": dict(ink="#1F2933", muted="#7B8794", bg="#FFFFFF", blue="#2563EB", violet="#7C3AED",
                  teal="#0D9488", green="#16A34A", amber="#D97706", red="#DC2626", slate="#475569",
                  halo="#FFFFFF", plate="#F3F4F6", label="#1F2933", label_muted="#7B8794"),
    "dark": dict(ink="#E4E7EB", muted="#9AA5B1", bg="#111827", blue="#60A5FA", violet="#A78BFA",
                 teal="#2DD4BF", green="#4ADE80", amber="#FBBF24", red="#F87171", slate="#CBD5E1",
                 halo="#111827", plate="#F3F4F6", label="#FDE047", label_muted="#FACC15"),
}
GROUP_COLOR_ORDER = ["blue", "violet", "teal", "amber"]
FONT = "'Segoe UI', Inter, 'Helvetica Neue', Arial, sans-serif"
FIT_SLACK = 1.6      # frame aspect may differ from meta.canvas by this factor before padding

CANVAS = {"16:9": (1920, 1080), "A4-landscape": (1754, 1240), "A3-landscape": (2480, 1754),
          "A4-portrait": (1240, 1754)}

U = 135            # grid unit, px
ICON = 72          # base icon box, px (a "normal" node)
# Relative icon size by node type, so the drawing shows scale: a WAN cloud is bigger than a
# router, an endpoint smaller. A node's `size` in the spec overrides this.
TYPE_SCALE = {"internet": 1.9, "cloud": 1.9, "isp": 1.7, "satellite": 1.1,
              # end devices are the only ones drawn smaller; every network/DC device is 1.0
              "pc": 0.8, "phone": 0.75, "user": 0.8, "iot": 0.75, "ap": 0.85}
SIZE_SCALE = {"small": 0.75, "normal": 1.0, "large": 1.35, "xl": 1.7}
GAP_X = 1.8 * U    # min distance between node centres on a row
GAP_Y = 1.6 * U    # distance between rows
CLIP_R = 38        # links stop this far from a node centre
TUNNEL_COLORS = {"ipsec": "violet", "wireguard": "violet", "vxlan": "teal", "gre": "amber", "mpls-lsp": "blue"}
LINK_LEGEND = {
    "physical": "Physical", "lag": "Port-channel / LAG", "vpc-peer": "vPC peer-link",
    "vpc-keepalive": "vPC keepalive", "ha-heartbeat": "HA heartbeat", "tunnel": "Tunnel",
    "wireless": "Wireless", "wan": "WAN", "logical": "Logical", "mgmt": "Management",
}


def esc(s):
    return html.escape(str(s), quote=True)


def text_w(s, size, bold=False):
    """Text width estimate by character class (no font metrics available)."""
    w = 0.0
    for ch in str(s):
        if ch.isupper() or ch in "MW@%&":
            w += 0.68
        elif ch.isdigit():
            w += 0.58
        elif ch in " .,:;'|!il1/()[]":
            w += 0.32
        else:
            w += 0.54
    return w * size * (1.07 if bold else 1.0)


# ---------------------------------------------------------------- icons
def icon_order(spec):  # kept for callers that only need the diagram-wide order
    return iconlib.set_order(spec)


def resolve_icon(node, spec_or_order):
    """Icon entry for a node: its vendor's set first, then meta.icons, then neutral sets."""
    spec = spec_or_order if isinstance(spec_or_order, dict) else {}
    return iconlib.resolve(node, spec)


def icon_dims(n, entry):
    """Drawn icon size (w, h): equal visible area for every icon of the same size class, so
    a wide icon (a FEX, a cloud) is not shrunk to fit a square box."""
    s = icon_px(n)
    if not entry:
        return s, s - 16
    a = icon_aspect(entry)
    w, h = s * a ** 0.5, s / a ** 0.5
    if w > 1.7 * s:
        w, h = 1.7 * s, 1.7 * s / a
    if h > 1.3 * s:
        w, h = 1.3 * s * a, 1.3 * s
    return round(w), round(h)


_icon_cache = {}
_aspect_cache = {}


def icon_aspect(entry):
    """width / height of an icon file, from its viewBox (or width/height attributes)."""
    if entry["id"] in _aspect_cache:
        return _aspect_cache[entry["id"]]
    head = iconlib.icon_text(entry["file"])[:2000]
    a = 1.0
    m = re.search(r'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', head)
    if m and float(m.group(2)):
        a = float(m.group(1)) / float(m.group(2))
    else:
        mw = re.search(r'<svg\b[^>]*\bwidth="([\d.]+)', head)
        mh = re.search(r'<svg\b[^>]*\bheight="([\d.]+)', head)
        if mw and mh and float(mh.group(1)):
            a = float(mw.group(1)) / float(mh.group(1))
    _aspect_cache[entry["id"]] = a
    return a


def icon_data_uri(entry, ink):
    key = (entry["id"], ink if entry.get("alterable") else None)
    if key in _icon_cache:
        return _icon_cache[key]
    raw = iconlib.icon_text(entry["file"])
    if entry.get("alterable"):
        # alterable icons only: set the colour that currentColor resolves to
        raw = re.sub(r'(<svg\b[^>]*?)\scolor="[^"]*"', r"\1", raw, count=1)
        raw = re.sub(r"<svg\b", f'<svg color="{ink}"', raw, count=1)
    uri = "data:image/svg+xml;base64," + base64.b64encode(raw.encode("utf-8")).decode("ascii")
    _icon_cache[key] = uri
    return uri


# ---------------------------------------------------------------- graph helpers
def build_adjacency(spec):
    adj = {n["id"]: [] for n in spec["nodes"]}
    for l in spec.get("links", []):
        if l["kind"] == "tunnel":
            continue
        a, b = l["a"]["node"], l["b"]["node"]
        adj[a].append(b)
        adj[b].append(a)
    return adj


def ha_blocks(nodes_in_row, nodes):
    """Group HA/vPC members on the same row into blocks (primary first)."""
    rank = {"primary": 0, "active": 0, "secondary": 1, "standby": 1, "member": 2}
    blocks, seen = [], set()
    for nid in nodes_in_row:
        if nid in seen:
            continue
        ha = nodes[nid].get("ha")
        if ha:
            mates = [m for m in nodes_in_row if nodes[m].get("ha", {}).get("group") == ha["group"]]
            mates.sort(key=lambda m: rank.get(nodes[m]["ha"]["role"], 3))
            blocks.append(mates)
            seen.update(mates)
        else:
            blocks.append([nid])
            seen.add(nid)
    return blocks


# ---------------------------------------------------------------- layouts
def layout_layered(spec, nodes, adj):
    lay = spec.get("layout", {})
    tiers = list(lay.get("tiers") or [])
    spine_leaf = lay.get("style") == "spine-leaf"
    if spine_leaf and not tiers:
        tiers = ["spine", "leaf", "servers"]
    for n in spec["nodes"]:  # unknown tiers appended in order of appearance
        t = n.get("tier")
        if t and t not in tiers:
            tiers.append(t)
    rows = [[] for _ in tiers] + [[]]
    border = []
    for n in spec["nodes"]:
        t = n.get("tier")
        if spine_leaf and t in ("border", "border-leaf") and "leaf" in tiers:
            border.append(n["id"])  # placed after the barycentre pass, at the right of the leaf row
            continue
        rows[tiers.index(t) if t in tiers else -1].append(n["id"])
    leaf_row = None
    if border:
        li = tiers.index("leaf")
        if not rows[li]:  # no plain leaves: border leaves get the leaf row to themselves
            rows[li], border = list(border), []
        leaf_row = sum(1 for r in rows[:li] if r)
    rows = [r for r in rows if r]
    rows = [ha_blocks(r, nodes) for r in rows]

    # crossing reduction: barycentre ordering, 4 sweeps
    def index_map():
        pos = {}
        for ri_, r in enumerate(rows):
            i = 0
            for b in r:
                for nid in b:
                    pos[nid] = i
                    i += 1
            if ri_ == leaf_row:   # border leaves will sit at the right end of the leaf row
                for nid in border:
                    pos[nid] = i
                    i += 1
        return pos

    for sweep in range(4):
        order = range(1, len(rows)) if sweep % 2 == 0 else range(len(rows) - 2, -1, -1)
        ref = -1 if sweep % 2 == 0 else 1
        for ri in order:
            pos = index_map()
            other = set(nid for b in rows[ri + ref] for nid in b)
            if ri + ref == leaf_row:
                other |= set(border)

            def bary(block):
                vals = [pos[m] for nid in block for m in adj[nid] if m in other]
                return sum(vals) / len(vals) if vals else None

            current = {id(b): k for k, b in enumerate(rows[ri])}
            rows[ri].sort(key=lambda b: (bary(b) if bary(b) is not None else current[id(b)]))

    if border:
        rows[leaf_row].extend(ha_blocks(border, nodes))

    # x placement: anchor = widest row on fixed slots, others pulled to neighbours
    x = {}

    def place_slots(r):
        flat = [nid for b in r for nid in b]
        w = (len(flat) - 1) * GAP_X
        for k, nid in enumerate(flat):
            x[nid] = -w / 2 + k * GAP_X

    def place_pulled(r, placed):
        flat = [nid for b in r for nid in b]
        want = []
        for nid in flat:
            nb = [x[m] for m in adj[nid] if m in placed]
            want.append(sum(nb) / len(nb) if nb else None)
        # nodes with no placed neighbours: interpolate from their row slots
        slots = [-(len(flat) - 1) * GAP_X / 2 + k * GAP_X for k in range(len(flat))]
        want = [w if w is not None else slots[k] for k, w in enumerate(want)]
        # enforce spacing, keep order, then recentre on the wanted mean
        xs = list(want)
        for k in range(1, len(xs)):
            xs[k] = max(xs[k], xs[k - 1] + GAP_X)
        for k in range(len(xs) - 2, -1, -1):
            xs[k] = min(xs[k], xs[k + 1] - GAP_X)
        shift = sum(want) / len(want) - sum(xs) / len(xs)
        for k, nid in enumerate(flat):
            x[nid] = xs[k] + shift

    sizes = [sum(len(b) for b in r) for r in rows]
    anchor = sizes.index(max(sizes))
    place_slots(rows[anchor])
    placed = set(nid for b in rows[anchor] for nid in b)
    for ri in list(range(anchor - 1, -1, -1)) + list(range(anchor + 1, len(rows))):
        place_pulled(rows[ri], placed)
        placed |= set(nid for b in rows[ri] for nid in b)

    # spine-leaf: every spine links to every leaf, so pulling spines to their neighbours stacks
    # them in the middle; spread them evenly over the leaf row instead
    if spine_leaf and len(rows) > 1:
        li_ = leaf_row if leaf_row is not None else 1
        spines = [nid for b in rows[0] for nid in b]
        leaves = [nid for b in rows[li_] for nid in b]
        if len(spines) > 1 and leaves:
            lo_, hi_ = min(x[n] for n in leaves), max(x[n] for n in leaves)
            span = max(hi_ - lo_, (len(spines) - 1) * GAP_X)
            mid_ = (lo_ + hi_) / 2
            step = span / len(spines)
            for k, nid in enumerate(spines):
                x[nid] = mid_ - span / 2 + step * (k + 0.5)

    pos = {}
    for ri, r in enumerate(rows):
        for b in r:
            for nid in b:
                pos[nid] = (x[nid], ri * GAP_Y)
    if lay.get("direction") == "LR":
        pos = {k: (v[1] * 1.25, v[0] * 0.8) for k, v in pos.items()}
    else:
        # top-to-bottom drawings come out tall and narrow; spread them sideways (up to 2x)
        # towards the canvas shape so the text isn't shrunk to fit a 16:9 frame
        cw, ch = CANVAS[spec.get("meta", {}).get("canvas", "16:9")] if spec.get("meta", {}).get("canvas") in CANVAS \
            else CANVAS["16:9"]
        xs = [v[0] for v in pos.values()]
        ys = [v[1] for v in pos.values()]
        width, height = (max(xs) - min(xs)) or 1, (max(ys) - min(ys)) or 1
        want = 0.85 * (cw / ch) * height  # leave room for title and legend
        if width < want:
            k = min(2.0, want / width)
            pos = {n: (v[0] * k, v[1]) for n, v in pos.items()}
    return pos


def layout_circle(spec, nodes, adj, hub=None):
    ids = [n["id"] for n in spec["nodes"]]
    if hub:
        rest = [i for i in ids if i != hub]
        r = max(2.2 * U, len(rest) * GAP_X / math.pi)
        pos = {hub: (0, 0)}
        span = math.pi if len(rest) <= 5 else 2 * math.pi
        start = math.pi if span == math.pi else -math.pi / 2
        for k, nid in enumerate(rest):
            a = start + span * (k + (0.5 if span == math.pi else 0)) / len(rest)
            pos[nid] = (r * math.cos(a), -r * math.sin(a) if span == math.pi else r * math.sin(a))
        return pos
    r = max(2 * U, len(ids) * GAP_X / (2 * math.pi))
    return {nid: (r * math.cos(-math.pi / 2 + 2 * math.pi * k / len(ids)),
                  r * math.sin(-math.pi / 2 + 2 * math.pi * k / len(ids))) for k, nid in enumerate(ids)}


def layout_zones(spec, nodes, adj):
    """Firewall(s) in the centre column, first zone on the left, other zones stacked on the right."""
    zones = [g["id"] for g in spec.get("groups", []) if g["kind"] == "zone"]
    members = {z: [n["id"] for n in spec["nodes"] if n.get("group") == z] for z in zones}
    zoned = {nid for z in zones for nid in members[z]}
    boundary = [n["id"] for n in spec["nodes"] if n["id"] not in zoned]
    pos = {}
    for k, nid in enumerate(boundary):
        pos[nid] = (0, (k - (len(boundary) - 1) / 2) * GAP_Y)
    if zones:
        left = members[zones[0]]
        for k, nid in enumerate(left):
            pos[nid] = (-2.6 * U, (k - (len(left) - 1) / 2) * GAP_Y)
        right = zones[1:]
        total = len(right)
        for zi, z in enumerate(right):
            y = (zi - (total - 1) / 2) * GAP_Y * 1.35
            for k, nid in enumerate(members[z]):
                pos[nid] = (2.6 * U + k * GAP_X, y)
    if spec.get("layout", {}).get("direction") == "TB":
        pos = {k: (v[1], v[0] * 0.75) for k, v in pos.items()}
    return pos


def compute_positions(spec):
    nodes = {n["id"]: n for n in spec["nodes"]}
    adj = build_adjacency(spec)
    style = spec.get("layout", {}).get("style", "hierarchical")
    if style == "manual":
        pos = {}
    elif style in ("hierarchical", "spine-leaf"):
        pos = layout_layered(spec, nodes, adj)
    elif style == "hub-spoke":
        hub = max(adj, key=lambda k: len(adj[k]))
        pos = layout_circle(spec, nodes, adj, hub=hub)
    elif style in ("ring", "mesh"):
        pos = layout_circle(spec, nodes, adj)
    elif style == "zones":
        pos = layout_zones(spec, nodes, adj)
    else:
        pos = layout_layered(spec, nodes, adj)
    for n in spec["nodes"]:  # explicit pos always wins
        if "pos" in n:
            pos[n["id"]] = (n["pos"][0] * U, n["pos"][1] * U)
    return pos


# ---------------------------------------------------------------- state
HA_ROLE_STATE = {"primary": "active", "active": "active", "secondary": "standby", "standby": "standby"}
BOTH_FORWARD = {"switch-l2", "switch-l3", "fex"}   # vPC/MLAG/stack peers: primary/secondary is a
                                                  # control-plane role, both forward -> no halo


def ha_base_state(spec):
    """Base (scene-less) drawing: active-passive roles shown as halos, so a static diagram tells
    which unit is active. Switch pairs only with an explicit active/standby role. Scenes set
    their own states explicitly."""
    out = {}
    for n in spec.get("nodes", []):
        role = n.get("ha", {}).get("role")
        if role not in HA_ROLE_STATE:
            continue
        if n.get("type") in BOTH_FORWARD and role in ("primary", "secondary"):
            continue
        out[n["id"]] = HA_ROLE_STATE[role]
    return out


def scene_state(spec, scene_id, ha_halos=True):
    state = {}
    if not scene_id:
        return ha_base_state(spec) if ha_halos else state
    ids = [s["id"] for s in spec.get("scenes", [])]
    if scene_id not in ids:
        raise SystemExit(f"unknown scene '{scene_id}' (have: {', '.join(ids) or 'none'})")
    for s in spec["scenes"]:
        for c in s.get("changes", []):
            state[c["target"]] = c["state"]
        if s["id"] == scene_id:
            break
    return state


# ---------------------------------------------------------------- drawing
def vlan_text(vlans):
    """[10, 11, 12, 20] -> "VLAN 10-12,20"."""
    v = sorted(set(int(x) for x in vlans))
    out, i = [], 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[j + 1] == v[j] + 1:
            j += 1
        out.append(f"{v[i]}-{v[j]}" if j - i >= 2 else ",".join(str(x) for x in v[i:j + 1]))
        i = j + 1
    return ("VLAN " if len(v) == 1 else "VLANs ") + ",".join(out)


def link_text(l):
    """Mid-link text shared by all renderers: label, VLANs, speed."""
    return " · ".join(t for t in (l.get("label"), vlan_text(l["vlan"]) if l.get("vlan") else None,
                                  l.get("speed")) if t)


class Box:
    def __init__(self, x0, y0, x1, y1, owner=""):
        self.x0, self.y0, self.x1, self.y1, self.owner = x0, y0, x1, y1, owner

    def hit(self, o, pad=2):
        return not (self.x1 + pad <= o.x0 or o.x1 + pad <= self.x0 or self.y1 + pad <= o.y0 or o.y1 + pad <= self.y0)


def node_label_lines(n, mode):
    lines = [(n["label"], 16, True)]
    if mode in ("hostname+ip", "full") and n.get("sublabel"):
        lines.append((n["sublabel"], 13, False))
    if mode == "full" and n.get("model"):
        lines.append((n["model"], 12, False))
    return lines


def icon_px(n):
    """Icon box size for a node: spec `size` wins, else the type's relative scale."""
    if n.get("size") in SIZE_SCALE:
        return round(ICON * SIZE_SCALE[n["size"]])
    return round(ICON * TYPE_SCALE.get(n.get("type"), 1.0))


def node_box(x, y, lines, s=ICON, ih=None):
    """Icon (s wide, ih tall; square when ih is None) plus the label lines under it."""
    ih = s if ih is None else ih
    w = max([s] + [text_w(t, sz, b) for t, sz, b in lines])
    h = ih / 2 + 10 + sum(sz + 4 for _, sz, _ in lines)
    return Box(x - w / 2, y - ih / 2, x + w / 2, y + h)


def down_pill(C, x, y):
    """Red 'DOWN' pill centred at (x, y): the down marker, drawn beside the icon, never on it."""
    return (f'<rect x="{x - 27:.1f}" y="{y - 11:.1f}" width="54" height="22" rx="11" fill="{C["red"]}"/>'
            f'<text x="{x:.1f}" y="{y + 4.5:.1f}" text-anchor="middle" font-size="12" font-weight="700" '
            f'letter-spacing="0.8" fill="#FFFFFF">DOWN</text>')


def exit_dist(box, cx, cy, dx, dy, pad=6):
    """Distance from (cx, cy) along (dx, dy) to the edge of box (+pad): where a link may start."""
    ts = []
    if dx > 1e-6:
        ts.append((box.x1 + pad - cx) / dx)
    elif dx < -1e-6:
        ts.append((box.x0 - pad - cx) / dx)
    if dy > 1e-6:
        ts.append((box.y1 + pad - cy) / dy)
    elif dy < -1e-6:
        ts.append((box.y0 - pad - cy) / dy)
    return max(CLIP_R * 0.85, min(ts)) if ts else CLIP_R


def seg_hits_box(x1, y1, x2, y2, bx):
    """Does the segment (x1, y1)-(x2, y2) touch the box?"""
    if max(x1, x2) < bx.x0 or min(x1, x2) > bx.x1 or max(y1, y2) < bx.y0 or min(y1, y2) > bx.y1:
        return False

    def side(px_, py_):
        return (x2 - x1) * (py_ - y1) - (y2 - y1) * (px_ - x1)
    s_ = [side(bx.x0, bx.y0), side(bx.x1, bx.y0), side(bx.x0, bx.y1), side(bx.x1, bx.y1)]
    return not (all(v > 0 for v in s_) or all(v < 0 for v in s_))


DETOUR_PAD = 8      # clearance kept between a link and a node box it bends around


def detour(sx, sy, ex, ey, boxes, pad=DETOUR_PAD):
    """Waypoints [w1, w2] that take the link s->e around every box it would cross, or None when
    the straight line is clear. The detour runs parallel to the line, offset to one side just far
    enough to clear the boxes (plus pad), with sloped legs in and out. Both sides are tried: fewer
    hits wins, then the smaller offset, then the side towards the top (then the left)."""
    grown = [Box(b.x0 - pad, b.y0 - pad, b.x1 + pad, b.y1 + pad, b.owner) for b in boxes]
    block = [b for b in grown if seg_hits_box(sx, sy, ex, ey, b)]
    if not block:
        return None
    ln = math.hypot(ex - sx, ey - sy) or 1
    ux, uy = (ex - sx) / ln, (ey - sy) / ln
    best = None
    for sgn in (1, -1):
        nx, ny = -uy * sgn, ux * sgn
        rank = (0 if ny < -1e-9 or (abs(ny) <= 1e-9 and nx < 0) else 1)
        hit_set = list(block)
        for _ in range(4):
            corners = [(c[0] - sx, c[1] - sy) for b in hit_set for c in
                       ((b.x0, b.y0), (b.x1, b.y0), (b.x0, b.y1), (b.x1, b.y1))]
            ts = [cx * ux + cy * uy for cx, cy in corners]
            h = max(18.0, max(cx * nx + cy * ny for cx, cy in corners) + 2)
            run = 0.6 * h                                    # sloped legs: lean, not vertical
            t0 = max(min(ts) - run, min(ln * 0.18, 40))
            t1 = min(max(ts) + run, ln - min(ln * 0.18, 40))
            if t1 <= t0:
                t0 = t1 = (min(ts) + max(ts)) / 2
            w = [(sx + ux * t0 + nx * h, sy + uy * t0 + ny * h), (sx + ux * t1 + nx * h, sy + uy * t1 + ny * h)]
            pts = [(sx, sy), *w, (ex, ey)]
            hits = [b for b in grown if any(seg_hits_box(*p, *q, b) for p, q in zip(pts, pts[1:]))]
            if not hits or all(b in hit_set for b in hits):
                break
            hit_set = hit_set + [b for b in hits if b not in hit_set]
        cand = (len(hits), round(h, 3), rank, w)
        if best is None or cand[:3] < best[:3]:
            best = cand
    return best[3]


def poly_at(pts, t):
    """Point at fraction t of the polyline's length, with the unit direction of its segment."""
    lens = [math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:])]
    goal, acc = t * sum(lens), 0.0
    for (p, q), ln in zip(zip(pts, pts[1:]), lens):
        if acc + ln >= goal and ln:
            f = (goal - acc) / ln
            return p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f, *unit(*p, *q)
        acc += ln
    return (*pts[-1], *unit(*pts[-2], *pts[-1]))


def poly_d(pts, ox=0.0, oy=0.0):
    return "M" + " L".join(f"{x + ox:.1f},{y + oy:.1f}" for x, y in pts)


def detour_svg(pts, kind, members, col, width, dash_attr, opacity, medium=None):
    """A detoured link (start, waypoints, end) in the same styles as a straight one: LAG members
    side by side with the bundle ellipse, the WAN zigzag on the middle leg, any dash."""
    out = []
    join = ' stroke-linejoin="round"'
    if kind in ("lag", "vpc-peer") and members > 1:
        spread = 4 if kind == "lag" else 5
        _, _, ux, uy = poly_at(pts, 0.5)
        for m in range(members):
            o = (m - (members - 1) / 2) * spread
            out.append(f'<path d="{poly_d(pts, -uy * o, ux * o)}" fill="none" stroke="{col}" '
                       f'stroke-width="{width}"{join}{opacity}/>')
        if kind == "lag":
            cx, cy, ux, uy = poly_at(pts, 0.62)
            ang = math.degrees(math.atan2(uy, ux)) + 90
            out.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{members * 3 + 5}" ry="5" fill="none" '
                       f'stroke="{col}" stroke-width="1.5" transform="rotate({ang:.1f} {cx:.1f} {cy:.1f})"/>')
        return out
    if kind == "wan" or medium == "microwave":
        (w1x, w1y), (w2x, w2y) = pts[1], pts[-2]
        ux, uy = unit(w1x, w1y, w2x, w2y)
        px, py, j = -uy, ux, 9
        m1 = (w1x + (w2x - w1x) * 0.38, w1y + (w2y - w1y) * 0.38)
        m2 = (w1x + (w2x - w1x) * 0.62, w1y + (w2y - w1y) * 0.62)
        pts = [*pts[:2], m1, (m1[0] + px * j, m1[1] + py * j), (m2[0] - px * j, m2[1] - py * j), m2, *pts[-2:]]
        if medium == "microwave" and not dash_attr:
            dash_attr = ' stroke-dasharray="7 4"'
    out.append(f'<path d="{poly_d(pts)}" fill="none" stroke="{col}" stroke-width="{width}"{join}'
               f'{dash_attr}{opacity}/>')
    return out


def unit(ax, ay, bx, by):
    d = math.hypot(bx - ax, by - ay) or 1
    return (bx - ax) / d, (by - ay) / d


def wrap(text, width_px, size):
    """Greedy word wrap using the same width estimate as the rest of the renderer."""
    out = []
    for para in str(text).split("\n"):
        line = ""
        for word in para.split():
            cand = (line + " " + word).strip()
            if line and text_w(cand, size) > width_px:
                out.append(line)
                line = word
            else:
                line = cand
        out.append(line)
    return out


def draw_annotation(an, C, anchor_box, fallback_xy):
    """Note panel or table beside its anchor. Returns (svg strings, Box, geometry dict)."""
    col = C.get(an.get("color") or "slate", an.get("color") or C["slate"])
    pad, title_sz, body_sz, row_h = 14, 14, 13, 24
    title = an.get("title", "")
    if an["kind"] == "note":
        width = max(an.get("width", 360), text_w(title.upper(), title_sz, True) + 2 * pad + 8)
        lines = wrap(an.get("text", ""), width - 2 * pad, body_sz)
        h = pad + (22 if title else 0) + len(lines) * 19 + pad - 4
        cols = []
    else:
        header = [str(c) for c in an.get("header", [])]
        rows = [[str(c) for c in r] for r in an.get("rows", [])]
        ncol = max([len(header)] + [len(r) for r in rows])
        cols = [max([text_w(header[i], body_sz, True) if i < len(header) else 0] +
                    [text_w(r[i], body_sz) for r in rows if i < len(r)]) + 22 for i in range(ncol)]
        width = max(sum(cols) + 2 * pad, text_w(title.upper(), title_sz, True) + 2 * pad + 8)
        h = pad + (22 if title else 0) + (row_h if header else 0) + len(rows) * row_h + pad - 6
    # placement
    side = an.get("side", "right")
    if anchor_box is not None:
        b = anchor_box
        if side == "right":
            x0, y0 = b.x1 + 28, b.y0
        elif side == "left":
            x0, y0 = b.x0 - 28 - width, b.y0
        elif side == "above":
            x0, y0 = (b.x0 + b.x1) / 2 - width / 2, b.y0 - 28 - h
        else:
            x0, y0 = (b.x0 + b.x1) / 2 - width / 2, b.y1 + 28
    else:
        x0, y0 = fallback_xy
    svg = [f'<rect x="{x0:.1f}" y="{y0:.1f}" width="{width:.1f}" height="{h:.1f}" rx="10" fill="{C["bg"]}" '
           f'stroke="{col}" stroke-width="1.5"/>',
           f'<rect x="{x0:.1f}" y="{y0:.1f}" width="5" height="{h:.1f}" rx="2.5" fill="{col}"/>']
    y = y0 + pad
    if title:
        svg.append(f'<text x="{x0 + pad:.1f}" y="{y + 13:.1f}" font-size="{title_sz}" font-weight="600" '
                   f'letter-spacing="0.4" fill="{col}">{esc(title.upper())}</text>')
        y += 22
    if an["kind"] == "note":
        for ln in lines:
            svg.append(f'<text x="{x0 + pad:.1f}" y="{y + 13:.1f}" font-size="{body_sz}" fill="{C["ink"]}">{esc(ln)}</text>')
            y += 19
    else:
        hl = set(an.get("highlight", []))
        if header:
            xx = x0 + pad
            for i, c in enumerate(header):
                svg.append(f'<text x="{xx + 4:.1f}" y="{y + 16:.1f}" font-size="{body_sz}" font-weight="600" '
                           f'fill="{C["muted"]}">{esc(c)}</text>')
                xx += cols[i]
            y += row_h
            svg.append(f'<line x1="{x0 + pad:.1f}" y1="{y - 3:.1f}" x2="{x0 + width - pad:.1f}" y2="{y - 3:.1f}" '
                       f'stroke="{C["muted"]}" stroke-opacity="0.5"/>')
        row_tops = []
        for ri, r in enumerate(rows):
            row_tops.append(y - 1)
            if ri in hl:
                svg.append(f'<rect x="{x0 + pad - 4:.1f}" y="{y - 1:.1f}" width="{width - 2 * pad + 8:.1f}" '
                           f'height="{row_h - 2}" rx="4" fill="{col}" fill-opacity="0.14"/>')
            xx = x0 + pad
            for i, c in enumerate(r):
                svg.append(f'<text x="{xx + 4:.1f}" y="{y + 16:.1f}" font-size="{body_sz}" '
                           f'fill="{C["ink"]}">{esc(c)}</text>')
                xx += cols[i] if i < len(cols) else 0
            y += row_h
    box = Box(x0, y0, x0 + width, y0 + h, f"note {an['id']}")
    geom = {"x0": x0, "y0": y0, "x1": x0 + width, "y1": y0 + h, "color": col,
            "row_x": x0 + pad - 4, "row_w": width - 2 * pad + 8, "row_h": row_h - 2,
            "row_tops": row_tops if an["kind"] == "table" else []}
    return svg, box, geom


def place_annotation(an, C, anchor, xy, obstacles):
    """Draw an annotation on the requested side; if it would cover nodes or groups, try the
    other sides, then fall back to below the whole drawing."""
    if anchor is None:
        return draw_annotation(an, C, None, xy)
    first = an.get("side", "right")
    for side in [first] + [s for s in ("right", "below", "left", "above") if s != first]:
        trial = dict(an, side=side)
        parts, box, geom = draw_annotation(trial, C, anchor, xy)
        if not any(box.hit(o, pad=8) for o in obstacles if o is not anchor):
            return parts, box, geom
    low = max(o.y1 for o in obstacles) + 30
    left = min(o.x0 for o in obstacles)
    return draw_annotation(dict(an, side="below"), C, None, (left, low))


def render(spec, scene_id=None, layers=None, legend_states=(), reserve_bottom=0, byline_note=None, ha_halos=True,
           byline_date=None):
    """Draw the spec. `layers` (used by render_anim_svg) may hold lists of SVG strings under
    "under_nodes", "over_nodes", "top" and a CSS string under "css"."""
    layers = layers or {}
    iconlib.apply_vendor_labels(spec)
    meta = spec["meta"]
    C = THEMES[meta.get("theme", "light")]
    mode = meta.get("labels", "hostname+ip")
    nodes = {n["id"]: n for n in spec["nodes"]}
    links = spec.get("links", [])
    pos = compute_positions(spec)
    state = scene_state(spec, scene_id, ha_halos)
    order = spec

    back, mid, front, labels = [], [], [], []   # draw layers
    label_boxes, warnings = [], []
    used_links, used_states, used_sets = set(), set(legend_states), set()
    link_geom = {}
    pending_mid = []
    # many ported links leaving one node at close angles (a spine): stagger their port labels
    # along the link so they don't stack
    port_stagger, fan = {}, defaultdict(list)
    for l in links:
        if l.get("kind") == "tunnel":
            continue
        for end, oth in (("a", "b"), ("b", "a")):
            if l[end].get("port") and l[oth]["node"] in pos and l[end]["node"] in pos:
                (x0_, y0_), (x1_, y1_) = pos[l[end]["node"]], pos[l[oth]["node"]]
                fan[l[end]["node"]].append((math.atan2(y1_ - y0_, x1_ - x0_), l["id"], end,
                                            math.hypot(x1_ - x0_, y1_ - y0_)))
    for nid_, items in fan.items():
        if len(items) >= 4:
            items.sort()
            for k, (ang, lid, end, ln) in enumerate(items):   # never past ~30% of the link
                port_stagger[(lid, end)] = min((k if len(items) >= 5 else k % 2) * 22, max(0, 0.3 * ln - 90))

    # ---- node label boxes (needed for groups and overlap checks)
    ient = {nid: resolve_icon(n, spec) for nid, n in nodes.items()}
    idim = {nid: icon_dims(n, ient[nid]) for nid, n in nodes.items()}
    isz = {nid: max(idim[nid]) for nid in nodes}
    nbox = {nid: node_box(*pos[nid], node_label_lines(n, mode), *idim[nid]) for nid, n in nodes.items()}

    # ---- groups (children before parents so parents can wrap them)
    groups = {g["id"]: g for g in spec.get("groups", [])}
    depth = {}

    def gdepth(gid):
        if gid not in depth:
            p = groups[gid].get("parent")
            depth[gid] = 0 if not p else gdepth(p) + 1
        return depth[gid]

    grect, color_k, group_color = {}, 0, {}
    for gid in sorted(groups, key=gdepth, reverse=True):
        members = [nbox[nid] for nid, n in nodes.items() if n.get("group") == gid]
        members += [grect[c] for c in groups if groups[c].get("parent") == gid and c in grect]
        if not members:
            continue
        pad = 22
        r = Box(min(b.x0 for b in members) - pad, min(b.y0 for b in members) - pad - 44,
                max(b.x1 for b in members) + pad, max(b.y1 for b in members) + pad, gid)
        title_w = text_w(groups[gid]["label"].upper(), 14.5, True) + 36
        if r.x1 - r.x0 < title_w:  # widen a narrow group so its title stays inside
            grow = (title_w - (r.x1 - r.x0)) / 2
            r.x0, r.x1 = r.x0 - grow, r.x1 + grow
        grect[gid] = r
    for gid in sorted(grect, key=gdepth):
        g, r = groups[gid], grect[gid]
        tok = g.get("color")
        if not tok:
            tok = "slate" if g["kind"] in ("ha", "site", "datacenter", "rack", "region", "cloud") else \
                GROUP_COLOR_ORDER[color_k % len(GROUP_COLOR_ORDER)]
            if g["kind"] not in ("ha", "site", "datacenter", "rack", "region", "cloud"):
                color_k += 1
        col = C.get(tok, tok)
        group_color[gid] = col
        dash = ' stroke-dasharray="6 4"' if g["kind"] == "ha" else ""
        back.append(f'<rect x="{r.x0:.1f}" y="{r.y0:.1f}" width="{r.x1 - r.x0:.1f}" height="{r.y1 - r.y0:.1f}" '
                    f'rx="12" fill="{col}" fill-opacity="0.06" stroke="{col}" stroke-opacity="0.45" '
                    f'stroke-width="1.5"{dash}/>')
        label_boxes.append(Box(r.x0 + 12, r.y0 + 6, r.x0 + 12 + text_w(g["label"].upper(), 14.5, True) + 8,
                               r.y0 + 23, f"group {gid}"))
        labels.append(f'<text x="{r.x0 + 12:.1f}" y="{r.y0 + 19:.1f}" font-size="14.5" font-weight="600" '
                      f'letter-spacing="0.6" fill="{col}" class="halo">{esc(g["label"].upper())}</text>')

    # ---- links
    pair_count, pair_seen = {}, {}
    for l in links:
        if l["kind"] != "tunnel":
            k = frozenset((l["a"]["node"], l["b"]["node"]))
            pair_count[k] = pair_count.get(k, 0) + 1

    for l in links:
        kind = l["kind"]
        used_links.add(kind)
        a, b = l["a"]["node"], l["b"]["node"]
        st = state.get(l["id"], "up")
        if st != "up":
            used_states.add(st)
        if kind == "tunnel":
            # sleeve along the underlay chain
            chain = [a]
            over = {x["id"]: x for x in links}
            remaining = [over[u] for u in l.get("tunnel", {}).get("over", []) if u in over]
            while remaining:
                for u in remaining:
                    ends = (u["a"]["node"], u["b"]["node"])
                    if chain[-1] in ends:
                        chain.append(ends[1] if ends[0] == chain[-1] else ends[0])
                        remaining.remove(u)
                        break
                else:
                    break
            if chain[-1] != b:
                chain.append(b)
            link_geom[l["id"]] = {"tunnel": True, "chain": chain}
            col = C[l.get("color") or TUNNEL_COLORS.get(l.get("tunnel", {}).get("type"), "violet")]
            pts = " ".join(f"{pos[n][0]:.1f},{pos[n][1]:.1f}" for n in chain)
            back.append(f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-opacity="0.22" '
                        f'stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>')
            mx, my = pos[chain[len(chain) // 2]] if len(chain) > 2 else (
                (pos[a][0] + pos[b][0]) / 2, (pos[a][1] + pos[b][1]) / 2)
            ttype = l.get("tunnel", {}).get("type", "tunnel").upper().replace("IPSEC", "IPsec")
            labels.append(f'<text x="{mx:.1f}" y="{my - 52:.1f}" text-anchor="middle" font-size="12" '
                          f'font-weight="600" fill="{col}" class="halo">{esc(l.get("label") or ttype + " tunnel")}</text>')
            continue

        (ax, ay), (bx, by) = pos[a], pos[b]
        ux, uy = unit(ax, ay, bx, by)
        px, py = -uy, ux                                   # perpendicular
        k = frozenset((a, b))
        idx = pair_seen.get(k, 0)
        pair_seen[k] = idx + 1
        step = 22 if any(x["kind"] in ("lag", "vpc-peer") for x in links
                         if x["kind"] != "tunnel" and frozenset((x["a"]["node"], x["b"]["node"])) == k) else 14
        off = (idx - (pair_count[k] - 1) / 2) * step
        if a > b:                                          # keep offsets stable regardless of direction
            off = -off
        ra = exit_dist(nbox[a], ax, ay, ux, uy)
        rb = exit_dist(nbox[b], bx, by, -ux, -uy)
        sx, sy = ax + ux * ra + px * off, ay + uy * ra + py * off
        ex, ey = bx - ux * rb + px * off, by - uy * rb + py * off
        # a straight link never runs through another node's box: bend it around (via waypoints)
        via = detour(sx, sy, ex, ey, [nbox[k] for k in nbox if k not in (a, b)])
        if via:
            ua = unit(ax, ay, *via[0])
            ub = unit(bx, by, *via[1])
            ra = exit_dist(nbox[a], ax, ay, *ua)
            rb = exit_dist(nbox[b], bx, by, *ub)
            sx, sy = ax + ua[0] * ra, ay + ua[1] * ra
            ex, ey = bx + ub[0] * rb, by + ub[1] * rb
        pts = [(sx, sy), *(via or []), (ex, ey)]
        link_geom[l["id"]] = {"a": a, "b": b, "sx": sx, "sy": sy, "ex": ex, "ey": ey,
                              "ux": ux, "uy": uy, "px": px, "py": py, "kind": kind}
        if via:
            link_geom[l["id"]]["via"] = [list(w) for w in via]

        col = C[l["color"]] if l.get("color") in C else (l.get("color") or C["ink"])
        width, dash = 2, ""
        if kind in ("vpc-keepalive", "ha-heartbeat"):
            col, width, dash = C["muted"], 1.5, "4 3"
        elif kind == "wireless":
            width, dash = 1.5, "2 4"
        elif kind == "logical":
            width, dash = 1.5, "6 4"
        elif kind == "mgmt":
            col, width, dash = C["muted"], 1, "1 3"
        if st == "cut":
            col = C["red"]
        elif st == "degraded":
            col = C["amber"]
        elif st == "blocked":
            col = C["red"]
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        opacity = ' stroke-opacity="0.55"' if st == "cut" else ""

        members = l.get("members", 2 if kind == "vpc-peer" else 1)
        if via:
            mid.extend(detour_svg(pts, kind, members, col, width, dash_attr, opacity, l.get("medium")))
        elif kind in ("lag", "vpc-peer") and members > 1:
            spread = 4 if kind == "lag" else 5
            for m in range(members):
                o = (m - (members - 1) / 2) * spread
                mid.append(f'<line x1="{sx + px * o:.1f}" y1="{sy + py * o:.1f}" x2="{ex + px * o:.1f}" '
                           f'y2="{ey + py * o:.1f}" stroke="{col}" stroke-width="{width}"{opacity}/>')
            if kind == "lag":  # bundle ellipse near a-end
                cx, cy = sx + (ex - sx) * 0.62, sy + (ey - sy) * 0.62
                ang = math.degrees(math.atan2(uy, ux)) + 90
                mid.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{members * 3 + 5}" ry="5" fill="none" '
                           f'stroke="{col}" stroke-width="1.5" transform="rotate({ang:.1f} {cx:.1f} {cy:.1f})"/>')
        elif kind == "wan" or l.get("medium") == "microwave":
            m1 = (sx + (ex - sx) * 0.44, sy + (ey - sy) * 0.44)
            m2 = (sx + (ex - sx) * 0.56, sy + (ey - sy) * 0.56)
            j = 9
            d = (f"M{sx:.1f},{sy:.1f} L{m1[0]:.1f},{m1[1]:.1f} L{m1[0] + px * j:.1f},{m1[1] + py * j:.1f} "
                 f"L{m2[0] - px * j:.1f},{m2[1] - py * j:.1f} L{m2[0]:.1f},{m2[1]:.1f} L{ex:.1f},{ey:.1f}")
            mw = l.get("medium") == "microwave"
            mw_dash = ' stroke-dasharray="7 4"' if mw and not dash else dash_attr
            mid.append(f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{width}" '
                       f'stroke-linejoin="round"{mw_dash}{opacity}/>')
        else:
            mid.append(f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="{col}" '
                       f'stroke-width="{width}"{dash_attr}{opacity}/>')

        mx, my = (sx + ex) / 2, (sy + ey) / 2
        if via:                                            # marks sit on the middle leg
            mx, my, ux, uy = poly_at(pts, 0.5)
            px, py = -uy, ux
        if l.get("medium") == "fiber":
            mid.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="3.5" fill="{C["bg"]}" stroke="{col}" stroke-width="1.5"/>')
        if st in ("cut", "blocked"):
            label_boxes.append(Box(mx - 9, my - 9, mx + 9, my + 9, f"mark {l['id']}"))
        if st == "cut":  # two slashes across the link
            for o in (-5, 5):
                cx, cy = mx + ux * o, my + uy * o
                front.append(f'<line x1="{cx + px * 9 - ux * 4:.1f}" y1="{cy + py * 9 - uy * 4:.1f}" '
                             f'x2="{cx - px * 9 + ux * 4:.1f}" y2="{cy - py * 9 + uy * 4:.1f}" '
                             f'stroke="{C["red"]}" stroke-width="3" stroke-linecap="round"/>')
        if st == "blocked":
            front.append(f'<rect x="{mx - 7:.1f}" y="{my - 7:.1f}" width="14" height="14" rx="3" fill="{C["red"]}"/>')

        # mid-link text is placed after every link is drawn (it must avoid all of them)
        if link_text(l):
            pending_mid.append(dict(l=l, sx=sx, sy=sy, ex=ex, ey=ey, ux=ux, uy=uy, px=px, py=py, off=off, a=a, b=b,
                                    pts=pts if via else None))

        # interface names near each end
        for end, (ox, oy), sgn, rr in (("a", (ax, ay), 1, ra), ("b", (bx, by), -1, rb)):
            port = l[end].get("port")
            if not port:
                continue
            if via:                                        # along the end's own leg
                dx_, dy_ = ua if end == "a" else ub
                d = rr + 10 + abs(dx_) * text_w(port, 11.5) / 2 + abs(dy_) * 9 + port_stagger.get((l["id"], end), 0)
                tx = ox + dx_ * d - dy_ * 9 * sgn
                ty = oy + dy_ * d + dx_ * 9 * sgn
            else:
                d = rr + 10 + abs(ux) * text_w(port, 11.5) / 2 + abs(uy) * 9 + port_stagger.get((l["id"], end), 0)
                tx = ox + ux * sgn * d + px * (off + 9)
                ty = oy + uy * sgn * d + py * (off + 9)
            labels.append(f'<text x="{tx:.1f}" y="{ty + 3.5:.1f}" text-anchor="middle" font-size="11.5" '
                          f'fill="{C["label"]}" class="halo">{esc(port)}</text>')
            w = text_w(port, 11.5)
            label_boxes.append(Box(tx - w / 2, ty - 6, tx + w / 2, ty + 6, f"port {l['id']}.{end}"))

    # ---- mid-link text: label, VLANs, speed. Slid along its link (label_pos, or automatically)
    # to the first spot that hits no label, icon or other link; else the spot with fewest hits.
    segs = {}
    for lid, g in link_geom.items():
        if "sx" in g:
            pl = [(g["sx"], g["sy"]), *map(tuple, g.get("via", [])), (g["ex"], g["ey"])]
            segs[lid] = [(*p_, *q_) for p_, q_ in zip(pl, pl[1:])]
    for pm in pending_mid:
        l, sx, sy, ex, ey = pm["l"], pm["sx"], pm["sy"], pm["ex"], pm["ey"]
        ux, uy, px, py, off = pm["ux"], pm["uy"], pm["px"], pm["py"], pm["off"]
        mtxt = link_text(l)
        w = text_w(mtxt, 12.5)

        def at(tpos, ux=ux, uy=uy, px=px, py=py):
            if pm["pts"]:                                  # detoured: along the polyline
                cx_, cy_, ux, uy = poly_at(pm["pts"], tpos)
                px, py = -uy, ux
            else:
                cx_, cy_ = sx + (ex - sx) * tpos, sy + (ey - sy) * tpos
            if abs(uy) < 0.3:  # horizontal-ish: centre above the line
                tx_, ty_, an_ = cx_, cy_ - 10 + (off if off < 0 else 0), "middle"
            else:
                tx_, ty_ = cx_ + px * (12 + abs(off)), cy_ + py * (12 + abs(off))
                an_ = "start" if px >= -0.2 else "end"
            bx_ = tx_ - (w / 2 if an_ == "middle" else (w if an_ == "end" else 0))
            return tx_, ty_, an_, Box(bx_, ty_ - 7, bx_ + w, ty_ + 6, f"link {l['id']}")

        tries = [float(l["label_pos"])] if "label_pos" in l else [0.5, 0.4, 0.6, 0.32, 0.68, 0.25, 0.75]
        boxes = label_boxes + [nbox[k] for k in nbox if k not in (pm["a"], pm["b"])]
        best = None
        for tp in tries:
            cand = at(tp)
            hits = sum(cand[3].hit(o) for o in boxes) * 3 + sum(
                seg_hits_box(*sg, cand[3]) for lid, ss in segs.items() if lid != l["id"] for sg in ss)
            if best is None or hits < best[0]:
                best = (hits, tp, cand)
            if hits == 0:
                break
        _, tp, (tx, ty, anchor, box) = best
        link_geom[l["id"]]["label_t"] = tp
        labels.append(f'<text x="{tx:.1f}" y="{ty + 4:.1f}" text-anchor="{anchor}" font-size="12.5" '
                      f'fill="{C["label_muted"]}" class="halo">{esc(mtxt)}</text>')
        label_boxes.append(box)

    # ---- nodes
    for nid, n in nodes.items():
        x, y = pos[nid]
        W_, H_ = idim[nid]
        st = state.get(nid, "up")
        if st != "up":
            used_states.add(st)
        entry = ient[nid]
        halo = {"active": "green", "standby": "amber", "degraded": "amber", "down": "red"}.get(st)
        if halo:
            hd = ' stroke-dasharray="5 4"' if st == "degraded" else ""
            front.append(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="{W_ / 2 + 10}" ry="{H_ / 2 + 10}" fill="{C[halo]}" '
                         f'fill-opacity="0.10" stroke="{C[halo]}" stroke-width="{4 if st == "down" else 3}"{hd}/>')
        if entry:
            used_sets.add(entry["id"].split("/")[0])
            if not entry.get("alterable") and not entry.get("dark_ok") and meta.get("theme") == "dark":
                front.append(f'<rect x="{x - W_ / 2 - 6:.1f}" y="{y - H_ / 2 - 6:.1f}" width="{W_ + 12}" '
                             f'height="{H_ + 12}" rx="10" fill="{C["plate"]}"/>')
            elif entry.get("alterable"):  # opaque backing so links behind line-art icons don't show through
                front.append(f'<rect x="{x - W_ / 2:.1f}" y="{y - H_ / 2:.1f}" width="{W_}" height="{H_}" '
                             f'rx="8" fill="{C["bg"]}"/>')
            front.append(f'<image x="{x - W_ / 2:.1f}" y="{y - H_ / 2:.1f}" width="{W_}" height="{H_}" '
                         f'href="{icon_data_uri(entry, C["ink"])}"/>')
        else:
            short = n["type"].upper() if len(n["type"]) <= 5 else n["type"]
            front.append(f'<rect x="{x - W_ / 2:.1f}" y="{y - H_ / 2:.1f}" width="{W_}" height="{H_}" '
                         f'rx="10" fill="{C["bg"]}" stroke="{C["ink"]}" stroke-width="2"/>')
            front.append(f'<text x="{x:.1f}" y="{y + 5:.1f}" text-anchor="middle" font-size="14" font-weight="700" '
                         f'fill="{C["ink"]}">{esc(short)}</text>')
        if st == "down":
            front.append(down_pill(C, x, y - H_ / 2 - 12))
        ty = y + H_ / 2 + 18
        for t, size, bold in node_label_lines(n, mode):
            weight = ' font-weight="600"' if bold else ""
            fill = C["label"] if bold else C["label_muted"]
            labels.append(f'<text x="{x:.1f}" y="{ty:.1f}" text-anchor="middle" font-size="{size}"{weight} '
                          f'fill="{fill}" class="halo">{esc(t)}</text>')
            ty += size + 4
        b = nbox[nid]
        label_boxes.append(Box(b.x0, y + H_ / 2 + 4, b.x1, b.y1, f"node {nid}"))

    # ---- annotations (note panels, tables) beside their anchor
    note_geom = {}
    loose_y = max(bx.y1 for bx in nbox.values()) + 40
    loose_x = min(bx.x0 for bx in nbox.values())
    for an in spec.get("annotations", []):
        anchor = None
        if an.get("at") in nbox:
            anchor = nbox[an["at"]]
        elif an.get("at") in grect:
            anchor = grect[an["at"]]
        xy = (an["pos"][0] * U, an["pos"][1] * U) if "pos" in an else (loose_x, loose_y)
        svg_parts, nb, geom_ = place_annotation(an, C, anchor, xy, list(nbox.values()) + list(grect.values()))
        if anchor is None and "pos" not in an:
            loose_x = nb.x1 + 28
        labels.extend(svg_parts)
        label_boxes.append(nb)
        note_geom[an["id"]] = geom_

    # ---- overlap check (labels vs labels and vs icons)
    icon_boxes = [Box(pos[i][0] - idim[i][0] / 2, pos[i][1] - idim[i][1] / 2, pos[i][0] + idim[i][0] / 2,
                      pos[i][1] + idim[i][1] / 2, f"icon {i}") for i in nodes]
    for i, a_ in enumerate(label_boxes):
        for b_ in label_boxes[i + 1:]:
            same_link = a_.owner.split()[0] in ("link", "port") and b_.owner.split()[0] in ("link", "port") \
                and a_.owner.split()[1].split(".")[0] == b_.owner.split()[1].split(".")[0]
            if a_.hit(b_) and not same_link:
                warnings.append(f"label overlap: {a_.owner} / {b_.owner}")
        for ib in icon_boxes:
            if a_.hit(ib, pad=0) and ib.owner.split()[1] != a_.owner.split()[-1].split(".")[0]:
                warnings.append(f"label over icon: {a_.owner} / {ib.owner}")

    # ---- content bounds
    allb = list(nbox.values()) + list(grect.values()) + label_boxes
    cx0 = min(b.x0 for b in allb) - 10
    cy0 = min(b.y0 for b in allb) - 30  # room for tunnel labels above
    cx1 = max(b.x1 for b in allb) + 10
    cy1 = max(b.y1 for b in allb) + 10

    # ---- title block (top-left, above content)
    title_h = 36 + (28 if meta.get("subtitle") else 0) + 24
    tx0, ty0 = cx0, cy0 - title_h - 20
    title = [f'<text x="{tx0:.1f}" y="{ty0 + 26:.1f}" font-size="28" font-weight="600" fill="{C["ink"]}">{esc(meta["title"])}</text>']
    yy = ty0 + 26
    if meta.get("subtitle"):
        yy += 28
        title.append(f'<text x="{tx0:.1f}" y="{yy:.1f}" font-size="17" fill="{C["muted"]}">{esc(meta["subtitle"])}</text>')
    # byline_date is resolved by the caller (api: --date, meta.date, SOURCE_DATE_EPOCH, today)
    byline = " · ".join(t for t in (meta.get("author"), byline_date) if t)
    if byline_note:
        byline = f"{byline_note}   ·   " + byline
    elif scene_id:
        cap = next(s.get("caption", s["id"]) for s in spec["scenes"] if s["id"] == scene_id)
        byline = f"Scene: {cap}   ·   " + byline
    yy += 24
    title.append(f'<text x="{tx0:.1f}" y="{yy:.1f}" font-size="13" fill="{C["muted"]}">{esc(byline)}</text>')

    # ---- legend (bottom-right, below content)
    legend = []
    rows = []
    if meta.get("legend", True):
        for kind in LINK_LEGEND:
            if kind in used_links and not (kind == "wan" and all(
                    l.get("medium") == "microwave" for l in links if l["kind"] == "wan")):
                rows.append(("link", kind))
        if any(l.get("medium") == "microwave" for l in links):
            rows.append(("link", "microwave"))
        for st in ("active", "standby", "degraded", "down", "cut", "blocked"):
            if st in used_states:
                rows.append(("state", st))
        for gid, g in groups.items():  # colour key for slices / VLANs / VRFs (colour carries meaning)
            if g["kind"] in ("slice", "vlan", "vrf") and gid in grect:
                rows.append(("group", gid))
    credits = []
    for nid in nodes:  # one credit line per icon source actually drawn (from the manifest)
        e_ = ient[nid]
        c = (e_ or {}).get("attribution")
        if c and c not in credits:
            credits.append(c)
    first_tunnel = next((l for l in links if l["kind"] == "tunnel"), None)
    tunnel_col = C[(first_tunnel or {}).get("color") or TUNNEL_COLORS.get(
        (first_tunnel or {}).get("tunnel", {}).get("type"), "violet")] if first_tunnel else C["violet"]
    RH = 24  # legend row height
    legend_w = max([250] + [72 + text_w(groups[k]["label"], 13.5) + 16 for w_, k in rows if w_ == "group"])
    legend_h = (len(rows) * RH + 40 if rows else 0) + len(credits) * 18
    cw_, ch_ = CANVAS[meta.get("canvas", "16:9")]
    side_legend = rows and (cx1 - cx0) / max(1, cy1 - cy0) < (cw_ / ch_) / 1.25 and legend_h < (cy1 - cy0)
    if side_legend:   # tall drawing: legend beside it, bottom-aligned, instead of adding height
        lx0, ly0 = cx1 + 40, cy1 - legend_h
    else:
        lx0, ly0 = cx1 - legend_w, cy1 + 24
    lx1 = lx0 + legend_w
    if rows:
        legend.append(f'<rect x="{lx0:.1f}" y="{ly0:.1f}" width="{legend_w}" height="{len(rows) * RH + 36}" rx="8" '
                      f'fill="{C["bg"]}" stroke="{C["muted"]}" stroke-opacity="0.5"/>')
        legend.append(f'<text x="{lx0 + 14:.1f}" y="{ly0 + 22:.1f}" font-size="13.5" font-weight="600" '
                      f'letter-spacing="0.6" fill="{C["ink"]}">LEGEND</text>')
        for k, (what, key) in enumerate(rows):
            yv = ly0 + 46 + k * RH
            x1, x2 = lx0 + 14, lx0 + 58
            if what == "link":
                sty = {"vpc-keepalive": (C["muted"], 1.5, "4 3"), "ha-heartbeat": (C["muted"], 1.5, "4 3"),
                       "wireless": (C["ink"], 1.5, "2 4"), "logical": (C["ink"], 1.5, "6 4"),
                       "mgmt": (C["muted"], 1, "1 3")}.get(key, (C["ink"], 2, ""))
                if key == "tunnel":
                    legend.append(f'<line x1="{x1 + 6}" y1="{yv - 4}" x2="{x2 - 6}" y2="{yv - 4}" stroke="{tunnel_col}" '
                                  f'stroke-opacity="0.3" stroke-width="12" stroke-linecap="round"/>')
                elif key in ("lag", "vpc-peer"):
                    for o in (-2.5, 2.5):
                        legend.append(f'<line x1="{x1}" y1="{yv - 4 + o}" x2="{x2}" y2="{yv - 4 + o}" '
                                      f'stroke="{C["ink"]}" stroke-width="2"/>')
                elif key == "microwave":
                    legend.append(f'<path d="M{x1},{yv - 4} L{x1 + 16},{yv - 4} L{x1 + 19},{yv - 11} L{x1 + 22},{yv + 3} '
                                  f'L{x1 + 25},{yv - 4} L{x2},{yv - 4}" fill="none" stroke="{C["ink"]}" stroke-width="2" '
                                  f'stroke-dasharray="7 4"/>')
                elif key == "wan":
                    legend.append(f'<path d="M{x1},{yv - 4} L{x1 + 16},{yv - 4} L{x1 + 19},{yv - 11} L{x1 + 22},{yv + 3} '
                                  f'L{x1 + 25},{yv - 4} L{x2},{yv - 4}" fill="none" stroke="{C["ink"]}" stroke-width="2"/>')
                else:
                    da = f' stroke-dasharray="{sty[2]}"' if sty[2] else ""
                    legend.append(f'<line x1="{x1}" y1="{yv - 4}" x2="{x2}" y2="{yv - 4}" stroke="{sty[0]}" '
                                  f'stroke-width="{sty[1]}"{da}/>')
                label = LINK_LEGEND.get(key, "Microwave")
            elif what == "group":
                gcol = group_color.get(key, C["slate"])
                legend.append(f'<rect x="{x1}" y="{yv - 12}" width="{x2 - x1}" height="14" rx="4" fill="{gcol}" '
                              f'fill-opacity="0.18" stroke="{gcol}" stroke-width="2"/>')
                label = groups[key]["label"]
            else:
                colr = {"active": "green", "standby": "amber", "degraded": "amber", "down": "red",
                        "cut": "red", "blocked": "red"}[key]
                if key == "cut":
                    legend.append(f'<line x1="{x1}" y1="{yv - 4}" x2="{x2}" y2="{yv - 4}" stroke="{C["red"]}" '
                                  f'stroke-width="2" stroke-opacity="0.55"/>')
                elif key == "blocked":
                    legend.append(f'<line x1="{x1}" y1="{yv - 4}" x2="{x2}" y2="{yv - 4}" stroke="{C["red"]}" '
                                  f'stroke-width="2"/><rect x="{(x1 + x2) / 2 - 6}" y="{yv - 10}" width="12" '
                                  f'height="12" rx="3" fill="{C["red"]}"/>')
                else:
                    ld = ' stroke-dasharray="3 2.5"' if key == "degraded" else ""
                    legend.append(f'<circle cx="{(x1 + x2) / 2}" cy="{yv - 4}" r="7" fill="{C[colr]}" fill-opacity="0.1" '
                                  f'stroke="{C[colr]}" stroke-width="2.5"{ld}/>')
                label = {"active": "Active", "standby": "Standby", "degraded": "Degraded", "down": "Down",
                         "cut": "Link down", "blocked": "Blocked port"}[key]
            legend.append(f'<text x="{lx0 + 70:.1f}" y="{yv:.1f}" font-size="13.5" fill="{C["ink"]}">{esc(label)}</text>')
    cy_cred = ly0 + (len(rows) * RH + 36 + 18 if rows else 12)
    for c in credits:
        legend.append(f'<text x="{lx1:.1f}" y="{cy_cred:.1f}" text-anchor="end" font-size="11.5" '
                      f'fill="{C["muted"]}">{esc(c)}</text>')
        cy_cred += 16

    # ---- viewBox fitted to the canvas aspect ratio
    vx0, vy0 = min(cx0, tx0) - 40, ty0 - 30
    vx1 = max(cx1, lx1, tx0 + text_w(meta["title"], 28, True), tx0 + text_w(meta.get("subtitle", ""), 17)) + 40
    caption_y = max(cy1, ly0 + legend_h) + 40 + reserve_bottom / 2
    vy1 = max(cy1, ly0 + legend_h) + 40 + reserve_bottom
    cw, ch = CANVAS[meta.get("canvas", "16:9")]
    w, h = vx1 - vx0, vy1 - vy0
    target = cw / ch
    # The frame hugs the drawing. `canvas` is a shape hint: the layout already spreads towards
    # it, and the frame is padded only part of the way (aspect within FIT_SLACK of the target),
    # because a drawing floating in blank margins reads small once placed in a document.
    lo, hi = target / FIT_SLACK, target * FIT_SLACK
    if w / h < lo:
        extra = h * lo - w
        vx0, w = vx0 - extra / 2, w + extra
    elif w / h > hi:
        extra = w / hi - h
        vy0, h = vy0 - extra / 2, h + extra
    target = w / h
    cw, ch = cw, int(round(cw / target))

    if w > cw:  # big drawing: grow the canvas (same aspect) instead of shrinking the text
        cw, ch = int(round(w)), int(round(w / target))
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vx0:.1f} {vy0:.1f} {w:.1f} {h:.1f}" '
        f'width="{cw}" height="{ch}" font-family="{FONT}">',
        f'<title>{esc(meta["title"])}</title>',
        f'<style>.halo{{paint-order:stroke;stroke:{C["halo"]};stroke-width:4px;stroke-linejoin:round}}{layers.get("css", "")}</style>',
        f'<rect x="{vx0:.1f}" y="{vy0:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{C["bg"]}"/>',
        '<g id="groups">', *back, '</g>',
        '<g id="links">', *mid, '</g>',
        *(['<g id="anim-under">', *layers["under_nodes"], '</g>'] if layers.get("under_nodes") else []),
        '<g id="nodes">', *front, '</g>',
        *(['<g id="anim-over">', *layers["over_nodes"], '</g>'] if layers.get("over_nodes") else []),
        '<g id="labels">', *labels, '</g>',
        '<g id="title">', *title, '</g>',
        '<g id="legend">', *legend, '</g>',
        *layers.get("top", []),
        '</svg>',
    ]
    layout = {"viewBox": [vx0, vy0, w, h], "canvas": [cw, ch],
              "nodes": {k: {"x": v[0], "y": v[1], "s": isz[k], "w": idim[k][0], "h": idim[k][1]}
                        for k, v in pos.items()},
              "groups": {k: [r.x0, r.y0, r.x1, r.y1] for k, r in grect.items()},
              "links": link_geom, "annotations": note_geom, "caption": [vx0 + w / 2, caption_y],
              "icon_size": ICON, "clip_r": CLIP_R}
    return "\n".join(out), layout, sorted(set(warnings))


if __name__ == "__main__":  # python -m netcasso.engine.render_svg: the CLI lives in netcasso.cli
    from ..cli import render_svg_main
    raise SystemExit(render_svg_main(sys.argv[1:]))
