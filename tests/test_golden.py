"""Golden tests: every example re-rendered and compared byte for byte with tests/golden/.

The engine runs as files, the way CLAUDE.md documents it, into pytest's tmp_path, so nothing
is written to the tree.

One thing is neutralised here and only here: the date in the title-block byline, static and
animated SVG only, replaced by <DATE> on both sides; at most one byline date is allowed per file.
The stored goldens carry their real render dates, so the neutraliser stays until a deliberate
regeneration (ADR 0006). The subprocesses also run with SOURCE_DATE_EPOCH=0, so a run that
crosses midnight can't differ; tests/test_date.py checks the date precedence itself.

The hash seed is not pinned (migration step 5): every subprocess inherits the caller's
PYTHONHASHSEED or gets a random one. tests/test_seeds.py compares renders across seeds.

Run with --update-golden to rewrite the reference files after an intended change.

The same golden files are also checked in-process, through the public API (netcasso.api), with
no subprocess and no file: the CLI and the library must give the same bytes.

Every output is written with newline="\n" (migration step 4, E5), so the files are identical on
every OS: the CLI test also checks that no output contains a carriage return.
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
ENV = {**os.environ, "SOURCE_DATE_EPOCH": "0", "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"}

# the byline is the last text of the title block and ends with the date:
#   "[author · ]YYYY-MM-DD", "Scene: <caption>   ·   YYYY-MM-DD", "Animated · ...   ·   YYYY-MM-DD"
BYLINE_DATE = re.compile(r"(>|·\s+)\d{4}-\d{2}-\d{2}(</text>)")

# import example spec -> capture folder it is built from
IMPORTS = {"campus-cdp": "cisco-cdp", "dc-lldp": "multivendor-lldp"}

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


@pytest.mark.parametrize("spec,name,script,extra", CASES)
def test_render_matches_golden(request, tmp_path, spec, name, script, extra):
    out = tmp_path / name
    run(SCRIPTS / script, spec, "-o", out, *extra, cwd=tmp_path)
    stray = list(tmp_path.glob("*.layout.json")) + list(spec.parent.glob("*.layout.json"))
    assert not stray, f"cache files written: {stray}"
    data = out.read_bytes()
    assert b"\r" not in data, f"{name}: carriage return in the output (E5)"
    raw = data.decode("utf-8")
    fresh = neutralise(name, raw)
    golden = GOLDEN / golden_name(spec) / name
    if request.config.getoption("--update-golden"):
        # stored as rendered (real date); the comparison neutralises both sides
        golden.parent.mkdir(parents=True, exist_ok=True)
        golden.write_text(raw, encoding="utf-8", newline="")
        return
    assert golden.is_file(), f"missing {golden.relative_to(REPO)}: run pytest --update-golden"
    expected = neutralise(name, golden.read_bytes().decode("utf-8"))
    assert fresh == expected, f"{golden.relative_to(REPO)} differs from a fresh render"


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


@pytest.mark.parametrize("order", ["sorted", "reversed"])
@pytest.mark.parametrize("spec_stem,captures", sorted(IMPORTS.items()))
def test_importer_matches_stored_spec(tmp_path, spec_stem, captures, order):
    """Freezes the importer's behaviour on the example captures, through the CLI, in either file
    order (captures are sorted by hostname inside; every order: tests/test_import.py)."""
    stored = EXAMPLES / "import" / f"{spec_stem}.yaml"
    title = yaml.safe_load(stored.read_text(encoding="utf-8"))["meta"]["title"]
    files = sorted((EXAMPLES / "import" / captures).glob("*.txt"))
    assert files, f"no captures in {captures}/"
    if order == "reversed":
        files.reverse()
    out = tmp_path / f"{spec_stem}.yaml"
    run(SCRIPTS / "import_neighbors.py", *files, "-o", out, "--title", title, cwd=tmp_path)
    assert out.read_bytes() == stored.read_bytes(), \
        f"importer output differs from examples/import/{spec_stem}.yaml"
