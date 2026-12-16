#!/usr/bin/env python3
"""Build a Netcasso spec from CDP / LLDP neighbour output (and, optionally, device configs).

Usage:
  python3 scripts/import_neighbors.py CAPTURE [CAPTURE ...] -o topology.yaml
         [--title TEXT] [--anonymize] [--keep-domain] [--no-endpoints] [--csv FILE]

CAPTURE   a text file holding one device's CLI output. Several `show` outputs may be pasted in
          the same file. The local hostname is read from the prompt (`SW1#show cdp ...`,
          `user@EX1> show lldp ...`, `<HW1>display lldp ...`) or, failing that, the file name.
          Recognised:
            Cisco IOS/IOS-XE/NX-OS  show cdp neighbors [detail]
            Cisco IOS/IOS-XE/NX-OS  show lldp neighbors [detail]
            Arista EOS              show lldp neighbors [detail]
            Juniper Junos           show lldp neighbors
            Huawei VRP              display lldp neighbor brief | display lldp neighbor
            Cisco-style config      hostname, interface IPs, channel-group, vpc peer-link
--csv     extra links as CSV: a,a_port,b,b_port[,kind]
--anonymize  replace hostnames with R1/SW1/FW1..., drop IPs, serials and software versions;
             platform models stay, models guessed from a hostname go (for sharing)

Prints a summary (devices, links, one-sided or conflicting entries) to stderr. The result is a
normal spec: run validate.py, then any renderer. Review types and tiers: they are inferred
from platform strings and capabilities.

As a library (`build`, wrapped by `netcasso.api.import_captures`): captures are (name, text)
pairs and no path is ever opened. They are sorted by parsed hostname before merging, so the
order they come in doesn't matter (ADR 0008). A capture with no neighbour entry and no config is
rejected by name with a reason and a hint; no message quotes the input (N-03).
"""
import csv
import io
import re
import sys
from collections import defaultdict, OrderedDict
from pathlib import PurePath

# ---------------------------------------------------------------- interface names
IF_SHORT = [  # long or alternative spelling -> display short form (Cisco style)
    (r"hundredgig(?:abit)?e(?:thernet)?|hu", "Hu"), (r"fortygig(?:abit)?e(?:thernet)?|fo", "Fo"),
    (r"twentyfivegig(?:abit)?e(?:thernet)?|twe", "Twe"), (r"tengig(?:abit)?e(?:thernet)?|ten|te", "Te"),
    (r"gigabitethernet|gig|gi", "Gi"), (r"fastethernet|fas|fa", "Fa"),
    (r"ethernet|eth|et", "Eth"), (r"port-channel|po", "Po"), (r"management|mgmt", "mgmt"),
]
IF_CLASS = {  # canonical class for matching across vendors / spellings
    "Hu": "100g", "Fo": "40g", "Twe": "25g", "Te": "10g", "Gi": "1g", "Fa": "100m",
    "Eth": "eth", "Po": "po", "mgmt": "mgmt", "GE": "1g", "XGE": "10g", "40GE": "40g", "100GE": "100g",
}
IF_RE = r"(?:[A-Za-z][A-Za-z-]*\s?\d+(?:[/.:]\d+)*|[a-z]{2}-\d+/\d+/\d+(?:\.\d+)?|Port \d+|mgmt\d*)"


def short_if(name, huawei=False):
    """Short display form. `huawei`: the capture is from a Huawei device, where a 3-part
    GigabitEthernet name is Huawei's GE (only known while parsing that capture)."""
    s = re.sub(r"\s+", "", str(name).strip())
    if re.match(r"^[a-z]{2,3}-\d", s):           # Junos ge-0/0/0, xe-, et-
        return s
    m = re.match(r"^([A-Za-z-]+)(\d.*)$", s)
    if not m:
        return s
    word, num = m.group(1), m.group(2)
    if word in ("GE", "XGE", "40GE", "100GE", "MEth"):   # Huawei keeps its own short names
        return word + num
    if word.lower() == "gigabitethernet" and "/" in num and num.count("/") == 2 and huawei:
        return "GE" + num
    for pat, short in IF_SHORT:
        if re.fullmatch(pat, word, re.I):
            return short + num
    return word + num


def if_key(name):
    s = short_if(name)
    m = re.match(r"^([A-Za-z-]+?)(\d.*)$", s)
    if not m:
        return s.lower()
    word, num = m.group(1), m.group(2)
    if re.match(r"^(ge|xe|et|fe)-$", word):
        return {"ge-": "1g", "xe-": "10g", "et-": "eth", "fe-": "100m"}[word] + num
    return IF_CLASS.get(word, word.lower()) + num


# ---------------------------------------------------------------- device names
def strip_serial(raw):
    """The name as sent, without quotes and an NX-OS serial suffix ("N9K-A(FDO1234)")."""
    s = str(raw).strip().strip('"').strip()
    return re.sub(r"\s*\([^)]*\)$", "", s)


def split_domain(name):
    """(host part, domain or None). An IPv4 address has no domain."""
    if re.match(r"^\d+\.\d+\.\d+\.\d+$", name) or "." not in name:
        return name, None
    host, dom = name.split(".", 1)
    return host, dom


def clean_name(raw, keep_domain=False):
    s = strip_serial(raw)
    return s if keep_domain else split_domain(s)[0]


def name_key(raw):
    """Matching key: no serial suffix, no domain (whole or truncated), case-blind."""
    return split_domain(strip_serial(raw))[0].lower()


PROMPTS = [
    r"^(?P<h>[\w.-]+)(?:\([^)]*\))?[#>]\s*(?:sh(?:ow)?|disp(?:lay)?|get)\b",   # IOS/NX-OS/EOS
    r"^\S+@(?P<h>[\w.-]+)[>#]\s*show\b",                                       # Junos
    r"^[<\[](?P<h>[\w.-]+)[>\]]\s*dis(?:play)?\b",                             # Huawei
]


def find_hostname(text, fallback):
    for line in text.splitlines():
        for p in PROMPTS:
            m = re.match(p, line.strip())
            if m:
                return m.group("h")
    m = re.search(r"^\s*(?:hostname|sysname|host-name)\s+(\S+)", text, re.M)
    return m.group(1).strip('";') if m else fallback


# ---------------------------------------------------------------- inference
PLATFORM_RULES = [  # (regex on platform/system description, vendor, type or None)
    (r"fortigate|\bfgt?[-_ ]?\d|fortios", "fortinet", "firewall"),
    (r"fortiswitch|\bfs-\d", "fortinet", "switch-l2"),
    (r"fortiap|\bfap-", "fortinet", "ap"),
    (r"palo alto|pan-os|\bpa-\d", "palo-alto", "firewall"),
    (r"\basa\d|adaptive security|firepower|\bfpr-?\d|ftd", "cisco", "firewall"),
    (r"\bair-|\bc91\d\d|\bcw91|aironet|catalyst 91", "cisco", "ap"),
    (r"ip phone|\bcp-\d|\bsep[0-9a-f]{6}", "cisco", "phone"),
    (r"\bn[3579]k|nexus|\bn77", "cisco", "switch-l3"),
    # A platform naming a router family wins over capabilities: ISRs often advertise "Router
    # Switch IGMP". ISR G2 by model (CISCO1941, CISCO2911/K9, CISCO3945E) or software family
    # (C1900, C2900, C3900, C3900e; not C2900XL, an old Catalyst), ISR 4000, ISR 1100, Catalyst 8000.
    # Model numbers are listed, not ranged: "cisco 2960" is a Catalyst, not an ISR 2900.
    (r"\bisr|\basr|\bcsr|catalyst 8|\bc8[0-9]{3}|\bc11\d\d|\bc[123]900e?(?![a-z\d])"
     r"|cisco\s?(?:19(?:0[56]|[24]1)|29[0-5]1|39[24]5|4[2-4][2-6]1)(?!\d)",
     "cisco", "router"),
    # Catalyst 2960/3560/3750/3850/9xxx and friends; l2 or l3 is decided by the capabilities.
    (r"\bws-c|catalyst|\bcat[39]k|\bc9[2-6]\d\d|\bc1000|\bie-\d"
     r"|(?:\bc|cisco\s?)(?:29[4-7]0|35[56]0|3[678]50)(?!\d)",
     "cisco", "switch"),
    (r"meraki|\bms\d{3}", "cisco", "switch"),
    (r"\bmr\d{2}", "cisco", "ap"),
    (r"juniper|junos", "juniper", None),
    (r"arista|\beos\b|\bdcs-", "arista", "switch-l3"),
    (r"huawei|vrp", "huawei", None),
    (r"aruba|procurve|\bhpe?\b", "hpe", None),
    (r"mikrotik|routeros", "mikrotik", None),
    (r"ubiquiti|unifi|edgeswitch", "ubiquiti", None),
    (r"vmware|esxi", "vmware", "server"),
    (r"linux|ubuntu|debian|red hat|windows", None, "server"),
    (r"cisco", "cisco", None),
]
SUBTYPE = [  # vendor-specific model words when the rule above left the type open
    (r"\bsrx|\busg\d|\bfirewall", "firewall"), (r"\bmx\d|\bptx|\bacx|\bne\d|\bar\d{3,4}|router", "router"),
    (r"\bex\d|\bqfx|\bce\d{4}|\bs\d{4}|switch", "switch"), (r"\bap\d|access point|\bwap", "ap"),
]


def infer(platform, caps):
    """(vendor, type) from a platform / system-description string and capability letters/words."""
    p = (platform or "").lower()
    vendor, typ = None, None
    for rx, v, t in PLATFORM_RULES:
        if re.search(rx, p):
            vendor, typ = v, t
            break
    if typ is None:
        for rx, t in SUBTYPE:
            if re.search(rx, p):
                typ = t
                break
    c = {x.strip().lower() for x in re.split(r"[\s,]+", caps or "") if x.strip()}
    router = bool(c & {"r", "router"})
    bridge = bool(c & {"s", "b", "switch", "bridge", "trans-bridge"})
    if typ is None:
        if c & {"w", "wlan"} or "wlan access point" in (caps or "").lower():
            typ = "ap"
        elif c & {"p", "t", "phone", "telephone"}:
            typ = "phone"
        elif router and bridge:
            typ = "switch-l3"
        elif bridge:
            typ = "switch-l2"
        elif router:
            typ = "router"
        elif c & {"h", "host", "station"}:
            typ = "server"
    if typ == "switch":
        typ = "switch-l3" if router else "switch-l2"
    return vendor, typ or "generic"


def model_from_desc(desc):
    """Model from an LLDP system description, e.g. "... running on an Arista Networks DCS-7280SR3-48YC8"."""
    m = re.search(r"\b(DCS-[\w-]+|C9\d{3}[\w-]*|N9K-[\w-]+|WS-C[\w-]+|ISR\d+[\w/-]*|ASR\d+[\w-]*|"
                  r"S\d{4}[\w-]*|CE\d{4}[\w-]*|EX\d{4}[\w-]*|QFX\d+[\w-]*|MX\d+|SRX\d+|PA-\d+|FG-?\d+\w*)",
                  desc or "", re.I)
    return m.group(1) if m else None


def anon_model(model):
    """The model as anonymized output shows it: the platform's model only, without any software
    version ("C9300-48P 17.9.4a (CAT9K_IOSXE)" -> "C9300-48P"). None if nothing is left."""
    s = re.sub(r"\(.*?\)", " ", model or "")
    s = re.split(r"(?i)\bversion\b|,", s)[0]
    s = " ".join(w for w in s.split() if not re.search(r"\d+\.\d+", w))
    return s or None


def model_of(platform):
    p = re.sub(r"^\s*cisco\s+", "", platform or "", flags=re.I).strip().rstrip(",")
    p = re.sub(r"(/K|/K9|[-/])$", "", p.split(",")[0].strip()) if p else p
    first = p.split(",")[0].strip()
    return first[:40] if first and len(first) < 60 else None


# ---------------------------------------------------------------- parsers
def blocks(text, start_rx):
    out, cur = [], None
    for line in text.splitlines():
        if re.match(start_rx, line.strip(), re.I):
            if cur:
                out.append(cur)
            cur = [line]
        elif cur is not None:
            cur.append(line)
    if cur:
        out.append(cur)
    return ["\n".join(b) for b in out]


def field(b, rx):
    rx = rx.replace(r"^\s*", r"^\s*(?:-\s*)?")
    m = re.search(rx, b, re.I | re.M)
    return m.group(1).strip() if m else None


def parse_cdp_detail(text):
    res = []
    for b in blocks(text, r"^Device ID\s*:"):
        dev = field(b, r"^\s*System Name\s*:\s*(\S+)") or field(b, r"^\s*Device ID\s*:\s*(\S+)")
        local = field(b, r"^\s*Interface\s*:\s*([^,]+),")
        port = field(b, r"Port ID \(outgoing port\)\s*:\s*(\S+)")
        if not (dev and local):
            continue
        plat = field(b, r"^\s*Platform\s*:\s*(.+?),\s*Capabilities") or ""
        caps = field(b, r"Capabilities\s*:\s*(.+)$") or ""
        ip = field(b, r"(?:Mgmt address\(es\)|Management address\(es\))\s*:\s*\n\s*(?:IPv4 Address|IP address)\s*:\s*(\S+)") \
            or field(b, r"(?:IP address|IPv4 Address)\s*:\s*(\d+\.\d+\.\d+\.\d+)")
        ver = field(b, r"^\s*Version\s*:\s*\n(.+)") or ""
        res.append(dict(dev=dev, local=local, port=port, platform=f"{plat} {ver}".strip(), model=model_of(plat),
                        caps=caps, ip=ip, src="cdp", rank=2))
    return res


def parse_lldp_detail(text):
    res = []
    for b in blocks(text, r"^(Local Intf|Local Port id|Interface\s+\S+ detected|Local Interface)\s*:?"):
        local = field(b, r"^\s*(?:Local Intf|Local Port id)\s*:\s*(\S+)") or \
            field(b, r"^\s*Interface\s+(\S+)\s+detected") or field(b, r"^\s*Local Interface\s*:\s*(\S+)")
        dev = (field(b, r"^\s*System Name[ \t]*:[ \t]*(\S.*)$") or "").strip().strip('"').strip() or None
        port = field(b, r"^\s*Port id\s*:\s*\"?([^\"\s]+)")
        if not (dev and local):
            continue
        # The description sits on its line (EOS) or on the very next one (IOS); a blank next line
        # means none. Never read further: the next field ("Time remaining...") is not a platform,
        # and a radio site with no platform must stay a tower.
        desc = field(b, r"^\s*System Description[ \t]*:[ \t]*\"?([^\n]*)") or ""
        if not desc.strip():
            desc = field(b, r"^\s*System Description[ \t]*:[ \t]*\n([^\n]*)") or ""
        if re.fullmatch(r"-?\s*not advertised", desc.strip(), re.I):
            desc = ""
        caps = field(b, r"^\s*Enabled Capabilities[ \t]*:[ \t]*(\S[^\n]*)") or \
            field(b, r"^\s*System Capabilities[ \t]*:[ \t]*(\S[^\n]*)") or ""
        ip = field(b, r"(?:Management Address(?:es)?|Mgmt IP)\s*:?\s*(?:\n\s*)?(?:IP(?:v4)?\s*:?\s*)?(\d+\.\d+\.\d+\.\d+)")
        res.append(dict(dev=dev, local=local, port=port, platform=desc, model=None, caps=caps, ip=ip, src="lldp", rank=1))
    return res


CAPS = r"(?:[RTBSHIrPDCMsWOV](?:,|\s+))*[RTBSHIrPDCMsWOV]?"


def _wrapped(line, nxt, col, pending):
    """Column tables (IOS/NX-OS CDP and LLDP): (device, rest, pending). The device is what lies
    left of the Local Intf column, spaces included. A line followed by one that is blank left of
    that column is a long name wrapped onto its own line: kept for the next line."""
    if nxt is not None and nxt.strip() and not nxt[:col].strip() and line[:col].strip():
        return None, None, line.strip()
    head, rest = line[:col].strip(), line[col:]
    if pending and not head:
        return pending, rest, None
    return head, rest, None


def parse_tables(text):
    """Brief tables: CDP (IOS/NX-OS), LLDP (IOS/NX-OS/EOS/Junos/Huawei). IOS and NX-OS columns
    are read by their offsets in the header line, so names may hold spaces; long names wrapped
    onto their own line join the next; LLDP's 20-character Device ID may touch the interface."""
    res, mode, pending = [], None, None
    lines = text.splitlines()
    for k, raw in enumerate(lines):
        line = raw.rstrip()
        nxt = lines[k + 1].rstrip() if k + 1 < len(lines) else None
        s = line.strip()
        low = s.lower()
        if re.match(r"device[ -]id\s+local int(?:rfa?ce|f)\s+ho?ld", low):
            mode, pending = ("cdp" if "platform" in low else "lldp-cisco"), None
            lo = line.lower()
            local_col = re.search(r"local int", lo).start()
            if mode == "lldp-cisco":     # fixed columns: IOS cuts Device ID at 20 chars, no gap
                cols = [local_col, re.search(r"ho?ld", lo).start(), lo.index("capab"), lo.index("port id")]
            continue
        if re.match(r"port\s+neighbor device id\s+neighbor port id", low):
            mode = "eos"
            continue
        if re.match(r"local interface\s+parent interface\s+chassis id", low):
            mode = "junos"
            continue
        if re.match(r"local intf\s+neighbor dev\s+neighbor intf", low):
            mode = "huawei"
            continue
        if not s or re.match(r"^(total|-{3,}|capability|\(|last table|number of)", low):
            if low.startswith("total"):
                mode = None
            continue
        if mode == "cdp":
            dev_, rest, pending = _wrapped(line, nxt, local_col, pending)
            if dev_ is None or not dev_.strip():
                continue
            m = re.match(rf"^\s*({IF_RE})\s+(\d+)\s+({CAPS})\s+(.*?)\s+({IF_RE}|\S+)$", rest)
            if not m:                         # a name longer than its column, not wrapped
                m = re.match(rf"^(.+?)\s+({IF_RE})\s+(\d+)\s+({CAPS})\s+(.*?)\s+({IF_RE}|\S+)$", s)
                if not m:
                    continue
                dev_, m = m.group(1), re.match(rf"^\s*({IF_RE})\s+(\d+)\s+({CAPS})\s+(.*?)\s+({IF_RE}|\S+)$",
                                               s[m.end(1):])
            res.append(dict(dev=dev_, local=m.group(1), port=m.group(5), platform=m.group(4),
                            model=model_of(m.group(4)), caps=m.group(3), ip=None, src="cdp", rank=1))
        elif mode == "lldp-cisco":
            dev_, rest, pending = _wrapped(line, nxt, cols[0], pending)
            if not dev_ or len(line) <= cols[1]:
                continue
            local = line[cols[0]:cols[1]].strip()
            caps = line[cols[2]:cols[3]].strip()
            port = line[cols[3]:].strip()
            if not re.match(r"^[A-Za-z]", local):
                continue
            res.append(dict(dev=dev_, local=local, port=port, platform="", model=None, caps=caps, ip=None,
                            src="lldp", rank=0, truncated=len(line[:cols[0]].rstrip()) >= cols[0]))
        elif mode == "eos":
            p = s.split()
            if len(p) >= 3:
                res.append(dict(dev=p[1], local=p[0], port=p[2], platform="", caps="", ip=None, src="lldp"))
        elif mode == "junos":
            p = s.split()
            if len(p) >= 5:
                res.append(dict(dev=p[-1], local=p[0], port=p[-2], platform="", caps="", ip=None, src="lldp"))
        elif mode == "huawei":
            p = s.split()
            if len(p) >= 3:
                res.append(dict(dev=p[1], local=p[0], port=p[2], platform="", caps="", ip=None, src="lldp"))
    return res


def parse_config(text, huawei=False):
    """Cisco-style config: per-interface IP, channel-group, vPC peer-link; device mgmt IP."""
    ifs, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^interface\s+(\S+)", line, re.I)
        if m:
            cur = short_if(m.group(1), huawei)
            ifs[cur] = {}
            continue
        if cur is None or not line.startswith((" ", "\t")):
            if not line.startswith((" ", "\t")):
                cur = None
            continue
        l = line.strip()
        m = re.match(r"ip(?:v4)? address\s+(\d+\.\d+\.\d+\.\d+)(?:\s+(\d+\.\d+\.\d+\.\d+)|/(\d+))?", l)
        if m and "secondary" not in l:
            ifs[cur]["ip"] = m.group(1) + (f"/{m.group(3)}" if m.group(3) else
                                           f"/{bin(sum(int(o) << (24 - 8 * i) for i, o in enumerate(m.group(2).split('.')))).count('1')}"
                                           if m.group(2) else "")
        m = re.match(r"channel-group\s+(\d+)", l)
        if m:
            ifs[cur]["po"] = int(m.group(1))
        if re.match(r"vpc peer-link", l):
            ifs[cur]["peer_link"] = True
        if re.match(r"(?:no )?shutdown$", l):
            ifs[cur]["shutdown"] = l == "shutdown"
    mgmt = None
    for name in ("mgmt0", "Vlan1", "Loopback0"):
        for k, v in ifs.items():
            if k.lower().startswith(name.lower()) and v.get("ip"):
                mgmt = v["ip"].split("/")[0]
                break
        if mgmt:
            break
    if not mgmt:
        for k, v in ifs.items():
            if k.lower().startswith(("vlan", "loopback", "mgmt")) and v.get("ip"):
                mgmt = v["ip"].split("/")[0]
                break
    return ifs, mgmt


def capture_vendor(text):
    """Vendor of the device the capture was taken on, from its CLI style."""
    if re.search(r"^\S+@[\w.-]+[>#]\s*show|^Local Interface\s+Parent Interface", text, re.M):
        return "juniper"
    if re.search(r"^[<\[][\w.-]+[>\]]\s*dis|display lldp|^\s*sysname\s", text, re.M):
        return "huawei"
    if re.search(r"^Port\s+Neighbor Device ID\s+Neighbor Port ID|Last table change time|detected \d+ LLDP neighbors", text, re.M):
        return "arista"
    if re.search(r"Capability Codes: R - Router|show cdp|Total cdp entries", text, re.I) or \
            re.search(r"^\s*Local (?:Intf|Port id)\s*:|^Device ID\s+Local Intf\s+Hold-time|^Total entries displayed",
                      text, re.M | re.I):      # IOS / NX-OS LLDP
        return "cisco"
    return None


NAME_ROLE = [  # hostname words -> (type, tier), used only when nothing better is known
    (r"spine|core|\bcr\d|dist|agg", "switch-l3", "core"), (r"leaf|acc(ess)?|\bsw|tor\b|\bas\d", "switch-l2", "access"),
    (r"\bfw|firewall|^pa-|\bfg|\bfgt|\basa|\bsrx", "firewall", "edge"),
    (r"rtr|router|\bwan|\bce\b|\bpe\d|\br\d|border|edge|\bbr\d", "router", "edge"),
    (r"\bap\b|\bap-|\bwap", "ap", "endpoints"), (r"srv|server|esx|host", "server", "endpoints"),
]


def name_role(name):
    s = re.sub(r"[_.]", "-", name.lower())
    for rx, typ, tier in NAME_ROLE:
        if re.search(rx, s):
            return typ, tier
    return None, None


# ---------------------------------------------------------------- assembly
ROLE_TIER = {"firewall": "edge", "router": "edge", "vpn-gateway": "edge", "switch-l3": "core",
             "switch-l2": "access", "wlc": "core", "ap": "endpoints", "phone": "endpoints",
             "pc": "endpoints", "server": "endpoints", "generic": "access"}
TIER_ORDER = ["edge", "core", "access", "downstream", "endpoints", "transport", "remote"]
ANON = {"router": "R", "firewall": "FW", "switch-l3": "SW", "switch-l2": "SW", "ap": "AP",
        "phone": "PH", "server": "SRV", "pc": "PC", "wlc": "WLC", "generic": "DEV"}


ACCEPTED = ("Accepted: show cdp neighbors [detail], show lldp neighbors [detail] (Cisco, Arista; "
            "Junos, VRP experimental), running-config.")
CSV_HINT = "This looks like a link list: paste it in the CSV box (CLI: --csv)."
NOT_RECOGNISED = "no CDP/LLDP neighbour table or device config found"


def looks_like_csv(text):
    """Every non-blank, non-comment line splits into 4 or 5 comma fields (a,a_port,b,b_port[,kind])."""
    lines = [l for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    return bool(lines) and all(4 <= len(l.split(",")) <= 5 for l in lines)


def read_capture(name, text, keep_domain=False):
    """One capture parsed: (record, None), or (None, (name, reason, hint)) when it is rejected.

    Recognised means at least one parser returned an entry, or the text holds a config with a
    hostname/sysname and an interface (Phase 3, 9.2). The hostname comes from the prompt or the
    config, else the name's stem.
    """
    if not text.strip():
        return None, (name, "empty capture", ACCEPTED)
    huawei = bool(re.search(r"huawei|vrp|display lldp", text, re.I))
    has_config = bool(re.search(r"^\s*(hostname|sysname)\s+\S+", text, re.M) and re.search(r"^interface\s", text, re.M))
    entries = parse_cdp_detail(text) + parse_lldp_detail(text) + parse_tables(text)
    if not entries and not has_config:
        return None, (name, NOT_RECOGNISED, CSV_HINT if looks_like_csv(text) else ACCEPTED)
    host = clean_name(find_hostname(text, PurePath(name).stem), keep_domain)
    config = parse_config(text, huawei) if has_config else None
    return dict(name=name, text=text, host=host, huawei=huawei, entries=entries, config=config,
                style=capture_vendor(text), identity=capture_identity(text, config)), None


def capture_identity(text, config):
    """Identity fields a capture carries about its own device: {field: value}. Values are only
    compared, never shown (N-03). The LLDP chassis ID counts only from `show lldp local...`
    output: neighbour detail blocks carry the neighbours' chassis IDs."""
    ident = {}
    if config and config[1]:
        ident["management address"] = config[1]
    m = re.search(r"Processor board ID\s+(\S+)|System serial number\s*:\s*(\S+)", text, re.I)
    if m:
        ident["serial"] = (m.group(1) or m.group(2)).lower()
    section = None
    for line in text.splitlines():
        if any(re.match(p, line.strip()) for p in PROMPTS):
            section = "local" if re.search(r"lldp\s+local", line, re.I) else None
            continue
        m = re.match(r"^\s*Chassis\s*id\s*:\s*(\S+)", line, re.I)
        if section == "local" and m:
            ident["chassis ID"] = m.group(1).lower()
            break
    return ident


def capture_order(rec):
    """Total order on captures: hostname (case-blind, then exact), then text, then name.
    Missing hostnames fall back to the name's stem; duplicates are split by text, then name."""
    return rec["host"].lower(), rec["host"], rec["text"], rec["name"]


MAC_RE = re.compile(r"(?:[0-9a-f]{4}\.){2}[0-9a-f]{4}|(?:[0-9a-f]{2}:){5}[0-9a-f]{2}|(?:[0-9a-f]{2}-){5}[0-9a-f]{2}"
                    r"|[0-9a-f]{12}", re.I)


def is_mac(port):
    """A port id sent as a MAC address (aabb.ccdd.eeff, aa:bb:..., aa-bb-..., 12 hex digits):
    in practice an L2 bridge or radio, not an interface."""
    return bool(port) and bool(MAC_RE.fullmatch(str(port).strip()))


def _fresh(base, taken):
    """base-2, base-3, ...: the first that no device uses yet (case-blind); reserved on return."""
    k = 2
    while f"{base}-{k}".lower() in taken:
        k += 1
    taken.add(f"{base}-{k}".lower())
    return f"{base}-{k}"


def _cabling(rec):
    """{protocol: {local interface key: (port as written, {neighbour names, lower case})}} for one
    capture. A neighbour whose port id is a MAC address is left out: a radio or L2 bridge sits on
    that port and the device behind it may differ by protocol, so it proves nothing."""
    out = {}
    for e in rec["entries"]:
        if is_mac(e.get("port")):
            continue
        ln = short_if(e["local"], rec["huawei"])
        out.setdefault(e["src"], {}).setdefault(if_key(ln), (ln, set()))[1].add(e["name"].lower())
    return out


def _contradiction(cluster, rec):
    """Why rec can't be the device the cluster's captures come from, or None.
    Identity: the same field with different values. Cabling: one local interface, disjoint
    neighbour sets, seen by the same protocol (CDP passes through an L2 radio that LLDP stops at,
    so CDP and LLDP may both be right; a shared segment lists several neighbours on one port)."""
    for fld in ("management address", "serial", "chassis ID"):
        if fld in cluster["identity"] and fld in rec["identity"] and cluster["identity"][fld] != rec["identity"][fld]:
            return f"different {fld}"
    for proto, ports in rec["cabling"].items():
        theirs = cluster["cabling"].get(proto, {})
        for key, (ln, nbrs) in ports.items():
            if key in theirs and not (nbrs & theirs[key][1]):
                return f"{ln} reports different neighbours"
    return None


def _note_merged(first, k):
    return lambda show: (f"{show(first)}: {k} captures with this hostname merged into one device "
                         f"(no conflicting identity or cabling)")


def _note_split(made, k, why):
    return lambda show: (f"{show(made[0])}: {k} captures with this hostname split into {len(made)} devices "
                         f"({', '.join(map(show, made))}): {'; '.join(why)}")


def _note_neighbour(made, pt, reps):
    return lambda show: (f"{show(made[0])}: {pt} seen from {' and '.join(map(show, reps))} -> drawn as "
                         f"{len(made)} devices ({', '.join(map(show, made))}); if a hub or unmanaged switch "
                         f"joins them, merge them in the spec")


def _note_domains(made):
    return lambda show: (f"{show(made[0])}: the same hostname in {len(made)} domains "
                         f"({', '.join(map(show, made))}) -> kept as separate devices")


def _note_ambiguous(name, cands):
    return lambda show: (f"{show(name)}: a neighbour named like {', '.join(map(show, cands))} matches none "
                         f"of those captures: drawn as a device of its own")


def canonical_names(records, keep_domain=False):
    """Set e["name"] (the device an entry names) and e["truncated"] on every entry, and
    rec["host"] on every capture. Names fold by name_key. Names that differ only by an
    untruncated domain stay separate devices, labelled by their full names; a bare or truncated
    name folds into the one full name it fits, or stays its own device when several fit.
    Returns notes in build()'s form."""
    spell = OrderedDict()          # name_key -> {full name, lower: (full name as first written, truncated)}
    items = [(r, None) for r in records] + [(r, e) for r in records for e in r["entries"]]
    for r, e in items:
        raw = strip_serial(r["host"] if e is None else e["dev"])
        trunc = bool(e and e.get("truncated"))
        k = name_key(raw)
        cur = spell.setdefault(k, OrderedDict()).get(raw.lower())
        if cur is None or (cur[1] and not trunc):
            spell[k][raw.lower()] = (raw, trunc)
    notes, canon = [], {}          # (key, full lower) -> (name, still truncated)
    for k, names in spell.items():
        full = OrderedDict()           # domain, lower -> spelling, for untruncated names with a domain
        for low, (raw, trunc) in names.items():
            dom = split_domain(raw)[1]
            if dom and not trunc:
                full.setdefault(dom.lower(), raw)
        many = len(full) > 1
        for low, (raw, trunc) in names.items():
            dom = split_domain(raw)[1]
            if dom and not trunc and many:          # same hostname, different domains: kept apart
                canon[(k, low)] = (raw, False)
                continue
            if dom and not trunc:                   # the one full name of this hostname
                fits = [raw]
            elif trunc:                             # a truncated name fits the full names it starts
                fits = [f for f in full.values() if f.lower().startswith(low)]
            else:                                   # a bare hostname fits every full name
                fits = list(full.values())
            if len(fits) == 1 or not full:
                best = fits[0] if fits else raw
                if keep_domain:
                    canon[(k, low)] = (best, bool(trunc and not fits))
                else:      # the host part is whole once a dot was seen, even in a truncated name
                    canon[(k, low)] = (split_domain(best)[0], bool(trunc and not fits and not dom))
            else:
                canon[(k, low)] = (raw, trunc)
                notes.append(["duplicate-hostname", raw, None, None,
                              _note_ambiguous(raw, tuple(fits or full.values()))])
        if many:
            made = tuple(full.values())
            notes.append(["duplicate-hostname", made[0], None, None, _note_domains(made)])
    for r, e in items:
        raw = strip_serial(r["host"] if e is None else e["dev"])
        name, trunc = canon[(name_key(raw), raw.lower())]
        if e is None:
            r["host"] = name
        else:
            e["name"], e["truncated"] = name, trunc
    return notes


def resolve_devices(records, keep_domain=False):
    """Which device each capture and each neighbour entry is (records sorted, ADR 0008).

    Captures sharing a hostname merge (CDP + config, CDP + LLDP, repeated pastes) unless they
    contradict each other (`_contradiction`); a split gives Name, Name-2, ... in sorted capture
    order. A neighbour nobody captured, seen on the same remote port by two captured devices,
    becomes one device per reporter. Returns (names, resolve, notes): names[i] is the device of
    records[i], resolve(i, entry) the device an entry of records[i] names, notes in build()'s
    [kind, device, nid, port, text] form."""
    notes = canonical_names(records, keep_domain)

    def nm_of(e):
        return e["name"]

    taken = {r["host"].lower() for r in records} | {nm_of(e).lower() for r in records for e in r["entries"]}
    for r in records:
        r["cabling"] = _cabling(r)

    # captured hosts: same-name captures, first fit in sorted order
    groups = OrderedDict()
    for i, r in enumerate(records):
        groups.setdefault(r["host"].lower(), []).append(i)
    names, clusters_of, host_of = {}, {}, {}
    for key, idx in groups.items():
        clusters, reasons = [], []
        for i in idx:
            r, why = records[i], None
            for c in clusters:
                why = _contradiction(c, r)
                if why is None:
                    c["recs"].append(i)
                    c["identity"] = {**r["identity"], **c["identity"]}
                    for proto, ports in r["cabling"].items():
                        for k_, (ln, nb) in ports.items():
                            c["cabling"].setdefault(proto, {}).setdefault(k_, (ln, set()))[1].update(nb)
                    break
            else:
                if why:
                    reasons.append(why)
                base = records[idx[0]]["host"]
                clusters.append(dict(name=_fresh(base, taken) if clusters else base, recs=[i],
                                     identity=dict(r["identity"]),
                                     cabling={p: {k_: (ln, set(nb)) for k_, (ln, nb) in ports.items()}
                                              for p, ports in r["cabling"].items()}))
        for c in clusters:
            host_of[c["name"]] = key
            for i in c["recs"]:
                names[i] = c["name"]
        clusters_of[key] = clusters
        if len(idx) > 1:
            made = tuple(c["name"] for c in clusters)
            notes.append(["duplicate-hostname", made[0], None, None,
                          _note_merged(made[0], len(idx)) if len(made) == 1 else
                          _note_split(made, len(idx), tuple(dict.fromkeys(reasons)))])

    # uncaptured neighbours seen on one remote port from two captured devices: one per reporter
    reporters, spelled, order = OrderedDict(), {}, OrderedDict()
    for i, r in enumerate(records):
        for e in r["entries"]:
            nm = nm_of(e)
            spelled.setdefault(nm.lower(), nm)
            order.setdefault(nm.lower(), OrderedDict())[names[i]] = True
            if nm.lower() in groups or not e.get("port") or is_mac(e["port"]):
                continue
            pt = short_if(e["port"], r["huawei"])
            reporters.setdefault((nm.lower(), if_key(pt)), OrderedDict()).setdefault(names[i], pt)
    split = OrderedDict()               # name, lower case -> [(remote port as written, reporters)]
    for (nm, _), reps in reporters.items():
        if len({host_of[rep] for rep in reps}) > 1:    # never between halves of one hostname
            split.setdefault(nm, []).append((next(iter(reps.values())), tuple(reps)))
    copies = {}
    for nm, conflicts in split.items():
        base = spelled[nm]
        for k_, rep in enumerate(order[nm]):
            copies[(nm, rep)] = base if k_ == 0 else _fresh(base, taken)
        made = tuple(copies[(nm, rep)] for rep in order[nm])
        for pt, reps in conflicts:
            notes.append(["duplicate-hostname", base, None, pt, _note_neighbour(made, pt, reps)])

    ambiguous = {}

    def resolve(i, e):
        nm = nm_of(e)
        key = nm.lower()
        if key not in clusters_of:
            return copies.get((key, names[i]), nm)
        cs = clusters_of[key]
        if len(cs) == 1:
            return cs[0]["name"]
        me, hw = records[i]["host"].lower(), records[i]["huawei"]
        want = (if_key(short_if(e["port"], hw)) if e.get("port") else None, if_key(short_if(e["local"], hw)))
        exact, any_ = [], []
        for c in cs:
            back = [(if_key(short_if(x["local"], records[j]["huawei"])),
                     if_key(short_if(x["port"], records[j]["huawei"])) if x.get("port") else None)
                    for j in c["recs"] for x in records[j]["entries"] if nm_of(x).lower() == me]
            if back:
                any_.append(c["name"])
            if want in back:
                exact.append(c["name"])
        pick = exact if len(exact) == 1 else any_
        if len(pick) == 1:
            return pick[0]
        if key not in ambiguous:
            ambiguous[key] = _fresh(cs[0]["name"], taken)
            notes.append(["duplicate-hostname", ambiguous[key], None, None,
                          _note_ambiguous(ambiguous[key], tuple(c["name"] for c in cs))])
        return ambiguous[key]

    return names, resolve, notes


def read_csv(text):
    """Link rows from CSV text, in order: (rows, rejections). A row needs non-empty a and b."""
    rows, rejected = [], []
    reader = csv.reader(io.StringIO(text, newline=""))
    for row in reader:
        if not row or not any(c.strip() for c in row) or row[0].startswith("#") or row[0].lower() == "a":
            continue
        a, ai, b, bi = (row + ["", "", "", ""])[:4]
        if not a.strip() or not b.strip():
            rejected.append((f"CSV line {reader.line_num}", "a and b must not be empty",
                             "Rows are a,a_port,b,b_port[,kind]."))
            continue
        rows.append(row)
    return rows, rejected


def build(captures, *, csv_text=None, anonymize=False, keep_domain=False, endpoints=True, title=None):
    """A spec from (name, text) captures and optional CSV text.

    Returns (spec or None, summary, notes, rejected). Notes are (kind, device, port, text): kind
    is one-sided, guessed-vendor, port-conflict, parallel, shared-segment, duplicate-hostname or
    l2-bridge;
    device is the node
    id in the spec (None if the node was dropped); port is the short interface name or None.
    Rejections are (name, reason, hint). The spec is None when nothing was recognised.
    """
    records, rejected = [], []
    for i, (name, text) in enumerate(captures, 1):
        rec, rej = read_capture(name, text, keep_domain)
        if rej:
            # a file name is often the hostname: anonymized, a rejection names the capture by position
            rejected.append((f"capture {i}", *rej[1:]) if anonymize else rej)
        else:
            records.append(rec)
    records.sort(key=capture_order)
    csv_rows = []
    if csv_text is not None:
        csv_rows, bad = read_csv(csv_text)
        rejected.extend(bad)
    if not records and not csv_rows:
        return None, "nothing imported", [], rejected

    devs = OrderedDict()          # name -> dict(platform, caps, ip, vendor, type, local)
    seen = []                     # (local, local_if, remote, remote_if, src)
    configs = {}
    lower = {}

    def dev(name):
        key = name.lower()
        if key not in lower:
            lower[key] = name
            devs[name] = dict(platform="", platform_cdp="", caps="", ip=None, local=False, model=None, mrank=0,
                              style=None, style_rank=0)
        return lower[key]

    names, resolve, notes = resolve_devices(records, keep_domain)
    for ri, rec in enumerate(records):
        huawei = rec["huawei"]
        me = dev(names[ri])
        devs[me]["local"] = True
        # the CLI style of a CDP capture beats any other capture's (CDP and LLDP of one host merge)
        rank = (2 if any(e["src"] == "cdp" for e in rec["entries"]) else 1) if rec["style"] else 0
        if rank > devs[me]["style_rank"]:
            devs[me]["style"], devs[me]["style_rank"] = rec["style"], rank
        if rec["config"] is not None:
            configs[me] = rec["config"]
        for e in rec["entries"]:
            other = dev(resolve(ri, e))
            d = devs[other]
            if e.get("platform") and len(e["platform"]) > len(d["platform"]):
                d["platform"] = e["platform"]
            if e["src"] == "cdp" and e.get("platform") and len(e["platform"]) > len(d["platform_cdp"]):
                d["platform_cdp"] = e["platform"]
            if e.get("caps") and len(e["caps"]) > len(d["caps"]):
                d["caps"] = e["caps"]
            d["ip"] = d["ip"] or e.get("ip")
            if e.get("model") and e.get("rank", 0) > d["mrank"]:
                d["model"], d["mrank"] = e["model"], e["rank"]
            d["truncated"] = d.get("truncated", True) and bool(e.get("truncated"))   # every spelling cut
            port = e.get("port")
            if is_mac(port):
                port = None            # LLDP port id sent as a MAC: not an interface name
                d["mac_port"] = True
            seen.append((me, short_if(e["local"], huawei), other, short_if(port, huawei) if port else None, e["src"]))

    # IOS "show lldp neighbors" cuts Device IDs at 20 characters: fold them into the full name
    for name in list(devs):
        if devs[name].get("truncated") and not devs[name]["local"]:
            full = [n for n in devs if n != name and n.lower().startswith(name.lower())]
            if len(full) == 1:
                seen[:] = [(a, ai, full[0] if b == name else b, bi, s) for a, ai, b, bi, s in seen]
                del devs[name]

    # A port where CDP and LLDP disagree, with exactly one LLDP-only neighbour sending a MAC as port
    # id: an L2 radio or bridge that LLDP stops at and CDP passes through. Draw the captured device
    # -> that bridge -> what CDP saw, instead of a fan from one port.
    byport = OrderedDict()
    for a, ai, b, bi, src in seen:
        if devs[a]["local"] and ai and src in ("cdp", "lldp"):
            byport.setdefault((a, if_key(ai)), {"cdp": OrderedDict(), "lldp": OrderedDict(), "port": ai})[src][b] = True
    for (a, key), on in byport.items():
        cdp_only = [n for n in on["cdp"] if n not in on["lldp"]]
        bridges = [n for n in on["lldp"] if n not in on["cdp"] and devs[n].get("mac_port")]
        if not cdp_only or len(bridges) != 1:
            continue
        br, behind = bridges[0], set(cdp_only)
        for k_, (x, xi, y, yi, src) in enumerate(seen):
            if x == a and y in behind and xi and if_key(xi) == key:
                seen[k_] = (br, None, y, yi, src)
            elif y == a and x in behind and yi and if_key(yi) == key:
                seen[k_] = (x, xi, br, None, src)
        notes.append(["l2-bridge", a, None, on["port"],
                      lambda show, a=a, pt=on["port"], br=br, behind=tuple(cdp_only):
                      f"{show(a)} {pt}: CDP sees {', '.join(map(show, behind))} through {show(br)} (LLDP, MAC port id) "
                      f"-> drawn as a chain"])

    for row in csv_rows:
        a, ai, b, bi = (row + ["", "", "", ""])[:4]
        seen.append((dev(a), short_if(ai) if ai else None, dev(b), short_if(bi) if bi else None,
                     (row[4] if len(row) > 4 else "csv")))

    # devices: vendor/type; config mgmt IP wins over neighbour-advertised IP
    for name, d in devs.items():
        d["vendor"], d["type"] = infer(d["platform"], d["caps"])
        cdp_vendor, cdp_type = infer(d["platform_cdp"], d["caps"])
        if cdp_vendor:                   # a CDP platform beats an LLDP system description
            d["vendor"], d["type"] = cdp_vendor, cdp_type
        hm = re.search(r"(?<![A-Za-z0-9])(S(?:57|67|77|93|127)\d\d|CE\d{4}|NE\d{2,3}[A-Z]?|ATN\d{3}|AR\d{3,4}|RTN\d{3})(?![0-9])", name)
        if not d["platform"] and not d.get("style") and hm:   # the CLI style beats a hostname guess
            d["vendor"] = d["vendor"] or "huawei"
            if not d["model"]:
                d["model"], d["model_from_name"] = hm.group(1), True
            d["platform"] = "huawei " + hm.group(1)
            notes.append(["guessed-vendor", name, None, None,
                          # anonymized, the matched part of the hostname is left out
                          lambda show, n=name, m=hm.group(1): f"{show(n)}: vendor/model guessed from the hostname "
                          + ("(Huawei)" if anonymize else f"({m} -> Huawei)")])
            d["vendor"], d["type"] = "huawei", infer(d["platform"], d["caps"])[1]
        if re.search(r"(?i)\bto\b|\blink\b|\bptp\b|radio|\bmw\b|microwave", name) and (d["type"] in ("ap", "switch-l2", "generic")):
            d["type"] = "microwave"
        elif d.get("mac_port") and not d["platform"] and d["type"] == "switch-l2" and not d["local"]:
            d["type"] = "tower"        # bridge sending a MAC as port id: in practice a radio site
        d["vendor"] = d["vendor"] or d.get("style")
        nt, ntier = name_role(name)
        d["tier"] = ROLE_TIER.get(d["type"], "access")
        if d["type"] == "generic" and nt:
            d["type"], d["tier"] = nt, ntier
        elif nt and ntier in ("core", "edge") and d["type"].startswith("switch"):
            d["tier"] = ntier        # a spine / border switch sits above the leaves
        if name in configs and configs[name][1]:
            d["ip"] = configs[name][1]
    if not endpoints:
        drop = {n for n, d in devs.items() if d["type"] in ("phone", "pc") and not d["local"]}
        for n in drop:
            del devs[n]
        seen = [s for s in seen if s[0] in devs and s[2] in devs]

    # links: merge both directions; flag disagreements
    links = OrderedDict()
    for a, ai, b, bi, src in seen:
        ka = (a.lower(), if_key(ai) if ai else None)
        kb = (b.lower(), if_key(bi) if bi else None)
        key = tuple(sorted([ka, kb], key=str))
        rev = None
        for k in links:   # same pair, one side's port unknown (CSV) or seen from the other end
            if {k[0][0], k[1][0]} == {ka[0], kb[0]} and (ka in k or kb in k):
                rev = k
                break
        if rev:
            L = links[rev]
            for end, nm, pt in (("a", a, ai), ("b", b, bi)):
                pass
            L["seen"].add(a.lower())
            for nm, pt in ((a, ai), (b, bi)):
                side = "a" if L["a"][0].lower() == nm.lower() else "b"
                if pt and not L[side][1]:
                    L[side] = (L[side][0], pt)
            continue
        links[key] = {"a": (a, ai), "b": (b, bi), "seen": {a.lower()}, "src": src}
    for L in links.values():
        a, b = L["a"][0], L["b"][0]
        if devs.get(a, {}).get("local") and devs.get(b, {}).get("local") and len(L["seen"]) == 1:
            back = L["b"][0] if L["a"][0].lower() in L["seen"] else a
            notes.append(["one-sided", a, None, L["a"][1],
                          lambda show, a=a, b=b, pa=L["a"][1], pb=L["b"][1], back=back:
                          f"one-sided: {show(a)} {pa} -> {show(b)} {pb} (not reported back by {show(back)})"])
    pair_ports, port_name = defaultdict(list), {}
    for L in links.values():
        for side, other in (("a", "b"), ("b", "a")):
            pass
        k = (L["a"][0].lower(), if_key(L["a"][1]) if L["a"][1] else None)
        pair_ports[k].append(L["b"][0])
        port_name.setdefault(k, L["a"][1])
        k = (L["b"][0].lower(), if_key(L["b"][1]) if L["b"][1] else None)
        pair_ports[k].append(L["a"][0])
        port_name.setdefault(k, L["b"][1])
    for (d, p), others in pair_ports.items():
        if p and len(set(o.lower() for o in others)) > 1 and not devs.get(lower.get(d, d), {}).get("local"):
            notes.append(["port-conflict", lower.get(d, d), None, port_name[(d, p)],
                          lambda show, dv=lower.get(d, d), p=port_name[(d, p)], others=tuple(others):
                          f"conflict: {show(dv)} port {p} has several neighbours {sorted(set(map(show, others)))} "
                          f"(hub, unmanaged switch or stale entry?)"])

    # names, ids, anonymisation: anonymized, the id comes from the label too, so no hostname is left
    ids, labels, counter = {}, {}, defaultdict(int)
    for name, d in devs.items():
        if anonymize:
            pre = ANON.get(d["type"], "DEV")
            counter[pre] += 1
            labels[name] = f"{pre}{counter[pre]}"
        else:
            labels[name] = name + ("…" if d.get("truncated") and not d["local"] else "")
        source = labels[name] if anonymize else name
        nid = re.sub(r"[^a-z0-9]+", "-", source.lower()).strip("-") or "dev"
        while nid in ids.values():
            nid += "-x"
        ids[name] = nid

    def kind_for(a, ai, b, bi):
        for dv, pt in ((a, ai), (b, bi)):
            cfg = configs.get(dv)
            if cfg and pt and pt in cfg[0]:
                if cfg[0][pt].get("peer_link"):
                    return "vpc-peer", cfg[0][pt].get("po")
                if cfg[0][pt].get("po") is not None:
                    po = cfg[0][pt]["po"]
                    pc = cfg[0].get(f"Po{po}", {})
                    return ("vpc-peer" if pc.get("peer_link") else "lag"), po
        return "physical", None

    nodes = []
    used_tiers = set()
    for name, d in devs.items():
        tier = d["tier"]
        used_tiers.add(tier)
        n = OrderedDict(id=ids[name], type=d["type"], label=labels[name])
        if d["vendor"]:
            n["vendor"] = d["vendor"]
        mdl = d["model"] or (model_from_desc(d["platform"]) if d["platform"] else None)
        if mdl and not anonymize:
            n["model"] = mdl
        elif mdl and not d.get("model_from_name") and anon_model(mdl):
            # anonymized: the platform's model stays (it names no site); a model read from the
            # hostname is part of the hostname, and a software version can single a device out
            n["model"] = anon_model(mdl)
        if d["ip"] and not anonymize:
            n["sublabel"] = d["ip"]
        n["tier"] = tier
        nodes.append(dict(n))

    out_links, k = [], 0
    for L in links.values():
        (a, ai), (b, bi) = L["a"], L["b"]
        if a not in ids or b not in ids:
            continue
        k += 1
        kind, po = kind_for(a, ai, b, bi)
        lk = OrderedDict(id=f"l{k}")
        lk["a"] = {"node": ids[a], **({"port": ai} if ai else {})}
        lk["b"] = {"node": ids[b], **({"port": bi} if bi else {})}
        lk["kind"] = kind
        if po is not None:
            lk["label"] = f"Po{po}"
        for dv, pt in ((a, ai), (b, bi)):
            cfg = configs.get(dv)
            if cfg and pt and cfg[0].get(pt, {}).get("ip") and not anonymize:
                lk.setdefault("label", cfg[0][pt]["ip"])
        out_links.append(dict(lk))

    # one link per port-channel: members between the same two devices merge, ports listed together
    merged, seen_po = [], {}
    for l in out_links:
        if l["kind"] in ("lag", "vpc-peer") and l.get("label", "").startswith("Po"):
            key = (l["a"]["node"], l["b"]["node"], l["label"])
            if key in seen_po:
                m = seen_po[key]
                for s in ("a", "b"):
                    if l[s].get("port"):
                        m[s]["port"] = (m[s].get("port", "") + ", " + l[s]["port"]).strip(", ")
                m["members"] = m.get("members", 1) + 1
                continue
            seen_po[key] = l
        merged.append(l)
    for i, l in enumerate(merged, 1):
        l["id"] = f"l{i}"
    out_links = merged

    # ports on Huawei devices in Huawei spelling
    vend_of = {ids[n]: d.get("vendor") for n, d in devs.items()}
    for l in out_links:
        for s in ("a", "b"):
            pt = l[s].get("port")
            if pt and vend_of.get(l[s]["node"]) == "huawei":
                l[s]["port"] = re.sub(r"^Gi(?=\d)", "GE", re.sub(r"^Te(?=\d)", "XGE", pt))

    # a local port with several neighbours sits on a shared segment (L2 transport, radio, hub):
    # draw one segment node instead of a fan of links from the same port
    local_ids = {ids[n] for n, d in devs.items() if d["local"]}
    byport = defaultdict(list)
    for l in out_links:
        for s, o in (("a", "b"), ("b", "a")):
            if l[s]["node"] in local_ids and l[s].get("port") and l["kind"] == "physical":
                byport[(l[s]["node"], l[s]["port"])].append((l, o))
    seg_nodes = []
    for (nid, pt), items in byport.items():
        if len(items) < 2:
            continue
        sid = f"seg-{nid}-{re.sub(r'[^a-z0-9]+', '-', pt.lower())}"
        seg_nodes.append(OrderedDict(id=sid, type="cloud", label=f"Shared segment {pt}",
                                     sublabel=f"{len(items)} neighbours", tier="transport"))
        for l, o in items:
            far = l[o]
            l["a"], l["b"] = {"node": sid}, dict(far)
        out_links.append(OrderedDict(id="", a={"node": nid, "port": pt}, b={"node": sid}, kind="physical"))
        notes.append(["shared-segment", None, nid, pt,
                      f"{labels.get(next(n for n in ids if ids[n] == nid))} {pt}: {len(items)} neighbours on one port "
                      f"-> drawn through a shared segment (L2 transport, radio or hub between them)"])
    for i, l in enumerate(out_links, 1):
        l["id"] = f"l{i}"

    pairs = defaultdict(int)
    for l in out_links:
        if l["kind"] == "physical":
            pairs[tuple(sorted((l["a"]["node"], l["b"]["node"])))] += 1
    for (a, b), n in pairs.items():
        if n > 1:
            notes.append(["parallel", None, a, None,
                          f"{n} parallel links {a} <-> {b}: if they form a port-channel, set kind: lag "
                          "(or pass the configs)"])

    # every direct neighbour hanging below a captured access device shares the row right under it
    # (switches, APs, shared segments): links that skip a row run behind other icons and read as
    # a chain. Segment members go one row further down.
    seg_ids = {s["id"] for s in seg_nodes}
    tier_of = {n["id"]: n["tier"] for n in nodes}
    tier_of.update({s: "transport" for s in seg_ids})
    below = {"access", "downstream", "endpoints", "transport", "remote"}
    for l in out_links:
        for s, o in (("a", "b"), ("b", "a")):
            me_, far = l[s]["node"], l[o]["node"]
            if me_ in local_ids and far not in local_ids and tier_of.get(me_) == "access" and tier_of.get(far) in below:
                tier_of[far] = "downstream"
    for n in nodes:
        n["tier"] = tier_of[n["id"]]
    for s in seg_nodes:
        s["tier"] = tier_of[s["id"]]
    used_tiers = {n["tier"] for n in nodes}
    if seg_nodes:
        on_seg = {l["b"]["node"] for l in out_links if l["a"]["node"].startswith("seg-")}
        for n in nodes:
            if n["id"] in on_seg:
                n["tier"] = "remote"
        nodes.extend(dict(s) for s in seg_nodes)
        used_tiers = {n["tier"] for n in nodes}
    tiers = [t for t in TIER_ORDER if t in used_tiers]
    spec = OrderedDict(netcasso=1)
    spec["meta"] = {"title": title or "Network topology (from CDP/LLDP)", "canvas": "16:9"}
    spec["layout"] = {"style": "hierarchical", "direction": "TB", "tiers": tiers}
    spec["nodes"] = nodes
    spec["links"] = out_links
    summary = (f"{len(nodes)} devices ({sum(1 for d in devs.values() if d['local'])} with captures), "
               f"{len(out_links)} links, {len(configs)} configs")
    # note texts are written last, when the labels are known: anonymized, they show labels only
    def show(name):
        return labels.get(name, "a dropped device") if anonymize else name
    notes = [(kind, nid if nid is not None else ids.get(name), port, text(show) if callable(text) else text)
             for kind, name, nid, port, text in notes]
    return spec, summary, notes, rejected


def plain(o):
    if isinstance(o, dict):
        return {k: plain(v) for k, v in o.items()}
    if isinstance(o, list):
        return [plain(v) for v in o]
    return o


if __name__ == "__main__":  # python -m netcasso.engine.import_neighbors: the CLI lives in netcasso.cli
    from ..cli import import_main
    raise SystemExit(import_main(sys.argv[1:]))
