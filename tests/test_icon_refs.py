"""A node's `icon:` is a manifest id, never a file path (from m8 the user icons folder joins
the manifest, ADR 0012). The validator rejects path-like and unknown values with a message that
names the node only; the renderers, even called without validation, read no file for them."""
import copy

import pytest

from netcasso import api
from netcasso.engine import iconlib, render_anim_svg, render_drawio, render_svg

PATHS = ["../../etc/passwd", "netcasso/../../../pyproject.toml", "/etc/passwd", "~/.ssh/id_ed25519",
         "C:\\Windows\\win.ini", "C:/Windows/win.ini", "netcasso\\router", "\\\\server\\share\\x.svg"]
UNKNOWN = ["no-such-set/router", "router", "netcasso/no-such-icon", ""]
MARK = "SECRET-MARK"   # appended to each value: it must never come back in a message


def spec_with(icon):
    return {
        "netcasso": 1,
        "meta": {"title": "Icons", "date": "2026-01-01"},
        "nodes": [{"id": "R1", "type": "router", "label": "R1", "icon": icon},
                  {"id": "SW1", "type": "switch-l2", "label": "SW1", "icon": icon}],
        "links": [{"id": "l1", "a": {"node": "R1"}, "b": {"node": "SW1"}, "kind": "physical"}],
        "flows": [{"id": "f1", "kind": "packet", "path": ["R1", "SW1"]}],
    }


@pytest.mark.parametrize("icon", PATHS)
def test_validator_rejects_paths(icon):
    errors = [e.message for e in api.validate(spec_with(icon + MARK)).errors]
    assert errors == [f"node {n}: icon must be an icon id such as 'netcasso/router', not a file path"
                      for n in ("R1", "SW1")]


@pytest.mark.parametrize("icon", UNKNOWN)
def test_validator_rejects_unknown_ids(icon):
    errors = [e.message for e in api.validate(spec_with(icon + MARK)).errors]
    assert errors == [f"node {n}: icon is not a known icon id" for n in ("R1", "SW1")]
    assert not any(MARK in e for e in errors)


def test_known_id_is_accepted():
    assert api.validate(spec_with("netcasso/router")).ok


@pytest.mark.parametrize("icon", PATHS + UNKNOWN + [["a", "list"], 7])
def test_resolve_never_returns_an_entry(icon):
    assert iconlib.resolve({"id": "R1", "type": "router", "icon": icon}, {}) is None


@pytest.mark.parametrize("icon", PATHS)
def test_renderers_read_no_file(icon, monkeypatch):
    """The engine renderers, called directly (no validation in front), draw a labelled box and
    open nothing: icon_text and read_svg are the only ways an icon file is read."""
    calls = []
    monkeypatch.setattr(iconlib, "icon_text", lambda f: calls.append(f) or "")
    monkeypatch.setattr(iconlib, "read_svg", lambda p: calls.append(p) or "")
    spec = spec_with(icon)
    svg, _layout, _w = render_svg.render(copy.deepcopy(spec), None, byline_date="2026-01-01")
    anim = render_anim_svg.build(copy.deepcopy(spec), byline_date="2026-01-01")[0]
    xml = render_drawio.build(copy.deepcopy(spec))[0]
    assert calls == []
    for out in (svg, anim, xml):
        assert "passwd" not in out and "win.ini" not in out and "pyproject" not in out
