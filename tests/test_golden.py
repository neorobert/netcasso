"""Golden tests: every example re-rendered and compared byte for byte with tests/golden/.

The engine runs as files, the way CLAUDE.md documents it, into pytest's tmp_path, so nothing
is written to the tree. Two things are neutralised here and only here (the engine is untouched):

- the render date in the title-block byline (render_svg.py: date.today()), static and animated
  SVG only, replaced by <DATE> on both sides; exactly one byline date is allowed per file;
- string hash randomisation: render_anim_svg.py iterates a set of node/link ids when it emits
  the scene-change flash rings, so their element order follows PYTHONHASHSEED. Every
  subprocess runs with PYTHONHASHSEED=0.

Run with --update-golden to rewrite the reference files after an intended change.

The same golden files are also checked in-process, through the public API (netcasso.api), with
no subprocess and no file: the CLI and the library must give the same bytes.

On Windows the renderers write CRLF today (E5), so every render golden fails there until
migration step 4 writes with newline="\n". Those tests are an expected failure on Windows only,
and only when the sole difference is the line endings: any other difference still fails, and a
pass fails too (strict), so the marker can't outlive the fix.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from netcasso import api

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skill" / "netcasso"
SCRIPTS = SKILL / "scripts"
EXAMPLES = REPO / "src" / "netcasso" / "data" / "examples"
GOLDEN = Path(__file__).resolve().parent / "golden"
ENV = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}

# the byline is the last text of the title block and ends with the date:
#   "[author · ]YYYY-MM-DD", "Scene: <caption>   ·   YYYY-MM-DD", "Animated · ...   ·   YYYY-MM-DD"
BYLINE_DATE = re.compile(r"(>|·\s+)\d{4}-\d{2}-\d{2}(</text>)")

# import example spec -> capture folder it is built from
IMPORTS = {"campus-cdp": "cisco-cdp", "dc-lldp": "multivendor-lldp"}

WINDOWS = sys.platform == "win32"


class E5LineEndings(AssertionError):
    """A render differs from its golden only by CRLF line endings (E5)."""


def compare(fresh, expected, where):
    if fresh == expected:
        return
    if "\r\n" in fresh and fresh.replace("\r\n", "\n") == expected:
        raise E5LineEndings(f"{where}: differs only by CRLF line endings (E5)")
    raise AssertionError(f"{where} differs from a fresh render")


def golden_name(spec):
    return f"import-{spec.stem}" if spec.parent.name == "import" else spec.stem


def outputs(spec):
    """(golden file name, script, extra args) for every output this example gets."""
    data = yaml.safe_load(spec.read_text(encoding="utf-8"))
    out = [("static.svg", "render_svg.py", ["--no-cache"])]
    for scene in data.get("scenes") or []:
        out.append((f"scene-{scene['id']}.svg", "render_svg.py", ["--scene", scene["id"], "--no-cache"]))
    if data.get("flows") or data.get("scenes"):
        out.append(("anim.svg", "render_anim_svg.py", []))
    out.append(("diagram.drawio", "render_drawio.py", []))
    return out


SPECS = sorted(EXAMPLES.glob("*.yaml")) + sorted((EXAMPLES / "import").glob("*.yaml"))
CASES = [pytest.param(spec, *o, id=f"{golden_name(spec)}/{o[0]}") for spec in SPECS for o in outputs(spec)]


def run(*args, cwd):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=cwd, env=ENV,
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, f"{args[0]} failed:\n{r.stdout}{r.stderr}"
    return r


def neutralise(name, text):
    if name.endswith(".svg"):
        text, n = BYLINE_DATE.subn(r"\1<DATE>\2", text)
        assert n <= 1, f"{n} byline dates found, expected at most one"
    return text


def test_examples_are_covered():
    assert len(SPECS) == 9, [s.name for s in SPECS]


@pytest.mark.xfail(WINDOWS, raises=E5LineEndings, strict=True,
                   reason="E5: CRLF on Windows, fixed by migration step 4")
@pytest.mark.parametrize("spec,name,script,extra", CASES)
def test_render_matches_golden(request, tmp_path, spec, name, script, extra):
    out = tmp_path / name
    run(SCRIPTS / script, spec, "-o", out, *extra, cwd=tmp_path)
    stray = list(tmp_path.glob("*.layout.json")) + list(spec.parent.glob("*.layout.json"))
    assert not stray, f"cache files written: {stray}"
    raw = out.read_bytes().decode("utf-8")              # keeps CRLF; works on 3.10
    fresh = neutralise(name, raw)
    golden = GOLDEN / golden_name(spec) / name
    if request.config.getoption("--update-golden"):
        # stored as rendered (real date); the comparison neutralises both sides
        golden.parent.mkdir(parents=True, exist_ok=True)
        golden.write_text(raw, encoding="utf-8", newline="")
        return
    assert golden.is_file(), f"missing {golden.relative_to(REPO)}: run pytest --update-golden"
    expected = neutralise(name, golden.read_bytes().decode("utf-8"))
    compare(fresh, expected, golden.relative_to(REPO))


def test_render_writes_only_its_output(tmp_path):
    """Migration step 3: no .layout.json, even without --no-cache (now an accepted no-op)."""
    spec = EXAMPLES / "fw-ha-failover.yaml"
    run(SCRIPTS / "render_svg.py", spec, "-o", tmp_path / "out.svg", cwd=tmp_path)
    run(SCRIPTS / "render_svg.py", spec, "-o", tmp_path / "nc.svg", "--no-cache", cwd=tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["nc.svg", "out.svg"]
    assert not list(spec.parent.glob("*.layout.json"))


def api_render(spec, script, extra):
    """What the API returns for one golden case: the string the CLI would write."""
    data = api.load_spec(spec.read_text(encoding="utf-8"))
    if script == "render_svg.py":
        scene = extra[extra.index("--scene") + 1] if "--scene" in extra else None
        return api.render_svg(data, scene=scene).svg
    if script == "render_anim_svg.py":
        return api.render_anim(data).svg
    return api.render_drawio(data, scenes="--no-scenes" not in extra).xml


@pytest.mark.parametrize("spec,name,script,extra", CASES)
def test_api_matches_golden(spec, name, script, extra):
    fresh = neutralise(name, api_render(spec, script, extra))
    golden = GOLDEN / golden_name(spec) / name
    assert golden.is_file(), f"missing {golden.relative_to(REPO)}: run pytest --update-golden"
    expected = neutralise(name, golden.read_bytes().decode("utf-8"))
    assert fresh == expected, f"{golden.relative_to(REPO)} differs from the API's render"


def test_compare_tells_line_endings_apart():
    compare("a\nb\n", "a\nb\n", "x")
    with pytest.raises(E5LineEndings):
        compare("a\r\nb\r\n", "a\nb\n", "x")
    with pytest.raises(AssertionError) as e:
        compare("a\r\nc\r\n", "a\nb\n", "x")
    assert not isinstance(e.value, E5LineEndings)


@pytest.mark.parametrize("spec_stem,captures", sorted(IMPORTS.items()))
def test_importer_matches_stored_spec(tmp_path, spec_stem, captures):
    """Freezes the importer's current behaviour on the example captures."""
    stored = EXAMPLES / "import" / f"{spec_stem}.yaml"
    title = yaml.safe_load(stored.read_text(encoding="utf-8"))["meta"]["title"]
    files = sorted((EXAMPLES / "import" / captures).glob("*.txt"))
    assert files, f"no captures in {captures}/"
    out = tmp_path / f"{spec_stem}.yaml"
    run(SCRIPTS / "import_neighbors.py", *files, "-o", out, "--title", title, cwd=tmp_path)
    assert out.read_text(encoding="utf-8") == stored.read_text(encoding="utf-8"), \
        f"importer output differs from examples/import/{spec_stem}.yaml"
