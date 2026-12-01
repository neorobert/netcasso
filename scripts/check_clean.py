#!/usr/bin/env python3
"""Licence and hygiene audit for the public Netcasso tree (stdlib only).

  python scripts/check_clean.py                 # checks skill/netcasso in this repo
  python scripts/check_clean.py path/to/skill   # checks another skill root

Fails (exit 1) when:
  - a manifest icon entry has a licence other than CC0-1.0 or Apache-2.0,
  - an icon folder is not backed by such entries, an SVG is not in the manifest,
    or a manifest entry points at a missing file,
  - a `<!-- personal-only -->` marker line remains in any Markdown file,
  - a *.skill, *.tar, Bin/ or __pycache__/ path is tracked by git (or present, outside git).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ALLOWED = {"CC0-1.0", "Apache-2.0"}
ALWAYS_KEPT_DIRS = {"overlays"}        # kept by build_release.py; its entries are checked like the rest
MARKER = re.compile(r"^\s*<!--\s*/?personal-only\s*-->\s*$")
REPO = Path(__file__).resolve().parent.parent


def forbidden(rel, is_dir=False):
    parts = Path(rel).parts
    if is_dir:                                   # tree walk: report the folder itself, once
        return parts[-1] in ("Bin", "__pycache__")
    return (rel.endswith((".skill", ".tar"))
            or "Bin" in parts[:-1] or "__pycache__" in parts[:-1])


def check_icons(root, fail):
    icons = root / "assets" / "icons"
    mp = icons / "manifest.json"
    if not mp.is_file():
        fail(f"{mp}: manifest missing")
        return
    entries = json.loads(mp.read_text(encoding="utf-8")).get("icons", [])
    good_sets, files = set(), set()
    for e in entries:
        lic = e.get("license")
        if lic not in ALLOWED:
            fail(f"manifest: {e.get('id')} has licence {lic!r}")
            continue
        good_sets.add(e["id"].split("/")[0])
        files.add(e.get("file", ""))
        if not (icons / e.get("file", "")).is_file():
            fail(f"manifest: {e.get('id')} points at missing file {e.get('file')}")
    for d in sorted(p for p in icons.iterdir() if p.is_dir()):
        if d.name not in good_sets and d.name not in ALWAYS_KEPT_DIRS:
            fail(f"icons/{d.name}/: folder not referenced by any CC0-1.0/Apache-2.0 entry")
    for svg in sorted(icons.rglob("*.svg")):
        rel = svg.relative_to(icons).as_posix()
        if rel not in files:
            fail(f"icons/{rel}: SVG not listed in the manifest")


def check_markers(root, fail):
    for md in sorted(root.rglob("*.md")):
        for n, line in enumerate(md.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if MARKER.match(line):
                fail(f"{md.relative_to(root)}:{n}: personal-only marker")


def check_tracked(root, fail):
    r = subprocess.run(["git", "-C", str(root), "ls-files", "--full-name", "-z"],
                       capture_output=True, text=True)
    if r.returncode == 0:
        bad = [p for p in r.stdout.split("\0") if p and forbidden(p)]
        where = "tracked"
    else:
        bad = []
        for p in sorted(root.rglob("*")):
            rel = p.relative_to(root).as_posix()
            if any(rel.startswith(b + "/") for b in bad):
                continue
            if forbidden(rel, p.is_dir()) or (p.is_file() and rel.endswith((".skill", ".tar"))):
                bad.append(rel)
        where = "present"
    for p in sorted(bad):
        fail(f"{p}: {where} but must never be committed")


def main(argv):
    root = Path(argv[0]) if argv else REPO / "skill" / "netcasso"
    if not root.is_dir():
        print(f"FAIL {root}: not a directory")
        return 1
    problems = []
    check_icons(root, problems.append)
    check_markers(root, problems.append)
    check_tracked(root if argv else REPO, problems.append)
    for p in problems:
        print(f"FAIL {p}")
    print(f"{'FAIL' if problems else 'OK  '} {root}: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
