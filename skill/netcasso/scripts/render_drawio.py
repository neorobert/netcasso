#!/usr/bin/env python3
"""Render a Netcasso spec to an editable draw.io (.drawio) file.

Usage:
  python3 scripts/render_drawio.py spec.yaml [-o out.drawio] [--no-scenes]

  -o           output path (default: <spec>.drawio next to the spec)
  --no-scenes  only the topology page, no page per scene

Pages:
  1. Topology - the network in its base state
  2+. one page per scene - states (halos, badges, red/amber links), the scene's flows as
     coloured arrows, handshake messages as a numbered list, and the caption on top
Groups become draw.io containers (move a group and its devices move with it), nodes are
image cells with the icon embedded (no external files; Cisco icons byte-for-byte), links are
real edges glued to their nodes, interface names are edge labels you can drag.
Layout is the same as render_svg.py. Open in draw.io (desktop or app.diagrams.net); from
there File > Export as > VSDX gives a Visio file.
"""
import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_svg as R  # noqa: E402
import validate  # noqa: E402

PLANE_COLOR = {"data": "blue", "control": "violet", "mgmt": "teal"}
STATE_COLOR = {"active": "green", "standby": "amber", "degraded": "amber", "down": "red"}
FONT = "Segoe UI"



def link_style(C, kind, st="up", color=None):
    s = {"endArrow": "none", "startArrow": "none", "html": 1, "rounded": 0, "fontSize": 12.5,
         "fontColor": C["muted"], "labelBackgroundColor": C["bg"], "strokeColor": color or C["ink"],
         "strokeWidth": 2, "fontFamily": FONT}
    if kind == "lag":
        s.update(shape="link", width=4)
    elif kind == "vpc-peer":
        s.update(shape="link", width=5)
    elif kind in ("vpc-keepalive", "ha-heartbeat"):
        s.update(dashed=1, dashPattern="4 3", strokeColor=C["muted"], strokeWidth=1.5)
    elif kind == "wireless":
        s.update(dashed=1, dashPattern="2 4", strokeWidth=1.5)
    elif kind == "logical":
        s.update(dashed=1, dashPattern="6 4", strokeWidth=1.5)
    elif kind == "mgmt":
        s.update(dashed=1, dashPattern="1 3", strokeColor=C["muted"], strokeWidth=1)
    if st in ("cut", "blocked"):
        s.update(strokeColor=C["red"])
    elif st == "degraded":
        s.update(strokeColor=C["amber"])
    if st == "cut":
        s.update(opacity=60)
    return ";".join(f"{k}={v}" for k, v in s.items()) + ";"


class Page:
    def __init__(self, name, pid, w, h, bg):
        self.diagram = ET.Element("diagram", id=pid, name=name)
        self.model = ET.SubElement(self.diagram, "mxGraphModel", dx="0", dy="0", grid="1", gridSize="10",
                                   guides="1", tooltips="1", connect="1", arrows="1", fold="1", page="1",
                                   pageScale="1", pageWidth=str(int(w)), pageHeight=str(int(h)),
                                   math="0", shadow="0", background=bg)
        self.root = ET.SubElement(self.model, "root")
        ET.SubElement(self.root, "mxCell", id="0")
        ET.SubElement(self.root, "mxCell", id="1", parent="0")
        self.n = 0

    def nid(self, hint):
        self.n += 1
        return f"{hint}-{self.n}"

    def vertex(self, value, st, x, y, w, h, parent="1", cid=None):
        cid = cid or self.nid("v")
        c = ET.SubElement(self.root, "mxCell", id=cid, value=value, style=st, vertex="1", parent=parent)
        ET.SubElement(c, "mxGeometry", x=f"{x:.1f}", y=f"{y:.1f}", width=f"{w:.1f}", height=f"{h:.1f}",
                      **{"as": "geometry"})
        return cid

    def edge(self, value, st, src=None, tgt=None, points=(), sp=None, tp=None, parent="1", cid=None):
        cid = cid or self.nid("e")
        attrs = dict(id=cid, value=value, style=st, edge="1", parent=parent)
        if src:
            attrs["source"] = src
        if tgt:
            attrs["target"] = tgt
        c = ET.SubElement(self.root, "mxCell", **attrs)
        g = ET.SubElement(c, "mxGeometry", relative="1", **{"as": "geometry"})
        if sp:
            ET.SubElement(g, "mxPoint", x=f"{sp[0]:.1f}", y=f"{sp[1]:.1f}", **{"as": "sourcePoint"})
        if tp:
            ET.SubElement(g, "mxPoint", x=f"{tp[0]:.1f}", y=f"{tp[1]:.1f}", **{"as": "targetPoint"})
        if points:
            arr = ET.SubElement(g, "Array", **{"as": "points"})
            for x, y in points:
                ET.SubElement(arr, "mxPoint", x=f"{x:.1f}", y=f"{y:.1f}")
        return cid

    def edge_label(self, edge_id, text, rel_x, C, muted=False):
        c = ET.SubElement(self.root, "mxCell", id=self.nid("el"), value=text,
                          style=(f"edgeLabel;html=1;resizable=0;fontSize={12.5 if muted else 11.5};"
                                 f"fontColor={C['label_muted'] if muted else C['label']};"
                                 f"labelBackgroundColor={C['bg']};fontFamily={FONT};"),
                          vertex="1", connectable="0", parent=edge_id)
        g = ET.SubElement(c, "mxGeometry", x=f"{rel_x:.2f}", relative="1", **{"as": "geometry"})
        ET.SubElement(g, "mxPoint", **{"as": "offset"})


def drawio_uri(entry, ink):
    # draw.io wants data:image/svg+xml,<base64> (no ";base64" token: ";" separates style keys)
    return R.icon_data_uri(entry, ink).replace(";base64,", ",")


def build(spec, with_scenes=True):
    R.iconlib.apply_vendor_labels(spec)
    meta = spec["meta"]
    C = R.THEMES[meta.get("theme", "light")]
    mode = meta.get("labels", "hostname+ip")
    nodes = {n["id"]: n for n in spec["nodes"]}
    links = spec.get("links", [])
    groups = {g["id"]: g for g in spec.get("groups", [])}
    flows = {f["id"]: f for f in spec.get("flows", [])}
    order = spec

    _, layout, warnings = R.render(spec)
    vx0, vy0, W, H = layout["viewBox"]
    pos = {k: (v["x"] - vx0, v["y"] - vy0) for k, v in layout["nodes"].items()}   # page coords
    grect = {k: (r[0] - vx0, r[1] - vy0, r[2] - vx0, r[3] - vy0) for k, r in layout["groups"].items()}
    geom = layout["links"]
    I = R.ICON
    # content extents (nodes + groups), used to anchor legend and credits like the SVG
    isz = {nid: R.icon_px(n) for nid, n in nodes.items()}
    boxes = [R.node_box(*pos[nid], R.node_label_lines(nodes[nid], mode), isz[nid]) for nid in nodes]
    cx1 = max([b.x1 for b in boxes] + [g[2] for g in grect.values()])
    cy1 = max([b.y1 for b in boxes] + [g[3] for g in grect.values()])

    def depth(gid):
        p = groups[gid].get("parent")
        return 0 if not p or p not in grect else depth(p) + 1

    def make_page(name, pid, state, scene=None):
        page = Page(name, pid, W, H, C["bg"])
        P = page

        # title block
        sub = f'<br><font style="font-size:13px" color="{C["muted"]}">{R.esc(meta["subtitle"])}</font>' \
            if meta.get("subtitle") else ""
        cap = ""
        if scene:
            cap = (f'<br><font style="font-size:14px" color="{C["violet"]}"><b>Scene:</b> '
                   f'{R.esc(scene.get("caption") or scene["id"])}</font>')
        P.vertex(f'<font style="font-size:22px"><b>{R.esc(meta["title"])}</b></font>{sub}{cap}',
                 f"text;html=1;align=left;verticalAlign=top;fontColor={C['ink']};fontFamily={FONT};"
                 f"whiteSpace=wrap;strokeColor=none;fillColor=none;",
                 40, 30, max(600, R.text_w(meta["title"], 22, True) + 40), 90)

        # groups as containers, parents first
        gcell, color_k = {}, 0
        for gid in sorted(grect, key=depth):
            g = groups[gid]
            tok = g.get("color")
            if not tok:
                neutral = g["kind"] in ("ha", "site", "datacenter", "rack", "region", "cloud")
                tok = "slate" if neutral else R.GROUP_COLOR_ORDER[color_k % len(R.GROUP_COLOR_ORDER)]
                color_k += 0 if neutral else 1
            col = C.get(tok, tok)
            x0, y0, x1, y1 = grect[gid]
            parent = gcell.get(g.get("parent"), "1")
            if parent != "1":
                px0, py0 = grect[g["parent"]][:2]
                x0, y0, x1, y1 = x0 - px0, y0 - py0, x1 - px0, y1 - py0
            dashed = "dashed=1;dashPattern=6 4;" if g["kind"] == "ha" else ""
            gcell[gid] = P.vertex(
                R.esc(g["label"].upper()),
                f"rounded=1;arcSize=6;absoluteArcSize=1;container=1;collapsible=0;recursiveResize=0;html=1;"
                f"fillColor={col};opacity=100;fillOpacity=8;strokeColor={col};strokeOpacity=60;{dashed}"
                f"verticalAlign=top;align=left;spacingLeft=10;spacingTop=2;fontStyle=1;fontSize=14.5;"
                f"fontColor={col};fontFamily={FONT};",
                x0, y0, x1 - x0, y1 - y0, parent=parent, cid=f"g-{gid}")

        def parent_of(nid):
            gid = nodes[nid].get("group")
            if gid in gcell:
                return gcell[gid], grect[gid][0], grect[gid][1]
            return "1", 0, 0

        # tunnels first (behind everything): wide translucent edge through the underlay chain
        ncell = {nid: f"n-{nid}" for nid in nodes}
        for l in links:
            if l["kind"] != "tunnel":
                continue
            chain = geom[l["id"]]["chain"]
            col = C[l.get("color") or R.TUNNEL_COLORS.get(l.get("tunnel", {}).get("type"), "violet")]
            ttype = l.get("tunnel", {}).get("type", "tunnel").upper().replace("IPSEC", "IPsec")
            # source/target refer to node cells created below; draw.io resolves ids at load time
            P.edge(R.esc(l.get("label") or f"{ttype} tunnel"),
                   f"endArrow=none;html=1;strokeColor={col};strokeWidth=14;opacity=25;rounded=1;"
                   f"fontColor={col};fontStyle=1;fontSize=12;labelBackgroundColor=none;fontFamily={FONT};"
                   f"verticalAlign=bottom;spacingBottom=18;",
                   src=ncell[l["a"]["node"]], tgt=ncell[l["b"]["node"]],
                   points=[pos[n] for n in chain[1:-1]], cid=f"t-{l['id']}")

        # nodes
        for nid, n in nodes.items():
            x, y = pos[nid]
            I = isz[nid]
            par, ox, oy = parent_of(nid)
            st = state.get(nid, "up")
            halo = STATE_COLOR.get(st)
            if halo:  # halo behind the icon (never alters the icon itself)
                d = I + 18
                dash = "dashed=1;dashPattern=5 4;" if st == "degraded" else ""
                P.vertex("", f"shape=ellipse;perimeter=ellipsePerimeter;html=1;fillColor={C[halo]};fillOpacity=12;strokeColor={C[halo]};"
                             f"strokeWidth=3;{dash}movable=0;resizable=0;selectable=1;",
                         x - d / 2 - ox, y - d / 2 - oy, d, d, parent=par)
            lines = R.node_label_lines(n, mode)
            label = f"<b>{R.esc(lines[0][0])}</b>" + "".join(
                f'<br><font style="font-size:{s}px" color="{C["label_muted"]}">{R.esc(t)}</font>' for t, s, _ in lines[1:])
            entry = R.resolve_icon(n, order)
            box = R.node_box(x, y, lines, I)
            bw, bh = box.x1 - box.x0 + 8, box.y1 - box.y0 + 4
            common = (f"html=1;verticalAlign=bottom;align=center;fontSize=16;fontColor={C['label']};"
                      f"fontFamily={FONT};whiteSpace=nowrap;fillColor=none;strokeColor=none;spacingBottom=0;")
            if entry:
                plate = ""
                if not entry.get("alterable") and not entry.get("dark_ok") and meta.get("theme") == "dark":
                    plate = f"imageBackground={C['plate']};"
                iw, ih = R.icon_dims(n, entry)  # same visible-area sizing as the SVG; never stretched
                st_ = (f"shape=label;image={drawio_uri(entry, C['ink'])};imageWidth={iw:.0f};imageHeight={ih:.0f};"
                       f"imageAlign=center;imageVerticalAlign=top;{plate}" + common)
            else:
                short = n["type"].upper() if len(n["type"]) <= 5 else n["type"]
                P.vertex(f'<b>{R.esc(short)}</b>',
                         f"rounded=1;arcSize=20;html=1;fillColor={C['bg']};strokeColor={C['ink']};strokeWidth=2;"
                         f"fontColor={C['ink']};fontFamily={FONT};fontSize=13;movable=0;",
                         x - I / 2 - ox, y - I / 2 + 8 - oy, I, I - 16, parent=par)
                st_ = common
            P.vertex(label, st_, x - bw / 2 - ox, y - I / 2 - oy, bw, bh, parent=par, cid=ncell[nid])
            if st == "down":
                P.vertex("DOWN", f"rounded=1;arcSize=50;html=1;fillColor={C['red']};strokeColor=none;fontColor=#FFFFFF;"
                                 f"fontStyle=1;fontSize=12;", x - 27 - ox, y - I / 2 - 23 - oy, 54, 22, parent=par)

        # links (edges glued to node cells)
        pair_count, pair_seen = {}, {}
        for l in links:
            if l["kind"] != "tunnel":
                k = frozenset((l["a"]["node"], l["b"]["node"]))
                pair_count[k] = pair_count.get(k, 0) + 1
        for l in links:
            if l["kind"] == "tunnel":
                continue
            a, b = l["a"]["node"], l["b"]["node"]
            st = state.get(l["id"], "up")
            col = C.get(l.get("color")) if l.get("color") in C else l.get("color")
            k = frozenset((a, b))
            idx = pair_seen.get(k, 0)
            pair_seen[k] = idx + 1
            step = 22 if any(x["kind"] in ("lag", "vpc-peer") for x in links
                             if x["kind"] != "tunnel" and frozenset((x["a"]["node"], x["b"]["node"])) == k) else 14
            off = (idx - (pair_count[k] - 1) / 2) * step
            if a > b:
                off = -off
            pts = []
            par_style = ""
            if off:  # parallel links: shift both attachment points sideways -> two straight lines
                g = geom[l["id"]]
                par_style = (f"exitPerimeter=0;entryPerimeter=0;exitX=0.5;exitY=0.5;entryX=0.5;entryY=0.5;"
                             f"exitDx={g['px'] * off:.1f};exitDy={g['py'] * off:.1f};"
                             f"entryDx={g['px'] * off:.1f};entryDy={g['py'] * off:.1f};")
            text = R.link_text(l)
            if st == "cut":
                text = ("✕ " + text).strip()
            elif st == "blocked":
                text = ("■ blocked " + text).strip()
            lt = geom.get(l["id"], {}).get("label_t", 0.5)
            on_edge = abs(lt - 0.5) < 1e-6        # centred: keep it as the edge's own value
            eid = P.edge(R.esc(text) if on_edge else "", link_style(C, l["kind"], st, col) + par_style,
                         src=ncell[a], tgt=ncell[b], points=pts, cid=f"l-{l['id']}")
            if text and not on_edge:              # slid along the link, same place as the SVG
                P.edge_label(eid, R.esc(text), (lt - 0.5) * 2, C, muted=True)
            if l["a"].get("port"):
                P.edge_label(eid, R.esc(l["a"]["port"]), -0.72, C)
            if l["b"].get("port"):
                P.edge_label(eid, R.esc(l["b"]["port"]), 0.72, C)

        # annotations: note panels / tables as editable HTML text cells, same place as the SVG
        for an in spec.get("annotations", []):
            g = layout.get("annotations", {}).get(an["id"])
            if not g:
                continue
            col = g["color"]
            ttl = f'<b style="color:{col}">{R.esc(an.get("title", "").upper())}</b><br>' if an.get("title") else ""
            hl_rows = set(an.get("highlight", []))
            if scene:
                hl_rows |= {h["row"] for h in scene.get("highlight", []) if h["note"] == an["id"]}
            if an["kind"] == "note":
                body = R.esc(an.get("text", "")).replace("\n", "<br>")
            else:
                cell = "padding:2px 10px 2px 4px;text-align:left;"
                head = "".join(f'<th style="{cell}color:{C["muted"]}">{R.esc(h)}</th>' for h in an.get("header", []))
                trs = "".join(
                    f'<tr style="{"background:" + col + "33;" if i in hl_rows else ""}">' +
                    "".join(f'<td style="{cell}">{R.esc(c)}</td>' for c in row) + "</tr>"
                    for i, row in enumerate(an.get("rows", [])))
                body = f'<table style="border-collapse:collapse;font-size:13px">' + \
                       (f"<tr>{head}</tr>" if head else "") + trs + "</table>"
            P.vertex(ttl + body,
                     f"rounded=1;arcSize=6;absoluteArcSize=1;html=1;whiteSpace=wrap;align=left;verticalAlign=top;"
                     f"spacing=12;fillColor={C['bg']};strokeColor={col};strokeWidth=1.5;fontColor={C['ink']};"
                     f"fontSize=13;fontFamily={FONT};",
                     g["x0"] - vx0, g["y0"] - vy0, g["x1"] - g["x0"], g["y1"] - g["y0"], cid=f"note-{an['id']}")

        # scene flows: coloured arrows hop by hop, handshake as numbered list
        if scene:
            lx = min(p[0] for p in pos.values()) - 40
            ly = cy1 + 30
            for fid in scene.get("flows", []):
                f = flows.get(fid)
                if not f:
                    continue
                col = C.get(f.get("color") or PLANE_COLOR.get(f.get("plane", "data"), "blue"), f.get("color"))
                if f["kind"] in ("packet", "stream"):
                    path = f["path"]
                    for i, (x_, y_) in enumerate(zip(path, path[1:])):
                        dash = "dashed=1;dashPattern=8 6;" if f["kind"] == "stream" else ""
                        last = i == len(path) - 2
                        txt = R.esc(f.get("label", "")) if i == 0 else ""
                        if last and f.get("action") == "drop":
                            txt = (txt + " ✕ DROPPED").strip()
                        elif last and f.get("action") == "deliver":
                            txt = (txt + " ✓ delivered").strip()
                        if f.get("nat") and f["nat"]["at"] == y_:
                            txt = (txt + "<br>" + R.esc(f["nat"]["text"])).strip()
                        P.edge(txt,
                               f"endArrow=block;endFill=1;html=1;strokeColor={col};strokeWidth=4;opacity=70;"
                               f"{dash}fontColor={col};fontStyle=1;fontSize=11;labelBackgroundColor={C['bg']};"
                               f"fontFamily={FONT};",
                               src=ncell[x_], tgt=ncell[y_])
                else:
                    msgs = f.get("messages", [])
                    items = "".join(f"<li>{R.esc(nodes[m['from']]['label'])} → {R.esc(nodes[m['to']]['label'])}: "
                                    f"{R.esc(m.get('label', ''))}</li>"
                                    for m in msgs)
                    h = 34 + 20 * len(msgs)
                    P.vertex(f'<b>{R.esc(f.get("label", fid))}</b><ol style="margin:4px 0 0 0;padding-left:20px">'
                             f'{items}</ol>',
                             f"text;html=1;align=left;verticalAlign=top;fontSize=12;fontColor={col};"
                             f"fontFamily={FONT};whiteSpace=wrap;fillColor={C['bg']};strokeColor={col};"
                             f"rounded=1;arcSize=8;spacing=10;",
                             lx, ly, 560, h)
                    ly += h + 10

        # legend + credits (bottom right)
        used = []
        for kind in R.LINK_LEGEND:
            if any(l["kind"] == kind for l in links):
                used.append(("link", kind))
        for st in ("active", "standby", "degraded", "down", "cut", "blocked"):
            if st in state.values():
                used.append(("state", st))
        credits = []
        for n in nodes.values():  # one credit per icon source drawn, from the manifest
            c = (R.resolve_icon(n, spec) or {}).get("attribution")
            if c and c not in credits:
                credits.append(c)
        if used and meta.get("legend", True):
            lw, lh = 220, 34 + 22 * len(used)
            lx0, ly0 = cx1 - lw, cy1 + 30
            leg = P.vertex("LEGEND", f"rounded=1;arcSize=8;absoluteArcSize=1;html=1;container=1;collapsible=0;"
                                     f"fillColor={C['bg']};strokeColor={C['muted']};verticalAlign=top;align=left;"
                                     f"spacingLeft=12;spacingTop=4;fontStyle=1;fontSize=13.5;fontColor={C['ink']};"
                                     f"fontFamily={FONT};", lx0, ly0, lw, lh, cid="legend")
            for i, (what, key) in enumerate(used):
                yy = 40 + 22 * i
                if what == "link":
                    if key == "tunnel":
                        st_ = f"endArrow=none;strokeColor={C['violet']};strokeWidth=12;opacity=25;"
                    else:
                        st_ = link_style(C, key)
                    P.edge("", st_, sp=(12, yy), tp=(56, yy), parent=leg)
                    label = R.LINK_LEGEND[key]
                else:
                    if key in ("cut", "blocked"):
                        P.edge("", link_style(C, "physical", key), sp=(12, yy), tp=(56, yy), parent=leg)
                    else:
                        dash = "dashed=1;dashPattern=3 2;" if key == "degraded" else ""
                        P.vertex("", f"shape=ellipse;perimeter=ellipsePerimeter;fillColor={C[STATE_COLOR[key]]};fillOpacity=12;"
                                     f"strokeColor={C[STATE_COLOR[key]]};strokeWidth=2.5;{dash}",
                                 27, yy - 7, 14, 14, parent=leg)
                    label = {"active": "Active", "standby": "Standby", "degraded": "Degraded", "down": "Down",
                             "cut": "Link down", "blocked": "Blocked port"}[key]
                P.vertex(label, f"text;html=1;align=left;verticalAlign=middle;fontSize=13.5;fontColor={C['ink']};"
                                f"fontFamily={FONT};strokeColor=none;fillColor=none;", 66, yy - 10, 150, 20,
                         parent=leg)
        for i, c in enumerate(credits):
            P.vertex(c, f"text;html=1;align=right;verticalAlign=middle;fontSize=11.5;fontColor={C['muted']};"
                        f"fontFamily={FONT};strokeColor=none;fillColor=none;",
                     cx1 - 260, cy1 + 30 + (34 + 22 * len(used) + 6 if used else 0) + 16 * i, 260, 16)
        return page

    pages = [make_page("Topology", "topology", R.ha_base_state(spec))]
    if with_scenes:
        state = {}
        for i, s in enumerate(spec.get("scenes", [])):
            for c in s.get("changes", []):
                state[c["target"]] = c["state"]
            pages.append(make_page(f"{i + 1}. {s.get('caption') or s['id']}"[:60], f"scene-{s['id']}",
                                   dict(state), scene=s))

    mxfile = ET.Element("mxfile", host="Netcasso", type="device", version="24.0.0")
    for p in pages:
        mxfile.append(p.diagram)
    ET.indent(mxfile) if hasattr(ET, "indent") else None
    return ET.tostring(mxfile, encoding="unicode"), len(pages), warnings


def main(argv):
    ap = argparse.ArgumentParser(description="Render a Netcasso spec to draw.io")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out")
    ap.add_argument("--no-scenes", action="store_true")
    a = ap.parse_args(argv)
    spec_path = Path(a.spec)
    try:
        spec = yaml.safe_load(spec_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as e:
        print(f"FAIL {spec_path}: cannot read: {e}")
        return 1
    errors, _ = validate.check(spec)
    if errors:
        print(f"FAIL {spec_path}: spec has {len(errors)} error(s); run validate.py for details")
        for e in errors:
            print(f"  ERROR   {e}")
        return 1
    xml, n_pages, warnings = build(spec, with_scenes=not a.no_scenes)
    out = Path(a.out) if a.out else spec_path.with_suffix(".drawio")
    out.write_text(xml, encoding="utf-8")
    print(f"OK   {out}  ({len(xml) // 1024} KB, {n_pages} page(s))")
    for w in warnings:
        print(f"  warning {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
