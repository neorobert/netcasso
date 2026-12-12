#!/usr/bin/env python3
"""Validate a Netcasso topology spec.

Usage: python3 scripts/validate.py spec.yaml [more.yaml ...]

Checks, in order:
  1. JSON Schema (data/schema/topology.schema.json); meta.date is a real calendar day
  2. unique ids across nodes, links, groups, flows, scenes
  3. references: groups/parents, link endpoints, tunnel underlay, flow paths and
     messages, scene flows and change targets
  4. flow paths: consecutive nodes must share a link
  5. HA groups: at least two members
  6. icons: an explicit icon is a manifest id, never a file path; warn when a type has no
     fallback in default_sets
Exit code 0 = valid (warnings allowed), 1 = errors.

Every problem names a path (`links/3/a/node`) and says what is wrong. No message repeats a
value from the spec, not even an id: the path, and the line the app adds to it, point at the
item (O-P4-6, N-03). Paths are built from schema keys and list indices only.
"""
import datetime
import json
import re
import sys

from jsonschema import Draft7Validator

from . import iconlib
from ..resources import SCHEMA, MANIFEST
# 3GPP functions are drawn as labelled boxes on purpose (the usual convention)
LABELLED_BOX_TYPES = {"amf", "smf", "upf", "mme", "sgw", "pgw", "du", "cu", "rru", "bbu"}
NODE_STATES = ("up", "down", "degraded", "active", "standby")
LINK_STATES = ("up", "cut", "degraded", "blocked")
SECTIONS = ("nodes", "links", "groups", "flows", "scenes", "annotations")


class Problem:
    """One error or warning: `path` names the item (a tuple of schema keys and indices),
    `message` says what is wrong without quoting the spec. `at` is the path whose line the
    app shows, when it differs from `path` (an unknown key sits below the item it is in)."""

    __slots__ = ("path", "message", "at")

    def __init__(self, path, message, at=None):
        self.path = tuple(path)
        self.message = message
        self.at = tuple(at) if at is not None else self.path

    def __repr__(self):
        return f"Problem({format_path(self.path)!r}, {self.message!r})"

    def __str__(self):
        return f"{format_path(self.path)}: {self.message}"


def format_path(path) -> str:
    return "/".join(str(p) for p in path) or "(root)"


# ---------------------------------------------------------------- schema messages
TYPE_NAMES = {"string": "text", "integer": "a whole number", "number": "a number",
              "array": "a list", "object": "a mapping (key: value)", "boolean": "true or false",
              "null": "empty"}
PATTERN_HINTS = {
    "^[A-Za-z0-9][A-Za-z0-9_.-]*$": "must start with a letter or digit and use only letters, digits, '_', '.' and '-'",
    "^([a-z]+|#[0-9A-Fa-f]{6})$": "must be a colour name in lower case or #RRGGBB",
    "^[0-9]{4}-[0-9]{2}-[0-9]{2}$": "must be a date written YYYY-MM-DD",
}
ENUM_LIST_MAX = 12


def _plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def schema_problems(e):
    """Problems for one jsonschema error, worded from the schema and never from the value."""
    path, kw, rule = tuple(e.path), e.validator, e.validator_value
    if kw == "required":
        inst = e.instance if isinstance(e.instance, dict) else {}
        return [Problem(path, f"'{k}' is required") for k in rule if k not in inst]
    if kw == "additionalProperties":
        known = set(e.schema.get("properties", {}))
        extra = [k for k in e.instance if k not in known] if isinstance(e.instance, dict) else []
        return [Problem(path, "has a key that is not allowed here", at=path + (k,)) for k in extra] or \
            [Problem(path, "has a key that is not allowed here")]
    if kw == "type":
        names = [rule] if isinstance(rule, str) else list(rule)
        return [Problem(path, "must be " + " or ".join(TYPE_NAMES.get(n, n) for n in names))]
    if kw == "enum":
        if len(rule) > ENUM_LIST_MAX:
            return [Problem(path, f"is not one of the {len(rule)} allowed values")]
        return [Problem(path, "must be one of: " + ", ".join(str(v) for v in rule))]
    if kw == "const":
        return [Problem(path, f"must be {rule}")]
    if kw == "pattern":
        return [Problem(path, PATTERN_HINTS.get(rule, "has the wrong format"))]
    if kw == "minimum":
        return [Problem(path, f"must be at least {rule}")]
    if kw == "maximum":
        return [Problem(path, f"must be at most {rule}")]
    if kw == "exclusiveMinimum":
        return [Problem(path, f"must be more than {rule}")]
    if kw == "minItems":
        return [Problem(path, f"needs at least {_plural(rule, 'item')}")]
    if kw == "maxItems":
        return [Problem(path, f"can have at most {_plural(rule, 'item')}")]
    return [Problem(path, "does not match the schema")]


# ---------------------------------------------------------------- the checks
def check(spec):
    """(errors, warnings), two lists of Problem."""
    errors, warnings = [], []
    err = lambda path, msg, at=None: errors.append(Problem(path, msg, at))   # noqa: E731
    warn = lambda path, msg, at=None: warnings.append(Problem(path, msg, at))  # noqa: E731

    canvas = (spec.get("meta") or {}).get("canvas")
    if isinstance(canvas, int):  # YAML 1.1 reads an unquoted 16:9 as the base-60 number 969
        err(("meta", "canvas"), 'got a number; quote the ratio, e.g. canvas: "16:9"')
        spec = dict(spec, meta={k: v for k, v in spec["meta"].items() if k != "canvas"})
    when = (spec.get("meta") or {}).get("date")
    if type(when) is datetime.date:  # an unquoted 2026-01-02 is a YAML date: valid, check it as text
        spec = dict(spec, meta={**spec["meta"], "date": when.isoformat()})
    elif isinstance(when, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", when):
        try:
            datetime.date.fromisoformat(when)
        except ValueError:
            err(("meta", "date"), "not a calendar date; use YYYY-MM-DD")

    for e in sorted(Draft7Validator(SCHEMA).iter_errors(spec), key=lambda e: [str(p) for p in e.path]):
        for pr in schema_problems(e):
            if not any((q.path, q.message, q.at) == (pr.path, pr.message, pr.at) for q in errors):
                errors.append(pr)        # `required` gives one error per missing key, each listing all
    if errors:  # structure is wrong; cross-checks would just add noise
        return errors, warnings

    def indexed(section):
        return list(enumerate(spec.get(section, [])))

    nodes = {n["id"]: i for i, n in indexed("nodes")}
    links = {l["id"]: i for i, l in indexed("links")}
    groups = {g["id"]: i for i, g in indexed("groups")}
    flows = {f["id"]: i for i, f in indexed("flows")}

    seen = {}
    for section in SECTIONS:
        for i, item in indexed(section):
            if item["id"] in seen:
                err((section, i, "id"), f"duplicate id (first used at {format_path(seen[item['id']])})")
            else:
                seen[item["id"]] = (section, i)

    for i, g in indexed("groups"):
        if "parent" in g and g["parent"] not in groups:
            err(("groups", i, "parent"), "refers to a group that does not exist")

    for i, n in indexed("nodes"):
        if "group" in n and n["group"] not in groups:
            err(("nodes", i, "group"), "refers to a group that does not exist")

    adj = {}
    for i, l in indexed("links"):
        for end in ("a", "b"):
            if l[end]["node"] not in nodes:
                err(("links", i, end, "node"), "refers to a node that does not exist")
        if l["kind"] == "tunnel":
            if "tunnel" not in l:
                err(("links", i), "a tunnel link needs a 'tunnel' block")
            for j, u in enumerate(l.get("tunnel", {}).get("over", [])):
                if u not in links:
                    err(("links", i, "tunnel", "over", j), "refers to a link that does not exist")
        elif "tunnel" in l:
            warn(("links", i, "tunnel"), f"ignored because the link's kind is {l['kind']}, not tunnel")
        if l["kind"] != "tunnel":  # tunnels are overlays, not hops
            a, b = l["a"]["node"], l["b"]["node"]
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)

    for i, f in indexed("flows"):
        if f["kind"] == "handshake":
            if "messages" not in f:
                err(("flows", i), "a handshake flow needs 'messages'")
            for j, m in enumerate(f.get("messages", [])):
                for k in ("from", "to"):
                    if m[k] not in nodes:
                        err(("flows", i, "messages", j, k), "refers to a node that does not exist")
        else:
            path = f.get("path")
            if not path:
                err(("flows", i), f"a {f['kind']} flow needs a 'path'")
                continue
            for j, n in enumerate(path):
                if n not in nodes:
                    err(("flows", i, "path", j), "refers to a node that does not exist")
            for j, (x, y) in enumerate(zip(path, path[1:]), 1):
                if x in nodes and y in nodes and y not in adj.get(x, set()):
                    err(("flows", i, "path", j), "no link joins this node to the previous one in the path")

    for i, s in indexed("scenes"):
        for j, fid in enumerate(s.get("flows", [])):
            if fid not in flows:
                err(("scenes", i, "flows", j), "refers to a flow that does not exist")
        for j, c in enumerate(s.get("changes", [])):
            t, st = c["target"], c["state"]
            if t in nodes:
                if st not in NODE_STATES:
                    err(("scenes", i, "changes", j, "state"),
                        "is not a node state; use one of: " + ", ".join(NODE_STATES))
            elif t in links:
                if st not in LINK_STATES:
                    err(("scenes", i, "changes", j, "state"),
                        "is not a link state; use one of: " + ", ".join(LINK_STATES))
            else:
                err(("scenes", i, "changes", j, "target"), "refers to no node and no link")

    notes = {a["id"]: a for a in spec.get("annotations", [])}
    for i, s in indexed("scenes"):
        for j, hl in enumerate(s.get("highlight", [])):
            an = notes.get(hl["note"])
            if not an:
                err(("scenes", i, "highlight", j, "note"), "refers to an annotation that does not exist")
            elif an["kind"] != "table":
                err(("scenes", i, "highlight", j, "note"), "refers to an annotation that is not a table")
            elif hl["row"] >= len(an.get("rows", [])):
                err(("scenes", i, "highlight", j, "row"), "that row does not exist in the table")
    for i, an in indexed("annotations"):
        if "at" in an and an["at"] not in nodes and an["at"] not in groups:
            err(("annotations", i, "at"), "must be the id of a node or a group")
        if "at" not in an and "pos" not in an:
            warn(("annotations", i), "no 'at' or 'pos'; it will be placed below the drawing")
        if an["kind"] == "table" and not an.get("rows"):
            err(("annotations", i), "a table needs 'rows'")
    for i, f in indexed("flows"):
        nat = f.get("nat")
        if nat and nat["at"] not in f.get("path", []):
            err(("flows", i, "nat", "at"), "is not a node on this flow's path")
        if f.get("action") and f["kind"] != "packet":
            warn(("flows", i, "action"), "only applies to packet flows")
    ha = {}
    for i, n in indexed("nodes"):
        if "ha" in n:
            ha.setdefault(n["ha"]["group"], []).append(i)
    for members in ha.values():
        if len(members) < 2:
            err(("nodes", members[0], "ha", "group"), "this HA group has only one member; it needs two")

    icon_ids = {i["id"] for i in MANIFEST["icons"]}
    installed = {i.split("/")[0] for i in icon_ids}
    style = (spec.get("meta") or {}).get("icons")
    if style:
        wanted = iconlib.VENDORS[style]["sets"] if style in iconlib.VENDORS else [style]
        if not any(s in installed for s in wanted):
            warn(("meta", "icons"), "those icons are not installed in this copy; using the default sets "
                                    "(add a vendor pack with scripts/add_icons.py)")
    neutral = {}  # vendor -> indices of nodes drawn with a neutral icon (their labels get the vendor tag)
    for i, n in indexed("nodes"):
        if "icon" in n:
            if iconlib.looks_like_path(n["icon"]):
                err(("nodes", i, "icon"), "must be an icon id such as netcasso/router, not a file path")
            elif n["icon"] not in icon_ids:
                err(("nodes", i, "icon"), "is not a known icon id")
            continue
        vendor = iconlib.node_vendor(n) or (str(n.get("vendor", "")).strip().lower() or None)
        entry = iconlib.resolve(n, spec)
        if entry is None:
            if n["type"] not in LABELLED_BOX_TYPES:
                warn(("nodes", i, "type"), "no icon for this type; a labelled box will be drawn")
        elif vendor and not any(entry["id"].startswith(s + "/")
                                for s in iconlib.VENDORS.get(vendor, {}).get("sets", [])):
            neutral.setdefault(vendor, []).append(i)
    if style and style not in iconlib.VENDORS:
        neutral = {}                      # the user chose one style for every node: not worth a warning
    for vendor, idx in neutral.items():
        who = vendor if vendor in iconlib.VENDORS else "this vendor"   # a known name, never free text
        first = spec["nodes"][idx[0]]
        warn(("nodes", idx[0], "vendor") if "vendor" in first else ("nodes", idx[0]),
             f"{_plural(len(idx), 'node')} of {who} drawn with neutral icons (this is the first); "
             f"their labels start with the vendor's short name unless the name already shows it")

    if spec.get("layout", {}).get("style") == "manual":
        for i, n in indexed("nodes"):
            if "pos" not in n:
                err(("nodes", i), "layout is manual but this node has no 'pos'")

    return errors, warnings


if __name__ == "__main__":  # python -m netcasso.engine.validate: the CLI lives in netcasso.cli
    from ..cli import validate_main
    raise SystemExit(validate_main(sys.argv[1:]))
