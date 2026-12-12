"""The API routes (Phase 3 4.6) over a real server, the render lock, and download file names."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from netcasso import api as lib
from netcasso.resources import DATA
from netcasso.server import app
from netcasso.server.security import slug
from server_helpers import api, running

CDP = DATA / "examples" / "import" / "cisco-cdp"
SPEC = "netcasso: 1\nmeta: {title: Lab core, date: '2026-01-02'}\nnodes:\n" \
       "  - {id: R1, type: router, label: R1}\n  - {id: SW1, type: switch-l2, label: SW1}\n" \
       "links:\n  - {id: l1, a: {node: R1}, b: {node: SW1}, kind: physical}\n"


@pytest.fixture(scope="module")
def srv():
    with running() as s:
        yield s


def captures():
    return [{"name": f"slot {i}", "text": p.read_text(encoding="utf-8")}
            for i, p in enumerate(sorted(CDP.glob("*.txt")), 1)]


# ---------------------------------------------------------------- /api/import
def test_import_the_three_cdp_captures(srv):
    r = api(srv, "/api/import", {"captures": captures()})
    assert r.status == 200
    out = r.json()
    assert out["summary"].startswith("7 devices (3 with captures), 8 links, 1 configs")
    assert out["rejected"] == []
    assert lib.validate(lib.load_spec(out["yaml"])).ok
    assert all(set(n) == {"kind", "device", "port", "text"} for n in out["notes"])


def test_import_rejects_a_junk_slot_by_name_and_keeps_the_rest(srv):
    caps = captures() + [{"name": "slot 4", "text": "nothing to see here\n"}]
    out = api(srv, "/api/import", {"captures": caps}).json()
    assert [j["name"] for j in out["rejected"]] == ["slot 4"]
    assert set(out["rejected"][0]) == {"name", "reason", "hint"}
    assert out["summary"].startswith("7 devices")


def test_import_nothing_imported_gives_no_yaml(srv):
    out = api(srv, "/api/import", {"captures": [{"name": "slot 1", "text": "junk"}]}).json()
    assert "yaml" not in out and len(out["rejected"]) == 1


def test_import_with_nothing_is_400(srv):
    r = api(srv, "/api/import", {"captures": []})
    assert r.status == 400 and r.json()["error"].startswith("nothing to import")


@pytest.mark.parametrize("body", [
    {"captures": "x"}, {"captures": [{"name": "a"}]}, {"captures": [{"text": 1}]},
    {"captures": [{"name": "a", "text": "t", "extra": 1}]}, {"captures": [], "csv": 3},
    {"captures": [{"text": "t"}], "options": {"anonymize": "yes"}},
    {"captures": [{"text": "t"}], "options": {"nope": True}}, {"captures": [], "other": 1},
    {"captures": [{"text": "t"}], "options": []},
])
def test_import_bad_shapes_are_400(srv, body):
    assert api(srv, "/api/import", body).status == 400


def test_import_options_reach_the_importer(srv):
    out = api(srv, "/api/import", {"captures": captures(),
                                   "options": {"anonymize": True, "title": "Anon"}}).json()
    spec = lib.load_spec(out["yaml"])
    assert spec["meta"]["title"] == "Anon"
    stored = lib.import_captures([lib.Capture(c["name"], c["text"]) for c in captures()],
                                 anonymize=True, title="Anon")
    assert spec == stored.spec


# ---------------------------------------------------------------- /api/preview
def test_preview_echoes_seq_and_returns_svg(srv):
    out = api(srv, "/api/preview", {"seq": 41, "yaml": SPEC}).json()
    assert out["seq"] == 41 and out["ok"] is True
    assert out["svg"] == lib.render_svg(lib.load_spec(SPEC)).svg
    assert out["errors"] == [] and out["can_animate"] is False


def test_preview_can_animate(srv):
    spec = SPEC + "flows:\n  - {id: f1, kind: packet, path: [R1, SW1]}\n"
    assert api(srv, "/api/preview", {"seq": 1, "yaml": spec}).json()["can_animate"] is True


@pytest.mark.parametrize("text,quotes", [("meta: [SECRET-abc", False), ("- SECRET-abc", False),
                                         ("nodes: SECRET-abc\n", True)])
def test_preview_invalid_spec_is_ok_false(srv, text, quotes):
    """YAML errors never quote the text. Schema errors (jsonschema's wording) may quote a value
    back to the page that sent it; it is never logged. Their wording is m5's (errors with
    path and line)."""
    r = api(srv, "/api/preview", {"seq": 2, "yaml": text})
    assert r.status == 200
    out = r.json()
    assert out["ok"] is False and out["seq"] == 2 and "svg" not in out
    assert out["errors"] and all(set(e) == {"message", "path", "line"} for e in out["errors"])
    if not quotes:
        assert b"SECRET" not in r.body


@pytest.mark.parametrize("seq", [-1, 1.5, True, "1", None, 2 ** 53])
def test_preview_bad_seq_is_400(srv, seq):
    assert api(srv, "/api/preview", {"seq": seq, "yaml": SPEC}).status == 400


# ---------------------------------------------------------------- /api/render
def test_render_svg_equals_the_library_and_names_the_file(srv):
    out = api(srv, "/api/render", {"yaml": SPEC, "format": "svg"}).json()
    assert out == {"content": lib.render_svg(lib.load_spec(SPEC)).svg, "filename": "lab-core.svg"}


@pytest.mark.parametrize("fmt,error", [("anim", "format not available yet"),
                                       ("drawio", "format not available yet"),
                                       ("raster-svg", "format not available yet"),
                                       ("png", "unknown format"), (None, "unknown format")])
def test_render_other_formats_are_400(srv, fmt, error):
    r = api(srv, "/api/render", {"yaml": SPEC, "format": fmt})
    assert (r.status, r.json()) == (400, {"error": error})


def test_render_invalid_spec_is_400(srv):
    r = api(srv, "/api/render", {"yaml": "netcasso: 1\nnodes: 3\n", "format": "svg"})
    assert r.status == 400 and r.json()["error"].startswith("cannot render:")


def test_engine_exception_is_500_without_its_text(srv, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("SECRET-from-engine")
    monkeypatch.setattr(lib, "render_svg", boom)
    r = api(srv, "/api/render", {"yaml": SPEC, "format": "svg"})
    assert (r.status, r.json()) == (500, {"error": "internal error in render"})
    r = api(srv, "/api/preview", {"seq": 1, "yaml": SPEC})
    assert (r.status, r.json()) == (500, {"error": "internal error in preview"})


# ---------------------------------------------------------------- one lock
def test_api_calls_never_overlap(monkeypatch):
    active, peak, guard = [0], [0], threading.Lock()
    real = lib.render_svg

    def slow(*a, **k):
        with guard:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.15)
        with guard:
            active[0] -= 1
        return real(*a, **k)

    monkeypatch.setattr(lib, "render_svg", slow)
    with running() as s:
        calls = [lambda: api(s, "/api/preview", {"seq": 1, "yaml": SPEC}),
                 lambda: api(s, "/api/render", {"yaml": SPEC, "format": "svg"})] * 2
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda f: f(), calls))
    assert [r.status for r in results] == [200] * 4
    assert peak[0] == 1


# ---------------------------------------------------------------- download file names
@pytest.mark.parametrize("title,name", [
    ("Lab core", "lab-core"), ("", "diagram"), (None, "diagram"), ("   ", "diagram"),
    ("!!!", "diagram"), ("Réseau d'été", "reseau-d-ete"), ("日本語", "diagram"),
    ("../../etc/passwd", "etc-passwd"), ("..", "diagram"), ("a\\b/c", "a-b-c"),
    ("a\x00b\x1fc\x7fd\ne", "a-b-c-d-e"), ("CON", "con-diagram"), ("con", "con-diagram"),
    ("Aux", "aux-diagram"), ("NUL", "nul-diagram"), ("PRN", "prn-diagram"),
    ("COM1", "com1-diagram"), ("LPT9", "lpt9-diagram"), ("com¹", "com1-diagram"),
    ("CON.svg", "con-svg"), ("console", "console"), ("COM10", "com10"), ("x" * 81, "x" * 80),
    ("a" * 79 + " b", "a" * 79), ("--Core--Edge--", "core-edge"),
])
def test_slug(title, name):
    assert slug(title) == name


@pytest.mark.parametrize("title", ["CON", "", "../x", "a" * 500, "\x00", "COM9", "lpt1", "é" * 90])
def test_slug_is_always_a_safe_file_name(title):
    s = slug(title)
    assert 0 < len(s) <= 80
    assert set(s) <= set("abcdefghijklmnopqrstuvwxyz0123456789-")
    assert ".." not in s and not s.startswith("-") and not s.endswith("-")
    assert s.split(".")[0] not in {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(10)} \
        | {f"lpt{i}" for i in range(10)}


def test_render_filename_uses_the_slug(srv):
    spec = SPEC.replace("title: Lab core", "title: 'COM1'")
    assert api(srv, "/api/render", {"yaml": spec, "format": "svg"}).json()["filename"] == "com1-diagram.svg"
    spec = SPEC.replace("title: Lab core", "title: ''")
    assert api(srv, "/api/render", {"yaml": spec, "format": "svg"}).json()["filename"] == "diagram.svg"
