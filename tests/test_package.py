"""The package itself: layout rules, data lookup, and the dependency floors (m1)."""
import re
from pathlib import Path

import netcasso
from netcasso import resources
from netcasso.engine import iconlib

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "src" / "netcasso"


def test_no_sys_path_in_package():
    bad = [f"{p.relative_to(REPO)}:{n}"
           for p in sorted(SRC.rglob("*.py"))
           for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
           if "sys.path" in line]
    assert not bad, bad


def test_version():
    assert re.fullmatch(r"\d+\.\d+\.\d+(\.dev\d+)?", netcasso.__version__)


def test_resources_load_schema_and_manifest():
    assert resources.SCHEMA["type"] == "object"
    assert resources.MANIFEST["icons"]
    assert resources.MANIFEST["default_sets"]


def test_engine_shares_one_manifest():
    from netcasso.engine import render_svg, validate
    assert iconlib.MANIFEST is resources.MANIFEST
    assert validate.MANIFEST is resources.MANIFEST
    assert render_svg.MANIFEST is resources.MANIFEST
    assert validate.SCHEMA is resources.SCHEMA


def test_every_manifest_icon_is_packaged():
    missing = []
    for icon in resources.MANIFEST["icons"]:
        try:
            iconlib.icon_text(icon["file"])
        except FileNotFoundError:
            missing.append(icon["file"])
    assert not missing, missing


def _floors(lines):
    out = {}
    for line in lines:
        m = re.match(r'\s*"?([A-Za-z0-9_.-]+)\s*(?:>=|==)\s*([0-9][^,";\s]*)', line)
        if m:
            out[m.group(1).lower()] = m.group(2)
    return out


def test_floors_match_requirements_min():
    """pyproject.toml's lower bounds are exactly what the min-versions job installs."""
    text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    deps = re.search(r"^dependencies = \[(.*?)^\]", text, re.M | re.S).group(1)
    declared = _floors(deps.splitlines())
    pinned = _floors(line for line in (REPO / "requirements-min.txt").read_text(encoding="utf-8").splitlines()
                     if not line.lstrip().startswith("#"))
    assert set(declared) == {"pyyaml", "jsonschema"}
    assert declared == pinned


def _pins(path):
    out = {}
    for line in (REPO / path).read_text(encoding="utf-8").splitlines():
        line = line.split("#")[0].strip()
        if "==" in line and ";" not in line:
            name, ver = line.split("==")
            out[name.strip().lower()] = ver.strip()
    return out


def test_constraints_agree_with_requirements_dev():
    dev, cons = _pins("requirements-dev.txt"), _pins("constraints.txt")
    assert dev and all(cons.get(k) == v for k, v in dev.items()), (dev, cons)


def test_print_and_exit_only_in_cli():
    """ADR 0002: the library never prints or exits; cli.py is the only front end."""
    import ast
    bad = []
    for p in sorted(SRC.rglob("*.py")):
        if p.name == "cli.py" and p.parent == SRC:
            continue
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            if (isinstance(f, ast.Name) and f.id in ("print", "exit", "quit")) or \
               (isinstance(f, ast.Attribute) and f.attr == "exit" and isinstance(f.value, ast.Name)
                    and f.value.id in ("sys", "os")):
                bad.append(f"{p.relative_to(REPO)}:{node.lineno}")
    assert not bad, bad


def test_every_write_sets_newline():
    """Migration step 4 (E5, N-08): text is written with LF on every OS, so every write_text and
    every text open() for writing passes newline=."""
    import ast
    bad = []
    for top in ("src", "skill", "tools"):
        for p in sorted((REPO / top).rglob("*.py")):
            for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
                if not isinstance(node, ast.Call):
                    continue
                f = node.func
                kw = {k.arg for k in node.keywords}
                if isinstance(f, ast.Attribute) and f.attr == "write_text":
                    if "newline" not in kw:
                        bad.append(f"{p.relative_to(REPO)}:{node.lineno}")
                elif (isinstance(f, ast.Name) and f.id == "open") or \
                        (isinstance(f, ast.Attribute) and f.attr == "open"):
                    mode = [a for a in node.args[1:2] if isinstance(a, ast.Constant)] + \
                           [k.value for k in node.keywords if k.arg == "mode" and isinstance(k.value, ast.Constant)]
                    m = mode[0].value if mode else "r"
                    if isinstance(m, str) and set(m) & set("wax") and "b" not in m and "newline" not in kw:
                        bad.append(f"{p.relative_to(REPO)}:{node.lineno}")
    assert not bad, bad


# ---------------------------------------------------------------- N-07 bench tools (m5)
def test_synthetic_spec_is_valid_generic_and_deterministic():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import synthetic
    from netcasso import api
    text = synthetic.text(4, 100)
    assert text == synthetic.text(4, 100)
    spec, v = api.check_text(text)
    assert v.ok, [str(e) for e in v.errors]
    assert len(spec["nodes"]) == 100 and sum(n["tier"] == "spine" for n in spec["nodes"]) == 4
    assert api.can_animate(spec)
    for n in spec["nodes"]:
        if "sublabel" in n:
            assert n["sublabel"].startswith(("192.0.2.", "198.51.100.", "203.0.113."))
