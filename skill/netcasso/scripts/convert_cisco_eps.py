#!/usr/bin/env python3
"""Convert Cisco's EPS topology icons to SVG without altering the artwork.

Usage: python3 scripts/convert_cisco_eps.py <eps-folder> [out-folder]
  eps-folder  an extracted copy of vendor-raw/cisco/cisco-icons-eps.zip
  out-folder  default src/netcasso/data/icons/cisco (repo checkout)

Pipeline per file: Ghostscript (EPS -> PDF, cropped to the bounding box) then
pdftocairo (PDF -> SVG). Pure format conversion: no recolouring, scaling or cropping
beyond the EPS bounding box. Names are slugified ("layer 3 switch.eps" -> layer-3-switch).
Writes <out-folder>/../cisco-convert-result.json with converted and failed files.
Needs: gs, pdftocairo (poppler-utils).
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    src = Path(argv[0])
    out = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parents[3] / "src/netcasso/data/icons/cisco"
    out.mkdir(parents=True, exist_ok=True)
    done, failed = {}, []
    with tempfile.TemporaryDirectory() as tmp:
        for f in sorted(p for p in src.rglob("*") if p.suffix.lower() == ".eps"):
            s = slug(f.stem)
            while s in done:
                s += "-2"
            pdf, svg = Path(tmp) / f"{s}.pdf", out / f"{s}.svg"
            gs = subprocess.run(["gs", "-q", "-dSAFER", "-dNOPAUSE", "-dBATCH", "-dEPSCrop",
                                 "-sDEVICE=pdfwrite", "-o", str(pdf), str(f)], capture_output=True, timeout=60)
            ok = gs.returncode == 0 and subprocess.run(
                ["pdftocairo", "-svg", str(pdf), str(svg)], capture_output=True, timeout=60).returncode == 0
            if ok:
                done[s] = f.name
            else:
                failed.append(f.name)
    (out.parent / "cisco-convert-result.json").write_text(
        json.dumps({"converted": done, "failed": failed}, indent=1), encoding="utf-8", newline="\n")
    print(f"{len(done)} converted, {len(failed)} failed {failed}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
