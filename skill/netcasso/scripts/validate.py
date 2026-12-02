#!/usr/bin/env python3
"""Validate a Netcasso topology spec.

Shim: the engine lives in the netcasso package (netcasso.engine.validate, ADR 0002).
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
from netcasso.cli import validate_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(validate_main(sys.argv[1:]))
