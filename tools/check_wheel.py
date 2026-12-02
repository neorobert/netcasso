#!/usr/bin/env python3
"""Check a built wheel before anyone installs it (N-05, N-11; stdlib only).

  python tools/check_wheel.py dist/netcasso-*.whl

Fails (exit 1) when:
  - the wheel is 10 MB or larger;
  - it holds anything outside netcasso/ and its .dist-info/: in particular tests/, skill/ or tools/;
  - LICENSE or NOTICE is missing from the .dist-info;
  - an icon entry in the packaged manifest has a licence other than CC0-1.0 or Apache-2.0;
  - an icon folder is not a set made only of such entries (a vendor pack, say);
  - a packaged SVG is not in the manifest, or a manifest entry's file is missing.
"""
import json
import sys
import zipfile
from pathlib import Path, PurePosixPath

ALLOWED = {"CC0-1.0", "Apache-2.0"}
MAX_BYTES = 10 * 1024 * 1024
NEVER = ("tests", "skill", "tools")
ICONS = "netcasso/data/icons/"


def check(path):
    problems = []
    fail = problems.append
    size = Path(path).stat().st_size
    if size >= MAX_BYTES:
        fail(f"wheel is {size / 2**20:.1f} MB, the limit is 10 MB")
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        tops = {PurePosixPath(n).parts[0] for n in names}
        dist_info = [t for t in tops if t.endswith(".dist-info")]
        for t in sorted(tops):
            if t in NEVER:
                fail(f"{t}/ is in the wheel: it must never ship")
            elif t != "netcasso" and t not in dist_info:
                fail(f"{t}: unexpected top-level entry")
        if len(dist_info) != 1:
            fail(f"expected one .dist-info folder, found {sorted(dist_info)}")
        else:
            files = {PurePosixPath(n).name for n in names if n.startswith(dist_info[0] + "/")}
            for lic in ("LICENSE", "NOTICE"):
                if lic not in files:
                    fail(f"{lic} missing from {dist_info[0]}")
        if ICONS + "manifest.json" not in names:
            fail(f"{ICONS}manifest.json missing")
            return problems, size, len(names)
        entries = json.loads(z.read(ICONS + "manifest.json").decode("utf-8")).get("icons", [])
    good_sets, listed = set(), set()
    for e in entries:
        if e.get("license") not in ALLOWED:
            fail(f"manifest: {e.get('id')} has licence {e.get('license')!r}")
            continue
        good_sets.add(e["id"].split("/")[0])
        listed.add(e.get("file", ""))
    packaged = {n[len(ICONS):] for n in names if n.startswith(ICONS)}
    for folder in sorted({p.split("/")[0] for p in packaged if "/" in p}):
        if folder not in good_sets:
            fail(f"icons/{folder}/: not a CC0-1.0/Apache-2.0 manifest set")
    for f in sorted(p for p in packaged if p.endswith(".svg")):
        if f not in listed:
            fail(f"icons/{f}: SVG not listed in the manifest")
    for f in sorted(listed - packaged):
        fail(f"icons/{f}: listed in the manifest but not in the wheel")
    return problems, size, len(names)


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    bad = 0
    for w in argv:
        problems, size, n = check(w)
        for p in problems:
            print(f"FAIL {Path(w).name}: {p}")
        print(f"{'FAIL' if problems else 'OK  '} {Path(w).name}: {n} files, {size // 1024} KB, "
              f"{len(problems)} problem(s)")
        bad += bool(problems)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
