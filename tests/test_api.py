"""The public API (migration step 2): data in, data out, nothing printed or written."""
import copy
import os
from pathlib import Path

import pytest

import netcasso
from netcasso import api
from netcasso.api import SpecError

EXAMPLES = Path(__file__).resolve().parent.parent / "src" / "netcasso" / "data" / "examples"
SPECS = sorted(EXAMPLES.glob("*.yaml")) + sorted((EXAMPLES / "import").glob("*.yaml"))
ANIMATED = {"dc-vpc-fex", "firewall-policy-drop-nat", "fw-ha-failover", "ikev2-pqc-handshake"}


def load(path):
    return api.load_spec(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", SPECS, ids=lambda p: p.stem)
def test_same_spec_object_twice(path):
    """Condition 4: the same spec object rendered twice gives the same bytes, and the caller's
    object is left as it was (the renderers modify their input, E2, so the API deep-copies)."""
    spec = load(path)
    snapshot = copy.deepcopy(spec)
    calls = [lambda: api.render_svg(spec).svg]
    for scene in spec.get("scenes") or []:
        calls.append(lambda sid=scene["id"]: api.render_svg(spec, scene=sid).svg)
    if api.can_animate(spec):
        calls.append(lambda: api.render_anim(spec).svg)
    calls.append(lambda: api.render_drawio(spec).xml)
    for call in calls:
        assert call() == call()
    assert spec == snapshot


@pytest.mark.parametrize("path", SPECS, ids=lambda p: p.stem)
def test_can_animate(path):
    assert api.can_animate(load(path)) == (path.stem in ANIMATED)


def test_results_carry_data(tmp_path, monkeypatch, capsys):
    """Nothing printed, nothing written: the results hold what the CLI used to print."""
    monkeypatch.chdir(tmp_path)
    spec = load(EXAMPLES / "fw-ha-failover.yaml")
    v = api.validate(spec)
    assert v.ok and v.errors == ()
    r = api.render_svg(spec)
    assert r.svg.startswith("<svg") and r.background.startswith("#")
    a = api.render_anim(spec)
    assert [s.id for s in a.scenes] == [s["id"] for s in spec["scenes"]]
    assert a.loop_s > 0 and all(s.t0 < s.t1 for s in a.scenes)
    d = api.render_drawio(spec)
    assert d.pages == 1 + len(spec["scenes"]) and d.xml.startswith("<mxfile")
    assert api.render_drawio(spec, scenes=False).pages == 1
    assert capsys.readouterr() == ("", "")
    assert os.listdir(tmp_path) == []


def test_invalid_spec_raises_with_issues():
    spec = {"netcasso": 1, "nodes": [{"id": "A", "type": "router"}], "links": []}
    v = api.validate(spec)
    assert not v.ok and all(isinstance(e, api.Issue) for e in v.errors)
    for render in (api.render_svg, api.render_anim, api.render_drawio):
        with pytest.raises(SpecError) as e:
            render(spec)
        assert e.value.issues == v.errors


def test_nothing_to_animate():
    spec = load(EXAMPLES / "fw-ha-lan.yaml")
    with pytest.raises(SpecError, match="nothing to animate") as e:
        api.render_anim(spec)
    assert e.value.issues == ()


def test_load_spec():
    assert api.load_spec("") == {}
    assert api.load_spec("netcasso: 1\n") == {"netcasso": 1}
    with pytest.raises(SpecError, match="not a mapping"):
        api.load_spec("- a\n- b\n")


def test_yaml_error_does_not_quote_input():
    """N-03: an error message gives a position, never the text around it."""
    marker = "SECRET-7f3a"
    with pytest.raises(SpecError) as e:
        api.load_spec(f"meta:\n  title: {marker}\n  note: [unclosed {marker}\n")
    assert marker not in str(e.value)
    assert "line " in str(e.value)


def test_package_exports_the_api():
    for name in ("load_spec", "validate", "render_svg", "render_anim", "render_drawio",
                 "can_animate", "SpecError", "Render"):
        assert getattr(netcasso, name) is getattr(api, name)
        assert name in netcasso.__all__
    with pytest.raises(AttributeError):
        netcasso.no_such_name
