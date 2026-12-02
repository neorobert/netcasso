#!/usr/bin/env python3
"""Register a folder of vendor icons in the icons manifest (netcasso/data/icons/manifest.json).

Usage:
  python3 scripts/add_icons.py <vendor> [--hints "word,word"] [--license TEXT] [--attribution TEXT]
                               [--alterable] [--dry-run]

  <vendor>       folder name under the icons folder (e.g. fortinet, paloalto, huawei, juniper)
  --hints        words in a node's model/label that mean this vendor (e.g. "forti,fg-,fgt")
  --license      licence or terms summary stored with every icon (default: "check vendor terms")
  --attribution  credit line shown in the legend (default: "Icons: <Vendor>")
  --alterable    only if the vendor's terms allow recolouring (default: not alterable)
  --dry-run      print what would be registered, change nothing

Each SVG becomes `<vendor>/<slug>`. Node types are guessed from the file name (FortiGate ->
firewall, FortiSwitch -> switch-l2/switch-l3, ...); review the printed table and fix the manifest
by hand where a guess is wrong. Icons with no guess are still registered and usable by name
(`icon: fortinet/<slug>`). EPS files must be converted first (scripts/convert_cisco_eps.py works
for any EPS pack). Re-running replaces that vendor's entries.
"""
import argparse
import json
import re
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

# the package's icons folder (src/netcasso/data/icons in the repo); step 9 moves this to the
# user icons folder (ADR 0012)
ICONS = Path(str(resources.ICON_DIR))

# file-name keyword -> node types (first match wins; order matters)
GUESS = [
    (r"router.?firewall|utm|ngfw", ["firewall"]),
    (r"fortigate|firewall|\bfw\b|asa|srx|palo|pa-\d|gate(?!way)", ["firewall"]),
    (r"analy[sz]er|siem|log", ["log-collector", "siem"]),
    (r"switch.?manager|controller.*switch", []),
    (r"l3.?switch|layer.?3|core.?switch|multilayer", ["switch-l3"]),
    (r"switch", ["switch-l2", "switch-l3"]),
    (r"wlc|wireless.?controller|wifi.?controller|wlan.?controller", ["wlc"]),
    (r"access.?point|\bap\b|wifi|wireless", ["ap"]),
    (r"vpn", ["vpn-gateway"]),
    (r"router", ["router"]),
    (r"load.?balanc|adc|\bslb\b", ["load-balancer"]),
    (r"server|host", ["server"]),
    (r"storage|nas|san", ["storage"]),
    (r"database|\bdb\b", ["database"]),
    (r"cloud|internet", ["cloud", "internet"]),
    (r"phone", ["phone"]),
    (r"laptop|desktop|\bpc\b|workstation", ["pc"]),
    (r"user|person", ["user"]),
    (r"radius|aaa|nac|authenticat", ["aaa"]),
    (r"dns", ["dns"]),
    (r"tower|antenna|enodeb|gnodeb", ["tower"]),
]


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def guess_types(name):
    n = name.lower().replace("_", " ")
    for pat, types in GUESS:
        if re.search(pat, n):
            return list(types)
    return []


def main(argv):
    ap = argparse.ArgumentParser(description="Register vendor icons in the Netcasso manifest")
    ap.add_argument("vendor")
    ap.add_argument("--hints", default="")
    ap.add_argument("--license", default="check vendor terms before publishing; do not alter")
    ap.add_argument("--attribution")
    ap.add_argument("--alterable", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    vendor = slug(a.vendor)
    folder = ICONS / vendor
    if not folder.is_dir():
        print(f"FAIL no folder {folder}")
        return 1
    svgs = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".svg")
    others = sorted(p.name for p in folder.iterdir() if p.is_file() and p.suffix.lower() not in (".svg", ".txt", ".md"))
    if not svgs:
        print(f"FAIL no .svg files in {folder}" + (f" (found {', '.join(others[:5])}: convert them first)" if others else ""))
        return 1
    attribution = a.attribution or f"Icons: {a.vendor.strip().title()}"
    entries, taken = [], set()
    for p in svgs:
        s = slug(p.stem)
        while s in taken:
            s += "-2"
        taken.add(s)
        target = folder / f"{s}.svg"
        entries.append({"id": f"{vendor}/{s}", "file": f"{vendor}/{target.name}", "original": p.name,
                        "types": guess_types(p.stem), "source": f"{a.vendor} icon library",
                        "license": a.license, "attribution": attribution, "alterable": bool(a.alterable),
                        "_path": p, "_target": target})
    # one default icon per type: the plainest name wins (FortiGate over Router-Firewall,
    # FortiAnalyzer over FortiAnalyzer-Collector); the others stay usable by name
    owner = {}
    for e in entries:
        for ty in e["types"]:
            if ty not in owner or len(e["original"]) < len(owner[ty]["original"]) or (
                    "fire" in ty and "gate" in e["original"].lower()):
                owner[ty] = e
    for e in entries:
        e["types"] = [ty for ty in e["types"] if owner.get(ty) is e]
    print(f"{'icon':38} {'types (guessed)'}")
    for e in entries:
        print(f"{e['id']:38} {', '.join(e['types']) or '-'}")
    if others:
        print(f"note: skipped non-SVG files: {', '.join(others)}")
    if a.dry_run:
        return 0
    for e in entries:  # normalise file names to the slug (rename in place)
        if e["_path"] != e["_target"]:
            e["_path"].rename(e["_target"])
        del e["_path"], e["_target"]
    mpath = ICONS / "manifest.json"
    m = json.loads(mpath.read_text(encoding="utf-8"))
    m["icons"] = [i for i in m["icons"] if not i["id"].startswith(vendor + "/")] + entries
    vendors = m.setdefault("vendors", {})
    hints = [h.strip() for h in a.hints.split(",") if h.strip()] or vendors.get(vendor, {}).get("hints", [vendor])
    vendors[vendor] = {"sets": vendors.get(vendor, {}).get("sets", [vendor]), "hints": hints}
    mpath.write_text(json.dumps(m, indent=2), encoding="utf-8", newline="\n")
    typed = sum(1 for e in entries if e["types"])
    print(f"OK   registered {len(entries)} {vendor} icons ({typed} mapped to node types); hints: {', '.join(hints)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
