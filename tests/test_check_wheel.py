"""tools/check_wheel.py on small synthetic wheels: each rule fires, and a clean one passes."""
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("check_wheel", REPO / "tools" / "check_wheel.py")
cw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cw)

DI = "netcasso-0.0.0.dist-info"
SVG = "<svg xmlns='http://www.w3.org/2000/svg'/>"


def manifest(*entries):
    return json.dumps({"icons": [{"id": i, "file": f"{i}.svg", "license": lic} for i, lic in entries]})


def wheel(tmp_path, files):
    p = tmp_path / "netcasso-0.0.0-py3-none-any.whl"
    with zipfile.ZipFile(p, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return p


def clean():
    return {
        "netcasso/__init__.py": "",
        "netcasso/data/icons/manifest.json": manifest(("netcasso/router", "CC0-1.0"), ("carbon/router", "Apache-2.0")),
        "netcasso/data/icons/netcasso/router.svg": SVG,
        "netcasso/data/icons/carbon/router.svg": SVG,
        "netcasso/data/icons/carbon/LICENSE": "x",
        f"{DI}/licenses/LICENSE": "x",
        f"{DI}/licenses/NOTICE": "x",
        f"{DI}/METADATA": "x",
    }


def problems(tmp_path, files):
    return cw.check(wheel(tmp_path, files))[0]


def test_clean_wheel_passes(tmp_path):
    assert problems(tmp_path, clean()) == []


@pytest.mark.parametrize("top", ["tests", "skill", "tools"])
def test_never_shipped_folders(tmp_path, top):
    files = {**clean(), f"{top}/x.py": ""}
    assert any(f"{top}/ is in the wheel" in p for p in problems(tmp_path, files))


def test_unexpected_top_level(tmp_path):
    assert any("unexpected top-level" in p for p in problems(tmp_path, {**clean(), "docs/x.md": ""}))


@pytest.mark.parametrize("lic", ["LICENSE", "NOTICE"])
def test_licence_files_required(tmp_path, lic):
    files = clean()
    del files[f"{DI}/licenses/{lic}"]
    assert any(f"{lic} missing" in p for p in problems(tmp_path, files))


def test_vendor_folder_fails(tmp_path):
    files = {**clean(), "netcasso/data/icons/vendorx/router.svg": SVG}
    found = problems(tmp_path, files)
    assert any("icons/vendorx/: not a CC0-1.0/Apache-2.0" in p for p in found)
    assert any("vendorx/router.svg: SVG not listed" in p for p in found)


def test_non_free_licence_in_manifest_fails(tmp_path):
    files = {**clean(), "netcasso/data/icons/manifest.json":
             manifest(("netcasso/router", "CC0-1.0"), ("carbon/router", "vendor terms"))}
    found = problems(tmp_path, files)
    assert any("carbon/router has licence 'vendor terms'" in p for p in found)
    assert any("icons/carbon/: not a CC0-1.0/Apache-2.0" in p for p in found)


def test_missing_listed_file_fails(tmp_path):
    files = clean()
    del files["netcasso/data/icons/carbon/router.svg"]
    assert any("carbon/router.svg: listed in the manifest but not in the wheel" in p
               for p in problems(tmp_path, files))


def test_size_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(cw, "MAX_BYTES", 10)
    assert any("limit is 10 MB" in p for p in problems(tmp_path, clean()))
