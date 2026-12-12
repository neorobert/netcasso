"""A straight link never runs through another node's box: it bends around it (render_svg.detour),
and the animated SVG and draw.io follow the same waypoints. Generic names only."""
import copy
import re

from netcasso import api
from netcasso.engine import render_svg as R


def row(kind="physical", flows=False):
    """Three switches in a row, A - B - C, with A linked to C past B."""
    spec = {
        "netcasso": 1,
        "meta": {"title": "Row of three", "canvas": "16:9"},
        "layout": {"style": "manual"},
        "nodes": [{"id": n, "type": "switch-l2", "label": n.upper(), "pos": [x, 0]}
                  for n, x in (("sw1", 0), ("sw2", 2), ("sw3", 4))],
        "links": [
            {"id": "l1", "a": {"node": "sw1", "port": "Gi0/1"}, "b": {"node": "sw2", "port": "Gi0/1"},
             "kind": "physical"},
            {"id": "l2", "a": {"node": "sw2", "port": "Gi0/2"}, "b": {"node": "sw3", "port": "Gi0/1"},
             "kind": "physical"},
            {"id": "l3", "a": {"node": "sw1", "port": "Gi0/2"}, "b": {"node": "sw3", "port": "Gi0/2"},
             "kind": kind, **({"members": 2} if kind == "lag" else {})},
        ],
    }
    if flows:
        spec["flows"] = [{"id": "f1", "kind": "packet", "path": ["sw1", "sw3"], "action": "deliver"}]
    return spec


def layout(spec):
    _, lay, _ = R.render(copy.deepcopy(spec))
    return lay


def boxes(spec):
    pos = R.compute_positions(spec)
    out = {}
    for n in spec["nodes"]:
        w, h = R.icon_dims(n, R.resolve_icon(n, spec))
        out[n["id"]] = R.node_box(*pos[n["id"]], R.node_label_lines(n, "hostname+ip"), w, h)
    return out


def polyline(g):
    return [(g["sx"], g["sy"]), *map(tuple, g.get("via", [])), (g["ex"], g["ey"])]


def test_outer_link_bends_around_the_middle_node():
    spec = row()
    g = layout(spec)["links"]["l3"]
    assert len(g["via"]) == 2
    mid = boxes(spec)["sw2"]
    pts = polyline(g)
    assert not any(R.seg_hits_box(*p, *q, mid) for p, q in zip(pts, pts[1:]))
    svg = api.render_svg(spec).svg
    assert len(re.findall(r'<path d="M[-\d.]+,[-\d.]+ L[-\d.]+,[-\d.]+ L[-\d.]+,[-\d.]+ L[-\d.]+,[-\d.]+" '
                          r'fill="none"', svg)) == 1


def test_clear_links_stay_straight_lines():
    lay = layout(row())
    assert "via" not in lay["links"]["l1"] and "via" not in lay["links"]["l2"]
    svg = api.render_svg(row()).svg
    assert svg.count("<line ") >= 2


def test_detour_is_on_the_top_side_and_deterministic():
    """Both sides clear the box equally: the tie goes to the top (negative y), whatever the
    direction the link is written in."""
    spec = row()
    flipped = copy.deepcopy(spec)
    l3 = flipped["links"][2]
    l3["a"], l3["b"] = l3["b"], l3["a"]
    for s in (spec, flipped):
        via = layout(s)["links"]["l3"]["via"]
        assert all(y < 0 for _, y in via)


def test_lag_detour_draws_every_member():
    svg = api.render_svg(row("lag")).svg
    assert len(re.findall(r'<path d="M[^"]*" fill="none" stroke="[^"]*" stroke-width="2" '
                          r'stroke-linejoin="round"', svg)) == 2


def test_drawio_edge_carries_the_waypoints():
    spec = row()
    xml = api.render_drawio(spec).xml
    edge = re.search(r'<mxCell id="l-l3".*?</mxCell>', xml, re.S).group(0)
    pts = [(float(x), float(y)) for x, y in re.findall(r'<mxPoint x="([-\d.]+)" y="([-\d.]+)"', edge)]
    via = [tuple(round(v, 1) for v in w) for w in layout(spec)["links"]["l3"]["via"]]
    assert pts == via


def test_packet_follows_the_bent_link():
    spec = row(flows=True)
    svg = api.render_anim(spec).svg
    path = re.search(r'<animateMotion [^>]*path="([^"]+)"', svg).group(1)
    pts = [tuple(map(float, p.split(","))) for p in re.findall(r"[-\d.]+,[-\d.]+", path)]
    assert len(pts) == 4                          # sw1, two waypoints, sw3
    mid = boxes(spec)["sw2"]
    assert not any(R.seg_hits_box(*p, *q, mid) for p, q in zip(pts[1:], pts[2:-1]))
    key_points = re.search(r'keyPoints="([^"]+)"', svg).group(1).split(";")
    key_times = re.search(r'keyTimes="([^"]+)"', svg).group(1).split(";")
    assert len(key_points) == len(key_times) == len(pts) + 2
