#!/usr/bin/env python3
"""Data-hygiene check (N-10): nothing from a real network in the repository. Stdlib only.

  python tools/check_data.py                 # every file tracked by git, as on disk
  python tools/check_data.py FILE...         # only these files (pre-commit, a capture to share)
  python tools/check_data.py --history       # every file version reachable from any ref

Fails (exit 1) on:
  ipv4    a global address outside RFC 5737 (RFC 1918, loopback, link-local, CGNAT,
          multicast, masks and other non-global ranges are fine);
  ipv6    a global address outside 2001:db8::/32 (RFC 3849);
  mac     a universally administered unicast MAC, in the forms aa:bb:cc:dd:ee:ff,
          aa-bb-cc-dd-ee-ff, aabb.ccdd.eeff (Cisco), aabb-ccdd-eeff (Huawei) and the Cisco
          phone device name SEP<12 hex>; group (multicast) addresses are exempt;
  secret  config lines carrying a password, key or SNMP community, password hashes
          ($1$ $5$ $6$ $8$ $9$) anywhere, and private-key blocks; the value is never
          printed, only a 12-character tag to put in the allowlist;
  domain  in examples, tests, fixtures and files given from outside the repo only (not in
          docs or Python code): an FQDN whose domain is not example.com/.net/.org or under
          .test .invalid .example .local .lab;
  email   any address except *@users.noreply.github.com and example domains.

Exceptions live in tools/check_data.allow, one per line, each with a reason:
  <path glob> <kind> <value or secret tag>   # reason
Exit 2 on a malformed allowlist or a git error.
"""
import argparse
import fnmatch
import hashlib
import ipaddress
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ALLOW_FILE = REPO / "tools" / "check_data.allow"
KINDS = ("ipv4", "ipv6", "mac", "secret", "domain", "email")

DOC_V4 = [ipaddress.ip_network(n) for n in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")]
DOC_V6 = ipaddress.ip_network("2001:db8::/32")

V4 = re.compile(r"(?<![\w.])(\d{1,3}(?:\.\d{1,3}){3})(?!\w|\.\d)")
V6 = re.compile(r"(?<![\w:])((?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4})(?![\w:])")

MAC_FORMS = [
    re.compile(r"(?<![\w:-])([0-9A-Fa-f]{2}([:-])[0-9A-Fa-f]{2}(?:\2[0-9A-Fa-f]{2}){4})(?![\w:-])"),
    re.compile(r"(?<![\w.])([0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4})(?!\w|\.\w)"),
    re.compile(r"(?<![\w-])([0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4})(?!\w|-\w)"),
    re.compile(r"(?<![A-Za-z0-9])([Ss][Ee][Pp][0-9A-Fa-f]{12})(?![A-Za-z0-9])"),
]

_V = r"(\S+)"
SECRETS = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in (
    r"^\s*(?:enable\s+)?(?:secret|password)\s+(?:\d+\s+)?(\S+)\s*$",     # IOS enable/line
    r"\busername\s+\S+\s+(?:privilege\s+\d+\s+)?(?:secret|password)\s+(?:\d+\s+)?" + _V,
    r"\bsnmp-server\s+community\s+" + _V,
    r"\bkey(?:-string)?\s+\d\s+" + _V,                                       # IOS key chains
    r"\bkey-string\s+" + _V,
    r"\bpre-shared-key\s+(?:(?:local|remote|address)\s+\S+\s+)?(?:\d\s+)?" + _V,
    r"\bcrypto\s+isakmp\s+key\s+(?:\d\s+)?" + _V,
    r"\bencrypted-password\s+" + _V,                                         # Junos
    r"\bset\s+(?:password|passwd|psksecret|secret)\s+(?:ENC\s+)?" + _V,      # FortiOS
    r"\bauth\s+(?:md5|sha\w*)\s+" + _V,                                      # SNMPv3 (IOS)
    r"\bpriv\s+(?:des\w*|3des|aes\w*)(?:\s+\d+)?\s+" + _V,
    r"\b(?:authentication|privacy)-(?:key|password)\s+" + _V,               # SNMPv3 (Junos)
    r"\b(?:authentication|privacy)-mode\s+\S+\s+cipher\s+" + _V,            # SNMPv3 (VRP)
    r"(\$(?:1|5|6|8|9)\$[^\s\"'<>]{8,})",                                    # crypt hashes
    r"(-----BEGIN [A-Z ]*PRIVATE KEY-----)",
)]

FQDN = re.compile(r"(?<![\w.@-])((?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
                  r"[A-Za-z]{2,63})(?![\w-]|\.[A-Za-z0-9])")
DOMAIN_SCOPE = ("tests/", "skill/netcasso/examples/", "src/netcasso/data/examples/")
DOMAIN_SKIP_SUFFIX = (".py",)
FILE_EXTENSIONS = {"svg", "yaml", "yml", "txt", "json", "py", "md", "csv", "drawio", "png",
                   "html", "js", "css", "xml", "skill", "tar", "toml", "cfg", "log", "conf"}
EXAMPLE_DOMAINS = {"example.com", "example.net", "example.org"}
RESERVED_TLDS = {"test", "invalid", "example", "local", "lab"}
EMAIL = re.compile(r"(?<![\w.%+-])[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,63})(?![\w-])")
NOREPLY = "users.noreply.github.com"


def secret_tag(text):
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _mac_is_universal_unicast(text):
    hexdigits = re.sub(r"[^0-9A-Fa-f]", "", text[3:] if text[:3].upper() == "SEP" else text)
    first = int(hexdigits[:2], 16)
    return not first & 0b10 and not first & 0b01


def _example_domain(domain):
    labels = domain.lower().split(".")
    return labels[-1] in RESERVED_TLDS or ".".join(labels[-2:]) in EXAMPLE_DOMAINS


def domains_apply(path):
    """Domain names are checked in example, test and fixture data only, never in Python code."""
    p = path.replace("\\", "/")
    if p.endswith(DOMAIN_SKIP_SUFFIX):
        return False
    return p.startswith(DOMAIN_SCOPE) or "/fixtures/" in p


def scan_text(path, text, check_domains=None):
    """Findings for one file: list of (line number, kind, reported value).

    Domains are checked where domains_apply(path) says, unless check_domains forces it."""
    found = []
    if check_domains is None:
        check_domains = domains_apply(path)
    for n, line in enumerate(text.splitlines(), 1):
        for m in V4.finditer(line):
            try:
                a = ipaddress.IPv4Address(m.group(1))
            except ValueError:
                continue
            if a.is_global and not a.is_multicast and not any(a in net for net in DOC_V4):
                found.append((n, "ipv4", m.group(1)))
        for m in V6.finditer(line):
            s = m.group(1)
            if "::" not in s and s.count(":") != 7:
                continue
            try:
                a = ipaddress.IPv6Address(s)
            except ValueError:
                continue
            if a.is_global and not a.is_multicast and a not in DOC_V6:
                found.append((n, "ipv6", s))
        for form in MAC_FORMS:
            for m in form.finditer(line):
                if _mac_is_universal_unicast(m.group(1)):
                    found.append((n, "mac", m.group(1)))
        for pat in SECRETS:
            for m in pat.finditer(line):
                found.append((n, "secret", secret_tag(m.group(0).strip())))
        emails = set()
        for m in EMAIL.finditer(line):
            emails.add(m.group(1).lower())
            dom = m.group(1).lower()
            if dom != NOREPLY and not dom.endswith("." + NOREPLY) and not _example_domain(dom):
                found.append((n, "email", m.group(0)))
        if check_domains:
            for m in FQDN.finditer(line):
                dom = m.group(1)
                tld = dom.rsplit(".", 1)[-1].lower()
                if tld in FILE_EXTENSIONS or dom.lower() in emails:
                    continue
                if not _example_domain(dom):
                    found.append((n, "domain", dom))
    return found


def load_allowlist(path=ALLOW_FILE):
    rules = []
    if not path.is_file():
        return rules
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        body, _, reason = line.partition("#")
        parts = body.split()
        if len(parts) != 3 or parts[1] not in KINDS or not reason.strip():
            raise ValueError(f"{path.name}:{n}: expected '<glob> <kind> <value>  # reason'")
        rules.append((parts[0], parts[1], parts[2].lower()))
    return rules


def allowed(rules, path, kind, value):
    p = path.replace("\\", "/")
    return any(k == kind and v == value.lower() and fnmatch.fnmatchcase(p, g) for g, k, v in rules)


def decode(data):
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def git(*args, input=None):
    r = subprocess.run(["git", "-C", str(REPO), *args], capture_output=True, input=input)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def tracked_files():
    for rel in git("ls-files", "-z").decode("utf-8").split("\0"):
        p = REPO / rel
        if rel and p.is_file():
            yield rel, rel, p.read_bytes(), None


def given_files(paths):
    """Files outside the repo are captures being prepared: every kind applies, domains too."""
    for arg in paths:
        p = Path(arg).resolve()
        try:
            rel, outside = p.relative_to(REPO).as_posix(), None
        except ValueError:
            rel, outside = p.as_posix(), True
        yield rel, rel, p.read_bytes(), outside


def history_blobs():
    """Every blob reachable from any ref, once, labelled with a path it had."""
    first_path = {}
    for line in git("rev-list", "--all", "--objects").decode("utf-8", "replace").splitlines():
        sha, _, rel = line.partition(" ")
        if rel and sha not in first_path:
            first_path[sha] = rel
    if not first_path:
        return
    shas = list(first_path)
    meta = git("cat-file", "--batch-check=%(objectname) %(objecttype)",
               input="\n".join(shas).encode() + b"\n").decode().split("\n")
    blobs = [s.split()[0] for s in meta if s.endswith(" blob")]
    out = git("cat-file", "--batch", input="\n".join(blobs).encode() + b"\n")
    pos = 0
    while pos < len(out):
        nl = out.index(b"\n", pos)
        sha, _, size = out[pos:nl].decode().split()
        data = out[nl + 1:nl + 1 + int(size)]
        pos = nl + 1 + int(size) + 1
        yield f"{first_path[sha]}@blob:{sha[:10]}", first_path[sha], data, None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("paths", nargs="*", help="files to check (default: every tracked file)")
    ap.add_argument("--history", action="store_true",
                    help="check every file version reachable from any ref")
    args = ap.parse_args(argv)
    try:
        rules = load_allowlist()
        if args.history:
            items = history_blobs()
        else:
            items = given_files(args.paths) if args.paths else tracked_files()
        problems, files = [], 0
        skip = ALLOW_FILE.relative_to(REPO).as_posix()
        for label, rel, data, force_domains in items:
            text = decode(data)
            if text is None or rel == skip:
                continue
            files += 1
            for n, kind, value in scan_text(rel, text, force_domains):
                if not allowed(rules, rel, kind, value):
                    problems.append(f"{label}:{n} {kind} {value}")
    except (ValueError, RuntimeError) as e:
        print(f"ERROR {e}")
        return 2
    for p in problems:
        print(f"FAIL {p}")
    if problems and args.history:
        print("     find the commits with: git log --all --find-object=<blob>")
    where = "history" if args.history else "tree"
    print(f"{'FAIL' if problems else 'OK  '} check_data ({where}): {files} files, "
          f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
