#!/usr/bin/env python3
"""Validate a Netcasso topology spec.

Usage: python3 scripts/validate.py spec.yaml [more.yaml ...]

Checks, in order:
  1. JSON Schema (schemas/topology.schema.json)
  2. unique ids across nodes, links, groups, flows, scenes
  3. references: groups/parents, link endpoints, tunnel underlay, flow paths and
     messages, scene flows and change targets
  4. flow paths: consecutive nodes must share a link
  5. HA groups: at least two members
  6. icons: explicit icons exist in the manifest; warn when a type has no fallback in default_sets
Exit code 0 = valid (warnings allowed), 1 = errors.
"""
import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft7Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
import iconlib  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schemas" / "topology.schema.json").read_text(encoding="utf-8"))
MANIFEST = json.loads((ROOT / "assets" / "icons" / "manifest.json").read_text(encoding="utf-8"))
# 3GPP functions are drawn as labelled boxes on purpose (the usual convention)
LABELLED_BOX_TYPES = {"amf", "smf", "upf", "mme", "sgw", "pgw", "du", "cu", "rru", "bbu"}
NODE_STATES = {"up", "down", "degraded", "active", "standby"}
LINK_STATES = {"up", "cut", "degraded", "blocked"}


def check(spec):
    errors, warnings = [], []
    canvas = (spec.get("meta") or {}).get("canvas")
    if isinstance(canvas, int):  # YAML 1.1 reads an unquoted 16:9 as the base-60 number 969
        errors.append(f'meta.canvas: got the number {canvas}; quote the ratio, e.g. canvas: "16:9"')
        spec = dict(spec, meta={k: v for k, v in spec["meta"].items() if k != "canvas"})

    for e in sorted(Draft7Validator(SCHEMA).iter_errors(spec), key=lambda e: list(e.path)):
        loc = "/".join(str(p) for p in e.path) or "(root)"
        errors.append(f"schema: {loc}: {e.message}")
    if errors:  # structure is wrong; cross-checks would just add noise
        return errors, warnings

    nodes = {n["id"]: n for n in spec.get("nodes", [])}
    links = {l["id"]: l for l in spec.get("links", [])}
    groups = {g["id"]: g for g in spec.get("groups", [])}
    flows = {f["id"]: f for f in spec.get("flows", [])}

    seen = {}
    for section in ("nodes", "links", "groups", "flows", "scenes", "annotations"):
        for item in spec.get(section, []):
            if item["id"] in seen:
                errors.append(f"duplicate id '{item['id']}' in {section} (already in {seen[item['id']]})")
            seen[item["id"]] = section

    for g in groups.values():
        if "parent" in g and g["parent"] not in groups:
            errors.append(f"group {g['id']}: unknown parent '{g['parent']}'")

    for n in nodes.values():
        if "group" in n and n["group"] not in groups:
            errors.append(f"node {n['id']}: unknown group '{n['group']}'")

    adj = {}
    for l in links.values():
        for end in ("a", "b"):
            if l[end]["node"] not in nodes:
                errors.append(f"link {l['id']}: unknown node '{l[end]['node']}' at end {end}")
        if l["kind"] == "tunnel":
            if "tunnel" not in l:
                errors.append(f"link {l['id']}: kind tunnel needs a 'tunnel' block")
            for u in l.get("tunnel", {}).get("over", []):
                if u not in links:
                    errors.append(f"link {l['id']}: tunnel underlay '{u}' is not a link")
        elif "tunnel" in l:
            warnings.append(f"link {l['id']}: 'tunnel' block ignored because kind is {l['kind']}")
        if l["kind"] != "tunnel":  # tunnels are overlays, not hops
            a, b = l["a"]["node"], l["b"]["node"]
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)

    for f in flows.values():
        if f["kind"] == "handshake":
            if "messages" not in f:
                errors.append(f"flow {f['id']}: handshake needs 'messages'")
            for i, m in enumerate(f.get("messages", [])):
                for k in ("from", "to"):
                    if m[k] not in nodes:
                        errors.append(f"flow {f['id']} message {i + 1}: unknown node '{m[k]}'")
        else:
            path = f.get("path")
            if not path:
                errors.append(f"flow {f['id']}: {f['kind']} needs a 'path'")
                continue
            for n in path:
                if n not in nodes:
                    errors.append(f"flow {f['id']}: unknown node '{n}' in path")
            for x, y in zip(path, path[1:]):
                if x in nodes and y in nodes and y not in adj.get(x, set()):
                    errors.append(f"flow {f['id']}: no link between '{x}' and '{y}'")

    for s in spec.get("scenes", []):
        for fid in s.get("flows", []):
            if fid not in flows:
                errors.append(f"scene {s['id']}: unknown flow '{fid}'")
        for c in s.get("changes", []):
            t, st = c["target"], c["state"]
            if t in nodes:
                if st not in NODE_STATES:
                    errors.append(f"scene {s['id']}: '{st}' is not a node state (target {t})")
            elif t in links:
                if st not in LINK_STATES:
                    errors.append(f"scene {s['id']}: '{st}' is not a link state (target {t})")
            else:
                errors.append(f"scene {s['id']}: unknown change target '{t}'")

    notes = {a["id"]: a for a in spec.get("annotations", [])}
    for s in spec.get("scenes", []):
        for hl in s.get("highlight", []):
            an = notes.get(hl["note"])
            if not an:
                errors.append(f"scene {s['id']}: highlight refers to unknown annotation '{hl['note']}'")
            elif an["kind"] != "table" or hl["row"] >= len(an.get("rows", [])):
                errors.append(f"scene {s['id']}: highlight row {hl['row']} does not exist in table '{hl['note']}'")
    for an in spec.get("annotations", []):
        if "at" in an and an["at"] not in nodes and an["at"] not in groups:
            errors.append(f"annotation {an['id']}: 'at' must be a node or group id, got '{an['at']}'")
        if "at" not in an and "pos" not in an:
            warnings.append(f"annotation {an['id']}: no 'at' or 'pos'; it will be placed below the drawing")
        if an["kind"] == "table" and not an.get("rows"):
            errors.append(f"annotation {an['id']}: table needs 'rows'")
    for f in flows.values():
        nat = f.get("nat")
        if nat and nat["at"] not in f.get("path", []):
            errors.append(f"flow {f['id']}: nat.at '{nat['at']}' is not on the flow's path")
        if f.get("action") and f["kind"] != "packet":
            warnings.append(f"flow {f['id']}: 'action' only applies to packet flows")
    ha = {}
    for n in nodes.values():
        if "ha" in n:
            ha.setdefault(n["ha"]["group"], []).append(n["id"])
    for g, members in ha.items():
        if len(members) < 2:
            errors.append(f"HA group '{g}' has only one member: {members}")

    icon_ids = {i["id"] for i in MANIFEST["icons"]}
    installed = {i.split("/")[0] for i in icon_ids}
    style = (spec.get("meta") or {}).get("icons")
    if style:
        wanted = iconlib.VENDORS[style]["sets"] if style in iconlib.VENDORS else [style]
        if not any(s in installed for s in wanted):
            warnings.append(f"meta.icons '{style}': those icons are not installed in this copy of the skill; "
                            f"using the default sets (add a vendor pack with scripts/add_icons.py)")
    neutral = {}  # vendor -> nodes drawn with a neutral icon (their labels get the vendor tag)
    for n in nodes.values():
        if "icon" in n:
            if n["icon"] not in icon_ids:
                errors.append(f"node {n['id']}: icon '{n['icon']}' not in manifest")
            continue
        vendor = iconlib.node_vendor(n) or (str(n.get("vendor", "")).strip().lower() or None)
        entry = iconlib.resolve(n, spec)
        if entry is None:
            if n["type"] not in LABELLED_BOX_TYPES:
                warnings.append(f"node {n['id']}: no icon for type '{n['type']}' (labelled box will be drawn)")
        elif vendor and not any(entry["id"].startswith(s + "/")
                                for s in iconlib.VENDORS.get(vendor, {}).get("sets", [])):
            neutral.setdefault(vendor, []).append(n["id"])
    if style and style not in iconlib.VENDORS:
        neutral = {}                      # the user chose one style for every node: not worth a warning
    for vendor, ids in neutral.items():
        shown = ", ".join(ids[:6]) + (" ..." if len(ids) > 6 else "")
        warnings.append(f"{len(ids)} {vendor} node(s) drawn with neutral icons ({shown}); their labels start "
                        f"with '{iconlib.vendor_short(vendor)}' unless the name already shows the vendor")

    if spec.get("layout", {}).get("style") == "manual":
        for n in nodes.values():
            if "pos" not in n:
                errors.append(f"node {n['id']}: layout is manual but node has no 'pos'")

    return errors, warnings


def main(paths):
    if not paths:
        print(__doc__)
        return 1
    status = 0
    for p in paths:
        try:
            spec = yaml.safe_load(Path(p).read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as e:
            print(f"FAIL {p}: cannot read: {e}")
            status = 1
            continue
        errors, warnings = check(spec or {})
        mark = "FAIL" if errors else "OK  "
        print(f"{mark} {p}: {len(errors)} error(s), {len(warnings)} warning(s)")
        for e in errors:
            print(f"  ERROR   {e}")
        for w in warnings:
            print(f"  warning {w}")
        status |= bool(errors)
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
