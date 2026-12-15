"""Validation messages (O-P4-6, R-09, R-20): every error and warning names a path and a line and
never repeats a value from the spec, not even an id. Every value below carries SECRET; none may
come back in any message, through the library, `check_text` or the CLI."""
import pytest

from netcasso import api, cli
from netcasso.engine import iconlib, yamlpos

# Trips every cross-check once. Ids, labels and references all carry SECRET.
CROSS = """\
netcasso: 1
meta:
  title: SECRET-title
groups:
  - id: SECRET-g1
    label: SECRET-group
    kind: zone
    parent: SECRET-nogroup
nodes:
  - id: SECRET-r1
    type: router
    label: SECRET-label
    group: SECRET-nogroup
    ha: {group: SECRET-ha, role: primary}
  - id: SECRET-r2
    type: router
    label: SECRET-label
    icon: ../SECRET/x.svg
  - id: SECRET-r3
    type: router
    label: SECRET-label
    icon: SECRET-unknown
  - id: SECRET-r1
    type: amf
    label: SECRET-label
links:
  - id: SECRET-l1
    a: {node: SECRET-r1}
    b: {node: SECRET-nonode}
    kind: physical
    tunnel: {type: gre}
  - id: SECRET-l2
    a: {node: SECRET-r1}
    b: {node: SECRET-r2}
    kind: tunnel
  - id: SECRET-l3
    a: {node: SECRET-r1}
    b: {node: SECRET-r2}
    kind: tunnel
    tunnel:
      type: gre
      over: [SECRET-nolink]
flows:
  - id: SECRET-f1
    kind: handshake
  - id: SECRET-f2
    kind: handshake
    action: drop
    messages:
      - {from: SECRET-r1, to: SECRET-nonode}
  - id: SECRET-f3
    kind: packet
  - id: SECRET-f4
    kind: packet
    path: [SECRET-r1, SECRET-nonode, SECRET-r3]
    nat: {at: SECRET-r2, text: SECRET-nat}
  - id: SECRET-f5
    kind: packet
    path: [SECRET-r1, SECRET-r3]
scenes:
  - id: SECRET-s1
    flows: [SECRET-noflow]
    changes:
      - {target: SECRET-r1, state: cut}
      - {target: SECRET-l1, state: down}
      - {target: SECRET-notarget, state: up}
    highlight:
      - {note: SECRET-nonote, row: 0}
      - {note: SECRET-a1, row: 0}
      - {note: SECRET-a2, row: 5}
annotations:
  - id: SECRET-a1
    kind: note
    at: SECRET-noat
  - id: SECRET-a2
    kind: table
    rows: [[SECRET-cell]]
  - id: SECRET-a3
    kind: table
"""

CROSS_ERRORS = [
    'nodes/3/id (line 23): duplicate id (first used at nodes/0)',
    'groups/0/parent (line 8): refers to a group that does not exist',
    'nodes/0/group (line 13): refers to a group that does not exist',
    'links/0/b/node (line 29): refers to a node that does not exist',
    "links/1 (line 32): a tunnel link needs a 'tunnel' block",
    'links/2/tunnel/over/0 (line 42): refers to a link that does not exist',
    "flows/0 (line 44): a handshake flow needs 'messages'",
    'flows/1/messages/0/to (line 50): refers to a node that does not exist',
    "flows/2 (line 51): a packet flow needs a 'path'",
    'flows/3/path/1 (line 55): refers to a node that does not exist',
    'flows/4/path/1 (line 59): no link joins this node to the previous one in the path',
    'scenes/0/flows/0 (line 62): refers to a flow that does not exist',
    'scenes/0/changes/0/state (line 64): is not a node state; use one of: up, down, degraded, active, standby',
    'scenes/0/changes/1/state (line 65): is not a link state; use one of: up, cut, degraded, blocked',
    'scenes/0/changes/2/target (line 66): refers to no node and no link',
    'scenes/0/highlight/0/note (line 68): refers to an annotation that does not exist',
    'scenes/0/highlight/1/note (line 69): refers to an annotation that is not a table',
    'scenes/0/highlight/2/row (line 70): that row does not exist in the table',
    'annotations/0/at (line 74): must be the id of a node or a group',
    "annotations/2 (line 78): a table needs 'rows'",
    "flows/3/nat/at (line 56): is not a node on this flow's path",
    'nodes/0/ha/group (line 14): this HA group has only one member; it needs two',
    'nodes/1/icon (line 18): must be an icon id such as netcasso/router, not a file path',
    'nodes/2/icon (line 22): is not a known icon id',
]
CROSS_WARNINGS = [
    "links/0/tunnel (line 31): ignored because the link's kind is physical, not tunnel",
    "annotations/1 (line 75): no 'at' or 'pos'; it will be placed below the drawing",
    "annotations/2 (line 78): no 'at' or 'pos'; it will be placed below the drawing",
    'flows/1/action (line 48): only applies to packet flows',
]


def texts(v):
    return [str(i) for i in v.errors], [str(i) for i in v.warnings]


def no_secret(v):
    for i in v.errors + v.warnings:
        assert "SECRET" not in str(i), str(i)


def test_every_cross_check_names_a_path_and_a_line():
    spec, v = api.check_text(CROSS)
    assert spec is not None
    assert texts(v) == (CROSS_ERRORS, CROSS_WARNINGS)
    no_secret(v)


def test_each_line_holds_the_key_it_names():
    lines = CROSS.splitlines()
    _, v = api.check_text(CROSS)
    for i in v.errors + v.warnings:
        last = i.path.rsplit("/", 1)[-1]
        if not last.isdigit():
            assert f"{last}:" in lines[i.line - 1] or "- " in lines[i.line - 1], str(i)


def test_validate_without_text_has_paths_but_no_lines():
    v = api.validate(api.load_spec(CROSS))
    assert [(i.path, i.line) for i in v.errors][:2] == [("nodes/3/id", None), ("groups/0/parent", None)]
    assert str(v.errors[0]) == "nodes/3/id: duplicate id (first used at nodes/0)"


def test_crlf_gives_the_same_lines():
    assert texts(api.check_text(CROSS.replace("\n", "\r\n"))[1]) == (CROSS_ERRORS, CROSS_WARNINGS)


BASE = """\
netcasso: 1
meta:
  title: SECRET-title
nodes:
  - id: SECRET-r1
    type: router
    label: SECRET-label
"""


@pytest.mark.parametrize("tail,expected", [
    # each schema keyword: worded from the schema, never from the value
    ("links:\n  - id: SECRET-l1\n    a: {node: SECRET-r1}\n    b: {node: SECRET-r1}\n",
     ["links/0 (line 9): 'kind' is required"]),
    ("links:\n  - id: SECRET-l1\n    a: {node: SECRET-r1}\n    b: {node: SECRET-r1}\n    kind: SECRET-kind\n",
     ["links/0/kind (line 12): must be one of: physical, lag, vpc-peer, vpc-keepalive, ha-heartbeat, "
      "tunnel, wireless, wan, logical, mgmt"]),
    ("  - id: SECRET-r2\n    type: SECRET-type\n    label: x\n",
     ["nodes/1/type (line 9): is not one of the 43 allowed values"]),
    ("  - id: SECRET-r2\n    type: router\n    label: [SECRET-list]\n",
     ["nodes/1/label (line 10): must be text"]),
    ("  - id: SECRET r2 bad\n    type: router\n    label: x\n",
     ["nodes/1/id (line 8): must start with a letter or digit and use only letters, digits, '_', '.' "
      "and '-'"]),
    ("  - id: SECRET-r2\n    type: router\n    label: x\n    SECRET-key: 1\n",
     ["nodes/1 (line 11): has a key that is not allowed here"]),
    ("groups: SECRET-groups\n", ["groups (line 8): must be a list"]),
])
def test_schema_messages(tail, expected):
    spec, v = api.check_text(BASE + tail)
    assert [str(i) for i in v.errors] == expected
    no_secret(v)


@pytest.mark.parametrize("text,expected", [
    ("netcasso: 2\nmeta: {title: SECRET}\nnodes: [{id: SECRET-r1, type: router, label: SECRET}]\n", ["netcasso (line 1): must be 1"]),
    ("netcasso: 1\nnodes: [{id: SECRET-r1, type: router, label: SECRET}]\n", ["(root) (line 1): 'meta' is required"]),
    ("netcasso: 1\nmeta:\n  title: SECRET\n  canvas: 16:9\nnodes: [{id: SECRET-r1, type: router, label: SECRET}]\n",
     ['meta/canvas (line 4): got a number; quote the ratio, e.g. canvas: "16:9"']),
    ("netcasso: 1\nmeta:\n  title: SECRET\n  date: '2026-02-30'\nnodes: [{id: SECRET-r1, type: router, label: SECRET}]\n",
     ["meta/date (line 4): not a calendar date; use YYYY-MM-DD"]),
    ("netcasso: 1\nmeta:\n  title: SECRET\n  date: 'SECRET'\nnodes: [{id: SECRET-r1, type: router, label: SECRET}]\n",
     ["meta/date (line 4): must be a date written YYYY-MM-DD"]),
])
def test_root_and_meta_messages(text, expected):
    _, v = api.check_text(text)
    assert [str(i) for i in v.errors] == expected
    no_secret(v)


def test_required_lists_each_missing_key_once():
    _, v = api.check_text(BASE + "links:\n  - id: SECRET-l1\n")
    assert [str(i) for i in v.errors] == [f"links/0 (line 9): '{k}' is required" for k in ("a", "b", "kind")]


def test_manual_layout_needs_pos():
    _, v = api.check_text(BASE + "# a comment line counts too\nlayout: {style: manual}\n")
    assert [str(i) for i in v.errors] == ["nodes/0 (line 5): layout is manual but this node has no 'pos'"]
    no_secret(v)


def test_icon_set_not_installed_warning():
    _, v = api.check_text(BASE.replace("  title: SECRET-title\n", "  title: SECRET-title\n  icons: cisco\n"))
    assert [str(i) for i in v.warnings] == [
        "meta/icons (line 4): those icons are not installed in this copy; using the default sets "
        "(add a vendor pack with scripts/add_icons.py)"]


def test_no_icon_for_type_warning(monkeypatch):
    # every shipped type has an icon today; a user pack may change that (m8)
    monkeypatch.setattr(iconlib, "resolve", lambda node, spec: None)
    _, v = api.check_text(BASE)
    assert [str(i) for i in v.warnings] == [
        "nodes/0/type (line 6): no icon for this type; a labelled box will be drawn"]


NO_ICONS = ("No vendor icons installed: vendor shown in the subtitle and labels; "
            "add vendor icons with add_icons.py")


@pytest.mark.parametrize("vendor", ["cisco", "SECRET-vendor"])
def test_neutral_vendor_icons_give_one_info_line_and_no_warning(vendor):
    two = BASE.replace("label: SECRET-label", f"label: SECRET-label\n    vendor: {vendor}")
    _, v = api.check_text(two)
    assert not v.warnings
    assert [str(i) for i in v.info] == [NO_ICONS]
    assert "SECRET" not in NO_ICONS and "this vendor" not in NO_ICONS


def test_no_vendor_no_info_line():
    _, v = api.check_text(BASE)
    assert v.info == ()


def test_installed_vendor_icons_give_no_info_line(monkeypatch):
    sets = {**iconlib.VENDORS["cisco"], "sets": ["netcasso"]}     # pretend a pack for cisco is installed
    monkeypatch.setitem(iconlib.VENDORS, "cisco", sets)
    _, v = api.check_text(BASE.replace("label: SECRET-label", "label: SECRET-label\n    vendor: cisco"))
    assert v.info == ()


@pytest.mark.parametrize("text,line", [
    ("nodes: [SECRET-a\n", 2),
    ("meta:\n  title: x\n\tbad: SECRET\n", 3),        # a tab: PyYAML quotes the character
    ("a: *SECRET_alias\n", 1),                       # PyYAML quotes the alias name
    ("a: &SECRET x\nb: &SECRET y\n", 2),
    ("a: !SECRET-tag z\n", 1),
    ("- SECRET\n", 1),
])
def test_yaml_errors_never_quote_the_text(text, line):
    spec, v = api.check_text(text)
    assert spec is None and not v.warnings and len(v.errors) == 1
    e = v.errors[0]
    assert e.line == line and e.path is None
    assert "SECRET" not in str(e) and "'" not in e.message.split(": ", 1)[-1], str(e)


def test_anchors_aliases_and_merge_keys_get_lines():
    text = ("netcasso: 1\nmeta: {title: x}\n"
            "base: &b {type: router, label: x}\n"
            "nodes:\n  - <<: *b\n    id: R1\n  - <<: *b\n    id: R2\n    size: SECRET\n")
    _, v = api.check_text(text)
    assert [str(i) for i in v.errors][-1].startswith("nodes/1/size (line 9): must be one of:")


def test_yamlpos_load_equals_safe_load_and_lines_fall_back_to_the_parent():
    import yaml
    data, lines = yamlpos.load(CROSS)
    assert data == yaml.safe_load(CROSS)
    assert lines[("links", 0, "b", "node")] == 29
    assert yamlpos.line_of(lines, ("links", 0, "b", "node", "missing", 3)) == 29
    assert yamlpos.line_of({}, ("x",)) is None
    assert yamlpos.load("") == (None, {})


def test_recursive_alias_does_not_loop():
    data, lines = yamlpos.load("a: &x [1, *x]\n")
    assert lines[("a",)] == 1


def test_cli_prints_paths_and_lines_without_values(tmp_path, capsys):
    f = tmp_path / "spec.yaml"
    f.write_text(CROSS, encoding="utf-8", newline="\n")
    assert cli.main(["validate", str(f)]) == 1
    out = capsys.readouterr().out
    assert "SECRET" not in out
    assert f"  ERROR   {CROSS_ERRORS[0]}\n" in out and f"  warning {CROSS_WARNINGS[0]}\n" in out
    bad = tmp_path / "bad.yaml"
    bad.write_text("a: *SECRET\n", encoding="utf-8", newline="\n")
    assert cli.main(["validate", str(bad)]) == 1
    out = capsys.readouterr().out
    assert "SECRET" not in out and "cannot read: line 1: YAML error at line 1" in out
