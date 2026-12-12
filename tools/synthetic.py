#!/usr/bin/env python3
"""A synthetic spine-leaf spec for the N-07 benchmark (generic names, RFC 5737 addresses).

  python tools/synthetic.py [--spines 4] [--nodes 100] [-o spec.yaml]

Spines SPINE-01.., leaves LEAF-01.. (every leaf to every spine, interface names on both ends),
servers SRV-001.. split across the leaves, each with an address from 192.0.2.0/24,
198.51.100.0/24 or 203.0.113.0/24. One packet flow from the first server to the last, so the
spec can also be rendered as an animated SVG. The reference spec is 100 nodes with 4 spines.
Output is deterministic: the same arguments give the same bytes.
"""
import argparse
import sys

import yaml

NETS = ["192.0.2", "198.51.100", "203.0.113"]


def address(i: int) -> str:
    net, host = divmod(i, 250)
    return f"{NETS[net % len(NETS)]}.{host + 1}"


def build(spines: int = 4, nodes: int = 100) -> dict:
    """A spine-leaf spec with `spines` spines and `nodes` nodes in all."""
    if spines < 1 or nodes < spines + 2:
        raise ValueError("need at least one spine, one leaf and one server")
    rest = nodes - spines
    leaves = max(1, rest // 5)                 # about four servers per leaf
    servers = rest - leaves
    out = []
    links = []
    for s in range(1, spines + 1):
        out.append({"id": f"spine-{s}", "type": "switch-l3", "label": f"SPINE-{s:02d}", "tier": "spine"})
    for l in range(1, leaves + 1):
        out.append({"id": f"leaf-{l}", "type": "switch-l3", "label": f"LEAF-{l:02d}", "tier": "leaf"})
        for s in range(1, spines + 1):
            links.append({"id": f"s{s}-l{l}", "a": {"node": f"spine-{s}", "port": f"Eth1/{l}"},
                          "b": {"node": f"leaf-{l}", "port": f"Eth1/{48 + s}"}, "kind": "physical"})
    for v in range(1, servers + 1):
        leaf = (v - 1) % leaves + 1
        out.append({"id": f"srv-{v}", "type": "server", "label": f"SRV-{v:03d}",
                    "sublabel": address(v - 1), "tier": "hosts"})
        links.append({"id": f"l{leaf}-v{v}", "a": {"node": f"leaf-{leaf}", "port": f"Eth1/{v}"},
                      "b": {"node": f"srv-{v}"}, "kind": "physical"})
    first, last = 1, servers
    path = [f"srv-{first}", f"leaf-{(first - 1) % leaves + 1}", "spine-1",
            f"leaf-{(last - 1) % leaves + 1}", f"srv-{last}"]
    if path[1] == path[3]:
        path = [path[0], path[1], path[4]]
    return {
        "netcasso": 1,
        "meta": {"title": f"Synthetic fabric: {spines} spines, {nodes} nodes", "date": "2026-01-01"},
        "layout": {"style": "spine-leaf", "tiers": ["spine", "leaf", "hosts"]},
        "nodes": out,
        "links": links,
        "flows": [{"id": "f1", "kind": "packet", "path": path}],
    }


def text(spines: int = 4, nodes: int = 100) -> str:
    return yaml.safe_dump(build(spines, nodes), sort_keys=False)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spines", type=int, default=4)
    ap.add_argument("--nodes", type=int, default=100)
    ap.add_argument("-o", "--out")
    a = ap.parse_args(argv)
    out = text(a.spines, a.nodes)
    if a.out:
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(out)
    else:
        sys.stdout.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
