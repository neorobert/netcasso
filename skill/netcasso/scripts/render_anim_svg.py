#!/usr/bin/env python3
"""Render a Netcasso spec with flows/scenes to a looping animated SVG.

Shim: the engine lives in the netcasso package (netcasso.engine.render_anim_svg, ADR 0002).
"""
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
from netcasso.engine import render_anim_svg  # noqa: E402

if __name__ == "__main__":
    sys.exit(render_anim_svg.main(sys.argv[1:]))
