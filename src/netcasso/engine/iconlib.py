"""Icon lookup shared by validate.py and the renderers.

Order for a node without an explicit `icon:`:
  1. its vendor's icon sets  (node `vendor:`, or inferred from model / label, e.g. "FG-A" -> fortinet)
  2. the diagram-wide preference `meta.icons`: a set name (netcasso-neon...) applies to every node,
     vendor devices included (their labels then carry the vendor); a vendor name only to nodes
     without a vendor of their own
  3. the manifest's `default_sets` (vendor-neutral: Netcasso, then Carbon, then generic)
Vendors and their name hints live in data/icons/manifest.json under "vendors"
(scripts/add_icons.py registers a new vendor folder there).
"""
import json
import re
from pathlib import Path

from ..resources import ICON_DIR, MANIFEST

VENDORS = MANIFEST.get("vendors", {})
BY_ID = {i["id"]: i for i in MANIFEST["icons"]}
_BUNDLES = {}


def read_svg(p):
    """Icon file as text, whatever its encoding (UTF-8 with or without BOM, UTF-16)."""
    raw = p.read_bytes() if hasattr(p, "read_bytes") else Path(p).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def icon_text(file):
    """SVG text of an icon file ("cisco/router.svg"). Loose files win; otherwise the set's
    _bundle.json (one file per set, so the packaged skill stays under the upload file limit).
    Bundled icons are the original files byte for byte: nothing is altered."""
    p = ICON_DIR / file
    if p.is_file():
        return read_svg(p)
    folder, name = file.split("/", 1)
    if folder not in _BUNDLES:
        b = ICON_DIR / folder / "_bundle.json"
        _BUNDLES[folder] = json.loads(b.read_text(encoding="utf-8")) if b.is_file() else {}
    if name not in _BUNDLES[folder]:
        raise FileNotFoundError(f"icon {file}: not in data/icons nor in {folder}/_bundle.json")
    return _BUNDLES[folder][name]


def looks_like_path(icon):
    """True for an `icon:` value written as a file path: `..`, an absolute, home or drive
    path, or a backslash. Icons are manifest ids ("set/name") and are never looked up on disk."""
    icon = str(icon)
    return (".." in icon or "\\" in icon or icon.startswith(("/", "~"))
            or re.match(r"[A-Za-z]:", icon) is not None)


def node_vendor(node):
    """Vendor of a node: explicit `vendor`, else a hint in its model or label.

    In the model a hint may start after any non-alphanumeric ("WS-C3850" -> ws-c). In the label,
    sublabel and notes, which are mostly hostnames, it must start the text or a space-separated
    word: "PA-FW1" and "Site N9K-A" match, "CORE-PA-SW1" does not."""
    v = str(node.get("vendor", "")).strip().lower()
    if v in VENDORS:
        return v
    model = str(node.get("model", "")).lower()
    text = " ".join(str(node.get(k, "")) for k in ("label", "sublabel", "notes")).lower()
    for name, info in VENDORS.items():
        for hint in info.get("hints", []):
            h = re.escape(hint.lower())
            if re.search(r"(?<![a-z0-9])" + h, model) or re.search(r"(?<!\S)" + h, text):
                return name
    return None


def set_order(spec, node=None):
    order = []
    if node is not None:
        v = node_vendor(node)
        if v:
            order += VENDORS[v]["sets"]
    pref = (spec.get("meta") or {}).get("icons")
    if pref:
        order += VENDORS[pref]["sets"] if pref in VENDORS else [pref]
    order += MANIFEST.get("default_sets", ["carbon", "generic"])
    seen, out = set(), []
    for s in order:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def resolve(node, spec):
    """Manifest entry for a node, or None (the renderer then draws a labelled box).

    Order: explicit `icon` > manifest `preferred` (one icon for a type everywhere, e.g. the
    Internet globe) > vendor / meta.icons sets > `neutral_defaults` (better neutral choices
    than the default sets offer) > default sets."""
    if "icon" in node:                   # a manifest id or nothing: never a path
        icon = node["icon"]
        return BY_ID.get(icon) if isinstance(icon, str) else None
    pref = MANIFEST.get("preferred", {}).get(node["type"])
    if isinstance(pref, dict):  # one choice per style: {"netcasso-mono": ..., "*": ...}
        pref = pref.get((spec.get("meta") or {}).get("icons"), pref.get("*"))
    if pref in BY_ID:
        return BY_ID[pref]
    style = (spec.get("meta") or {}).get("icons")
    if style and style not in VENDORS:   # a set chosen for the whole diagram beats vendor icons
        for i in MANIFEST["icons"]:
            if i["id"].startswith(style + "/") and node["type"] in i["types"]:
                return variant(node, i)
    defaults = MANIFEST.get("default_sets", ["carbon", "generic"])
    order = set_order(spec, node)
    for s in [x for x in order if x not in defaults]:
        for i in MANIFEST["icons"]:
            if i["id"].startswith(s + "/") and node["type"] in i["types"]:
                return variant(node, i)
    nd = MANIFEST.get("neutral_defaults", {}).get(node["type"])
    if nd in BY_ID:
        return BY_ID[nd]
    for s in order:
        for i in MANIFEST["icons"]:
            if i["id"].startswith(s + "/") and node["type"] in i["types"]:
                return variant(node, i)
    return None


def variant(node, entry):
    """A better-fitting drawing from the same set (manifest `variants`): e.g. the desk phone
    for an IP phone ("SEP0011...", "IP Phone 8845") instead of the default smartphone / UE."""
    text = " ".join(str(node.get(k, "")) for k in ("id", "label", "model", "sublabel", "notes"))
    for v in MANIFEST.get("variants", {}).get(node["type"], []):
        if re.search(v["match"], text, re.I):
            alt = BY_ID.get(entry["id"].split("/")[0] + "/" + v["icon"])
            if alt:
                return alt
    return entry


# ---------------------------------------------------------------- vendor-tagged labels
# When the user names a vendor but the icon drawn is not that vendor's own, the label carries
# the vendor so the generic icon is still identifiable: "SW1" -> "Huawei SW1".
# Vendor names longer than 8 characters use their usual short form.
VENDOR_SHORT = {
    "palo-alto": "PA", "paloalto": "PA", "palo alto": "PA", "palo alto networks": "PA",
    "hewlett packard enterprise": "HPE", "hpe": "HPE", "hp": "HP", "aruba": "Aruba",
    "juniper": "Juniper", "juniper networks": "Juniper", "check point": "CP", "checkpoint": "CP",
    "extreme": "Extreme", "extreme networks": "Extreme", "allied telesis": "AT",
    "allied-telesis": "AT", "ubiquiti": "UBNT", "mikrotik": "MikroTik", "sophos": "Sophos",
    "sonicwall": "SonicWall", "watchguard": "WatchGuard", "barracuda": "Barracuda",
    "netgear": "Netgear", "tp-link": "TP-Link", "d-link": "D-Link", "nokia": "Nokia",
    "ericsson": "Ericsson", "huawei": "Huawei", "zte": "ZTE", "h3c": "H3C", "ruijie": "Ruijie",
    "zyxel": "Zyxel", "dell": "Dell", "lenovo": "Lenovo", "citrix": "Citrix", "vmware": "VMware",
    "microsoft": "MS", "amazon web services": "AWS", "aws": "AWS", "google cloud": "GCP",
    "azure": "Azure", "cisco": "Cisco", "meraki": "Meraki", "fortinet": "Forti",
    "f5": "F5", "arista": "Arista", "viptela": "Viptela", "cumulus": "Cumulus",
}


VENDOR_ALIASES = {  # abbreviations people put in hostnames; a label starting with one is already tagged
    "huawei": ["hw"], "palo-alto": ["pa", "pan"], "juniper": ["jnpr", "jun"], "fortinet": ["fg", "fgt", "forti"],
    "cisco": ["csco"], "hpe": ["hp", "aruba"], "check point": ["cp", "ckp"], "mikrotik": ["mt"],
}


def vendor_short(name):
    k = str(name).strip().lower()
    if k in VENDOR_SHORT:
        return VENDOR_SHORT[k]
    return k.title() if len(k) <= 8 else "".join(w[0] for w in re.split(r"[\s_-]+", k) if w).upper()


VENDOR_NAME = {"palo-alto": "Palo Alto", "hpe": "HPE", "f5": "F5", "vmware": "VMware", "frr": "FRR",
               "mikrotik": "MikroTik", "tp-link": "TP-Link", "d-link": "D-Link", "zte": "ZTE", "h3c": "H3C"}


def vendor_name(name):
    """The vendor as the subtitle states it: "cisco" -> "Cisco", "palo-alto" -> "Palo Alto"."""
    k = str(name).strip().lower()
    return VENDOR_NAME.get(k) or " ".join(w[:1].upper() + w[1:] for w in re.split(r"[\s_-]+", k) if w)


def neutral_vendor(node, spec):
    """The vendor (lower case) of a node drawn with an icon that isn't that vendor's own, or None:
    the subtitle or the label then has to show the vendor."""
    vend = str(node.get("vendor", "")).strip()
    known = node_vendor(node)
    if not vend and not known:
        return None
    entry = resolve(node, spec)
    sets = VENDORS.get(known or vend.lower(), {}).get("sets", [])
    if entry is not None and any(entry["id"].startswith(s + "/") for s in sets):
        return None                      # the vendor's own icon already says it
    return (known or vend).lower()


def main_vendor(spec):
    """(vendor, several): the neutral-icon vendor with the most nodes (ties: alphabetical) and
    whether other neutral-icon vendors exist; (None, False) when there is none."""
    count = {}
    for n in spec.get("nodes", []):
        v = neutral_vendor(n, spec)
        if v:
            count[v] = count.get(v, 0) + 1
    if not count:
        return None, False
    return min(count, key=lambda v: (-count[v], v)), len(count) > 1


def vendor_tag(node, spec, main=None):
    """Short vendor name to put in front of the label, or None. Nodes of `main` (the vendor the
    subtitle states) get none."""
    vend = str(node.get("vendor", "")).strip()
    known = node_vendor(node)
    if not vend and not known:
        return None
    if neutral_vendor(node, spec) is None or (main and (known or vend).lower() == main):
        return None
    label = str(node.get("label", "")).lower()

    def named(w):
        return bool(w) and re.search(r"(?<![a-z0-9])" + re.escape(w.lower()) + r"(?![a-z])", label)

    hints = VENDORS.get(known or vend.lower(), {}).get("hints", [])
    if any(re.search(r"(?<![a-z0-9])" + re.escape(h.lower()), label) for h in hints):
        return None                      # the label already shows the vendor (FG-A, Panorama...)
    tag = vendor_short(vend or known)
    aliases = VENDOR_ALIASES.get((known or vend).lower(), [])
    if any(named(w) for w in (tag, vend, known or "", (known or "").replace("-", " "), *aliases)):
        return None                      # already named
    return tag


def apply_vendor_labels(spec):
    """Show the vendor of nodes drawn with neutral icons, in place (idempotent). The vendor with
    the most such nodes is stated once in the subtitle ("Vendor: Cisco", or "Vendor: Cisco unless
    labelled" when there are others), unless the subtitle already names it as a whole word; only
    nodes of the other vendors get a prefix ("Huawei SW1"). A vendor whose own icons are installed
    is not mentioned."""
    main, several = main_vendor(spec)
    if main:
        line = f"Vendor: {vendor_name(main)}" + (" unless labelled" if several else "")
        meta = spec.setdefault("meta", {})
        sub = str(meta.get("subtitle") or "")
        names = {vendor_name(main), main.replace("-", " ")}
        said = any(re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", sub, re.I) for n in names)
        if not said:                     # a subtitle that already names the vendor stays as it is
            meta["subtitle"] = f"{sub} · {line}" if sub else line
    for n in spec.get("nodes", []):
        tag = vendor_tag(n, spec, main)
        if tag:
            n["label"] = f"{tag} {n.get('label', n['id'])}"
    return spec
