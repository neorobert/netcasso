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
