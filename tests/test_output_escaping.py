"""Text from a spec reaches every output as text, never as markup or script.

A downloaded SVG opened in a browser runs any <script> or on*= handler it contains, and draw.io
renders `html=1` labels as HTML. The spec below carries hostile strings in every free-text field;
the outputs are parsed (not searched) so escaped text that merely mentions `onload=` passes:
  - SVG, static and animated: no script or foreignObject element, no on* attribute, no
    `javascript:` in any attribute;
  - draw.io: the same on the XML, then each label parsed as the HTML draw.io renders;
  - in every format, each hostile string comes back intact as text.
raster-svg joins FORMATS when it exists (m9, migration step 10).
"""
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import pytest

from netcasso import api

PAYLOADS = ["<script>alert(1)</script>", '"><svg onload=x>', "javascript:x", "& < > \" '"]
ALL = " ".join(PAYLOADS)


def _p(i):
    return PAYLOADS[i % len(PAYLOADS)]


SPEC = {
    "netcasso": 1,
    "meta": {"title": ALL, "subtitle": ALL, "author": ALL, "date": "2026-01-01"},
    "groups": [{"id": "g1", "label": _p(0), "kind": "zone"}],
    "nodes": [
        {"id": "a", "type": "router", "label": _p(0), "sublabel": _p(1), "model": _p(2),
         "notes": _p(3), "group": "g1"},
        {"id": "b", "type": "switch-l2", "label": _p(1), "sublabel": _p(2), "notes": _p(0)},
        {"id": "c", "type": "server", "label": _p(3), "sublabel": _p(0)},
    ],
    "links": [
        {"id": "l1", "a": {"node": "a", "port": _p(0)}, "b": {"node": "b", "port": _p(1)},
         "kind": "physical", "label": _p(2), "speed": _p(3)},
        {"id": "l2", "a": {"node": "b", "port": _p(2)}, "b": {"node": "c", "port": _p(3)},
         "kind": "physical", "label": _p(0)},
    ],
    "flows": [
        {"id": "f1", "label": _p(1), "kind": "packet", "path": ["a", "b", "c"],
         "nat": {"at": "b", "text": _p(0)}},
        {"id": "f2", "label": _p(2), "kind": "handshake",
         "messages": [{"from": "a", "to": "b", "label": _p(3)}, {"from": "b", "to": "a", "label": _p(0)}]},
    ],
    "annotations": [
        {"id": "tb", "kind": "table", "title": _p(1), "header": [_p(0), _p(1)],
         "rows": [[_p(2), _p(3)], [_p(0), _p(1)]], "at": "a"},
        {"id": "nt", "kind": "note", "title": _p(2), "text": ALL, "at": "c"},
    ],
    "scenes": [
        {"id": "s1", "caption": _p(0), "flows": ["f1"], "highlight": [{"note": "tb", "row": 1}]},
        {"id": "s2", "caption": _p(1), "flows": ["f2"]},
    ],
}

FORMATS = {
    "svg": lambda: api.render_svg(SPEC).svg,
    "svg-scene": lambda: api.render_svg(SPEC, scene="s1").svg,
    "anim": lambda: api.render_anim(SPEC).svg,
    "drawio": lambda: api.render_drawio(SPEC).xml,
}


def _local(name):
    return name.rsplit("}", 1)[-1].lower()


def _check_attrs(where, attrs):
    for k, v in attrs:
        assert not _local(k).startswith("on"), f"{where}: event handler attribute {k}"
        assert "javascript:" not in (v or "").lower(), f"{where}: javascript: in attribute {k}"


class _Label(HTMLParser):
    """A draw.io html=1 label as the browser would build it: tags with attributes, and text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.text = [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, attrs))

    handle_startendtag = handle_starttag

    def handle_data(self, data):
        self.text.append(data)


def _texts(fmt, root):
    """All the text a reader sees, and an assertion pass over every element."""
    out = []
    for el in root.iter():
        tag = _local(el.tag)
        assert tag not in ("script", "foreignobject"), f"{fmt}: <{tag}> element"
        attrs = list(el.attrib.items())
        if fmt == "drawio" and "value" in el.attrib:
            attrs = [(k, v) for k, v in attrs if k != "value"]
            label = _Label()
            label.feed(el.attrib["value"])
            label.close()
            for t, a in label.tags:
                assert t != "script", f"drawio label: <script> element"
                _check_attrs(f"drawio label <{t}>", a)
            out.append("".join(label.text))
        _check_attrs(f"{fmt} <{tag}>", attrs)
        if fmt != "drawio":
            out.append(el.text or "")
            out.append(el.tail or "")
    return out


def test_spec_is_valid():
    assert api.validate(SPEC).ok


@pytest.mark.parametrize("fmt", FORMATS)
def test_hostile_text_stays_text(fmt):
    out = FORMATS[fmt]()
    assert not re.search(r"<\s*script", out, re.I), "raw <script in the output"
    root = ET.fromstring(out)                     # also proves the output is well-formed XML
    text = "\n".join(_texts("drawio" if fmt == "drawio" else "svg", root))
    for payload in PAYLOADS:
        assert payload in text, f"{payload!r} did not survive as text"
