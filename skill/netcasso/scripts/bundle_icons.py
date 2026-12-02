#!/usr/bin/env python3
"""Pack each icon set into one file: <icons>/<set>/_bundle.json ({file name: SVG text}).

Claude's skill upload accepts at most 200 files, and the Cisco sets alone hold ~600 SVGs.
The renderers read a loose SVG when present and fall back to the bundle, so:

  python3 scripts/bundle_icons.py                 # refresh bundles next to the loose SVGs
  python3 scripts/bundle_icons.py --strip ICONS   # in a COPY made for upload (its icons folder):
                                                  # bundle, then delete the loose SVGs there

Icons are stored byte for byte (nothing altered); LICENSE/NOTICE files stay as they are.
"""
import argparse
import json
import sys
from pathlib import Path

try:  # the installed package first (pip install -e . in the repo)
    import netcasso  # noqa: F401
except ImportError:  # else a built skill's lib/ or the repo's src/
    _here = Path(__file__).resolve().parent
    for _lib in (_here.parent / "lib", _here.parent.parent.parent / "src"):
        if (_lib / "netcasso" / "__init__.py").is_file():
            sys.path.insert(0, str(_lib))
            break
from netcasso import resources  # noqa: E402
from netcasso.engine.iconlib import read_svg  # noqa: E402

ICONS = Path(str(resources.ICON_DIR))


def bundle(icons, strip=False):
    icons = Path(icons)
    total = 0
    for d in sorted(p for p in icons.iterdir() if p.is_dir()):
        svgs = sorted(d.glob("*.svg"))
        if not svgs:
            continue
        old = json.loads((d / "_bundle.json").read_text(encoding="utf-8")) if (d / "_bundle.json").is_file() else {}
        old.update({f.name: read_svg(f) for f in svgs})
        (d / "_bundle.json").write_text(json.dumps(old, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
        total += len(old)
        if strip:
            for f in svgs:
                f.unlink()
        print(f"  {d.name:15s} {len(old):4d} icons")
    print(f"OK   {total} icons bundled{' (loose SVGs removed)' if strip else ''}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("icons", nargs="?", default=str(ICONS), help="icons folder (default: the package's)")
    ap.add_argument("--strip", action="store_true")
    a = ap.parse_args()
    if a.strip and Path(a.icons).resolve() == ICONS.resolve():
        sys.exit("--strip deletes the loose SVGs: run it on a copy made for upload, not on the package")
    bundle(a.icons, a.strip)
