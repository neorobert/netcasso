"""Unit tests for tools/check_data.py (N-10).

Every value the check must flag is assembled at runtime, so this file passes the check itself.
"""
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("check_data", REPO / "tools" / "check_data.py")
cd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cd)


def j(*parts, sep=""):
    return sep.join(parts)


def kinds(text, path="docs/x.md"):
    return [k for _, k, _ in cd.scan_text(path, text)]


# --- addresses ------------------------------------------------------------------------------

PUBLIC_V4 = j("8", "8", "4", "4", sep=".")
PUBLIC_V6 = j("2606", "4700", "", "1111", sep=":")


@pytest.mark.parametrize("text", [
    "192.0.2.1", "198.51.100.7/24", "203.0.113.10", "10.1.2.3", "172.16.0.1", "192.168.1.1",
    "127.0.0.1", "169.254.1.1", "100.64.0.1", "224.0.0.5", "255.255.255.0", "0.0.0.255",
    "version 1.2.3.4.5", "path M1.5.2.3",
])
def test_ipv4_allowed(text):
    assert "ipv4" not in kinds(text)


def test_ipv4_public_flagged():
    assert kinds(f"ip address {PUBLIC_V4} 255.255.255.0") == ["ipv4"]
    assert kinds(f"neighbor {PUBLIC_V4}/32") == ["ipv4"]


@pytest.mark.parametrize("text", ["2001:db8::1", "2001:db8:0:1::/64", "::1", "fe80::1",
                                  "fd00::1", "ff02::5", "12:34:56", "Foo::Bar"])
def test_ipv6_allowed(text):
    assert "ipv6" not in kinds(text)


def test_ipv6_public_flagged():
    assert kinds(f"ipv6 address {PUBLIC_V6}/128") == ["ipv6"]


# --- MACs -----------------------------------------------------------------------------------

UA = ("00", "1b", "54", "aa", "bb", "cc")       # universally administered unicast (bit 1 clear)


@pytest.mark.parametrize("mac", [
    j(*UA, sep=":"),
    j(*UA, sep="-"),
    j(j(*UA[0:2]), j(*UA[2:4]), j(*UA[4:6]), sep="."),          # Cisco
    j(j(*UA[0:2]), j(*UA[2:4]), j(*UA[4:6]), sep="-"),          # Huawei
    j("SEP", *UA).upper(),                                      # Cisco phone device name
    j("n-sep", *UA),                                            # same, in a draw.io id
])
def test_mac_universal_flagged(mac):
    assert kinds(f"chassis {mac} port 1") == ["mac"]


@pytest.mark.parametrize("mac", [
    "02:00:00:00:01:01", "0200.0000.0101", "0200-0000-0101", "SEP020000000101",
    "01:80:c2:00:00:0e",                        # LLDP multicast: a group address, exempt
    "ff:ff:ff:ff:ff:ff",
])
def test_mac_allowed(mac):
    assert "mac" not in kinds(f"chassis {mac}")


def test_mac_forms_do_not_match_uuids_or_longer_tokens():
    assert "mac" not in kinds("id 123e4567-e89b-12d3-a456-426614174000")
    assert "mac" not in kinds(j("SEP", *UA, "FF"))


# --- secrets --------------------------------------------------------------------------------

V = j("Hunter", "2x")                            # a fake secret value


@pytest.mark.parametrize("line", [
    j("enable ", "secret ", "5 ", V),
    j("enable ", "password ", V),
    j(" ", "password ", "7 ", V, "  "),
    j("username admin privilege 15 ", "secret ", "9 ", V),
    j("snmp-server ", "community ", V, " RO"),
    j("key ", "7 ", V),
    j(" key-", "string ", V),
    j(" pre-shared-", "key ", V),
    j("crypto isakmp ", "key ", V, " address 192.0.2.1"),
    j("set ", "password ", V),
    j("set ", "passwd ", "ENC ", V),
    j("set ", "psksecret ", V),
    j("encrypted-", "password ", '"', V, '"'),
    j("snmp-server user u1 g1 v3 ", "au", "th sha ", V, " pr", "iv aes 128 ", V),
    j("authentication-", "key ", V),
    j("privacy-", "password ", V),
    j("usm-user v3 u1 authentication-mode sha ", "cipher ", V),
    j("hash ", "$6$", "rounds", "abcdefgh12345678"),
    j("$1$", "abcd", "efgh", "ijkl"),
    j("$9$", "Ab3dEf7hIjKl"),
    j("-----BEGIN ", "RSA PRIVATE KEY", "-----"),
])
def test_secret_flagged(line):
    assert "secret" in kinds(line)


def test_secret_value_never_reported():
    found = cd.scan_text("x.cfg", j("snmp-server ", "community ", V, " RO"))
    assert found and all(V not in value for _, _, value in found)
    assert found[0][2].startswith("sha256:")


@pytest.mark.parametrize("line", [
    "The password field is checked.", "a key value pair", "Price: $1 and $5",
    "## Secrets", "ssh public key", "the cipher suite list",
])
def test_secret_prose_allowed(line):
    assert "secret" not in kinds(line)


# --- domains --------------------------------------------------------------------------------

REAL = j("core1", "corp", "acme", "co", sep=".")


@pytest.mark.parametrize("path", ["tests/fixtures/captures/x.txt", "tests/golden/a/static.svg",
                                  "skill/netcasso/examples/import/cisco-cdp/acc-1.txt",
                                  "src/netcasso/data/examples/x.yaml"])
def test_domain_flagged_in_data(path):
    assert kinds(f"Device ID: {REAL}", path) == ["domain"]


@pytest.mark.parametrize("path", ["docs/plan/x.md", "README.md", "tests/test_x.py"])
def test_domain_not_checked_in_docs_or_code(path):
    assert "domain" not in kinds(f"see {REAL}", path)


@pytest.mark.parametrize("name", ["CORE-1.campus.example", "sw1.example.com", "a.example.net",
                                  "b.example.org", "fw.lab", "x.test", "y.invalid", "z.local",
                                  "spec.yaml", "static.svg"])
def test_domain_allowed(name):
    assert "domain" not in kinds(f"Device ID: {name}", "tests/fixtures/captures/x.txt")


# --- emails ---------------------------------------------------------------------------------

def test_email_flagged_anywhere():
    addr = j("jane", "@", "corp", ".", "co")
    assert kinds(f"contact {addr}", "docs/x.md") == ["email"]
    assert kinds(f"contact {addr}", "tests/fixtures/x.txt") == ["email"]   # not also a domain


@pytest.mark.parametrize("addr", ["123+someone@users.noreply.github.com",
                                  "noc@example.com", "a@b.example.org", "ops@site.example"])
def test_email_allowed(addr):
    assert "email" not in kinds(f"mail {addr}")


# --- allowlist and runs ---------------------------------------------------------------------

def test_allowlist(tmp_path):
    f = tmp_path / "allow"
    f.write_text("tests/golden/* domain www.w3.org  # namespace\n", encoding="utf-8")
    rules = cd.load_allowlist(f)
    assert cd.allowed(rules, "tests/golden/a/static.svg", "domain", "WWW.w3.org")
    assert not cd.allowed(rules, "skill/x.yaml", "domain", "www.w3.org")
    assert not cd.allowed(rules, "tests/golden/a/static.svg", "mac", "www.w3.org")


def test_allowlist_needs_a_reason(tmp_path):
    f = tmp_path / "allow"
    f.write_text("tests/* domain www.w3.org\n", encoding="utf-8")
    with pytest.raises(ValueError):
        cd.load_allowlist(f)


def test_repository_is_clean():
    r = subprocess.run([sys.executable, str(REPO / "tools" / "check_data.py")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_explicit_file_is_checked(tmp_path):
    bad = tmp_path / "capture.txt"
    bad.write_text(f"Device ID: {REAL}\nIP address: {PUBLIC_V4}\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(REPO / "tools" / "check_data.py"), str(bad)],
                       capture_output=True, text=True)
    assert r.returncode == 1
    assert "domain" in r.stdout and "ipv4" in r.stdout


def test_history_mode_runs():
    r = subprocess.run([sys.executable, str(REPO / "tools" / "check_data.py"), "--history"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
    assert "check_data (history)" in r.stdout
