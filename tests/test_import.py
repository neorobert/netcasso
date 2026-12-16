"""The importer as a library (migration step 6, ADR 0008): captures as text, any order, explicit
rejections, structured notes. Synthetic captures only (generic names, RFC 5737 addresses)."""
import itertools
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from netcasso import api
from netcasso.api import Capture, CaptureImportError
from netcasso.engine import iconlib, import_neighbors

REPO = Path(__file__).resolve().parent.parent
IMPORT = REPO / "src" / "netcasso" / "data" / "examples" / "import"
SCRIPTS = REPO / "skill" / "netcasso" / "scripts"
FIXTURES = {"campus-cdp": "cisco-cdp", "dc-lldp": "multivendor-lldp"}
MARKER = "SECRET-7f3a"


def fixture_captures(folder):
    return [Capture(p.name, p.read_text(encoding="utf-8")) for p in sorted((IMPORT / folder).glob("*.txt"))]


def dump(result):
    return yaml.safe_dump(result.spec, sort_keys=False, allow_unicode=True)


def cdp(host, *neighbours):
    """A `show cdp neighbors detail` capture. host=None leaves out the prompt.
    neighbours: (device, local port, remote port)."""
    lines = [f"{host}#show cdp neighbors detail"] if host else []
    for dev, local, remote in neighbours:
        lines += ["-------------------------", f"Device ID: {dev}", "Entry address(es):",
                  "  IP address: 192.0.2.10", "Platform: TestOS,  Capabilities: Switch",
                  f"Interface: {local},  Port ID (outgoing port): {remote}", ""]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- order (N-08)
@pytest.mark.parametrize("stem,folder", sorted(FIXTURES.items()))
def test_every_order_gives_the_stored_spec(stem, folder):
    """All 6 / 24 orders of the fixture captures give the same bytes, equal to the stored spec."""
    stored = (IMPORT / f"{stem}.yaml").read_text(encoding="utf-8")
    title = yaml.safe_load(stored)["meta"]["title"]
    caps = fixture_captures(folder)
    outputs = {dump(api.import_captures(list(order), title=title)) for order in itertools.permutations(caps)}
    assert outputs == {stored}


def test_missing_hostnames_fall_back_to_the_name():
    a = Capture("sw-a.txt", cdp(None, ("CORE-01", "Gi1/0/1", "Gi1/0/11")))
    b = Capture("sw-b.txt", cdp(None, ("CORE-01", "Gi1/0/1", "Gi1/0/12")))
    one, two = api.import_captures([a, b]), api.import_captures([b, a])
    assert dump(one) == dump(two)
    assert {n["id"] for n in one.spec["nodes"]} == {"sw-a", "sw-b", "core-01"}


def test_duplicate_hostnames_are_order_independent():
    """Two captures from the same host (say, two pastes) merge the same way in either order."""
    a = Capture("first.txt", cdp("SW1", ("CORE-01", "Gi1/0/1", "Gi1/0/11")))
    b = Capture("second.txt", cdp("sw1", ("CORE-02", "Gi1/0/2", "Gi1/0/11")))
    c = Capture("copy.txt", a.text)                      # same text, another name
    outputs = {dump(api.import_captures(list(order))) for order in itertools.permutations([a, b, c])}
    assert len(outputs) == 1


def test_huawei_hint_is_per_capture():
    assert import_neighbors.short_if("GigabitEthernet0/0/1", huawei=True) == "GE0/0/1"
    assert import_neighbors.short_if("GigabitEthernet0/0/1") == "Gi0/0/1"


# ---------------------------------------------------------------- rejections (R-07)
def test_csv_as_capture_is_rejected_and_the_rest_import():
    caps = fixture_captures("cisco-cdp")
    csv_text = "CORE-01,Gi1/0/1,SW1,Gi0/1\nCORE-01,Gi1/0/2,SW2,Gi0/1\n"
    r = api.import_captures(caps + [Capture("links.csv", csv_text)])
    assert len(r.spec["nodes"]) == 7 and len(r.spec["links"]) == 8
    assert [(x.name, x.hint) for x in r.rejected] == [("links.csv", import_neighbors.CSV_HINT)]
    assert "CSV box" in r.rejected[0].hint


@pytest.mark.parametrize("text,reason", [
    (f"just some notes {MARKER}\nnothing to see\n", import_neighbors.NOT_RECOGNISED),
    ("   \n\t\n", "empty capture"),
    ("", "empty capture"),
])
def test_unrecognised_input_is_rejected(text, reason):
    r = api.import_captures([Capture("slot 2", text)])
    assert r.spec is None and r.notes == ()
    (rej,) = r.rejected
    assert (rej.name, rej.reason) == ("slot 2", reason)
    assert rej.hint == import_neighbors.ACCEPTED and "show cdp neighbors" in rej.hint


def test_nothing_to_import():
    with pytest.raises(CaptureImportError):
        api.import_captures([])
    with pytest.raises(CaptureImportError):
        api.import_captures([], csv_text="")


def test_messages_never_quote_input():
    """N-03: names and line numbers only, never the content."""
    r = api.import_captures(
        [Capture("a.txt", f"{MARKER} hello\n"), Capture("b.txt", f"{MARKER},x,y,z\n"),
         Capture("c.txt", cdp("SW1", ("CORE-01", "Gi1/0/1", "Gi1/0/11")))],
        csv_text=f"CORE-01,,SW1,\n,{MARKER},SW2,\n")
    assert len(r.rejected) == 3
    for item in (*r.rejected, *r.notes):
        assert MARKER not in str(item) and MARKER not in repr(item)


# ---------------------------------------------------------------- CSV (R-03)
def test_csv_alone():
    r = api.import_captures([], csv_text="# a,a_port,b,b_port\nCORE-01,Gi1/0/1,SW1,Gi0/1\n"
                                         "CORE-01,Gi1/0/2,SW2,Gi0/1\nFW-A,port1,CORE-01,Gi1/0/3\n")
    assert len(r.spec["nodes"]) == 4 and len(r.spec["links"]) == 3 and r.rejected == ()
    assert api.validate(r.spec).ok


def test_bad_csv_row_is_rejected_by_line_number():
    r = api.import_captures([], csv_text="a,a_port,b,b_port\nCORE-01,Gi1/0/1,SW1,Gi0/1\n"
                                         ",Gi1/0/2,SW2,Gi0/1\n\nCORE-01,Gi1/0/3,,\nFW-A,port1,CORE-01,Gi1/0/4\n")
    assert [x.name for x in r.rejected] == ["CSV line 3", "CSV line 5"]
    assert {n["id"] for n in r.spec["nodes"]} == {"core-01", "sw1", "fw-a"}
    assert len(r.spec["links"]) == 2


def test_only_bad_csv_rows():
    r = api.import_captures([], csv_text=",x,,y\n")
    assert r.spec is None and [x.name for x in r.rejected] == ["CSV line 1"]


# ---------------------------------------------------------------- notes (R-06)
def test_one_sided_note_names_device_and_port():
    """SW1 reports CORE-01; CORE-01 was captured too but doesn't report SW1 back."""
    r = api.import_captures([
        Capture("sw1.txt", cdp("SW1", ("CORE-01", "GigabitEthernet0/1", "GigabitEthernet1/0/1"))),
        Capture("core.txt", cdp("CORE-01", ("SW2", "GigabitEthernet1/0/2", "GigabitEthernet0/1"))),
    ])
    one_sided = [n for n in r.notes if n.kind == "one-sided"]
    assert len(one_sided) == 1
    note = one_sided[0]
    assert note.device in {n["id"] for n in r.spec["nodes"]}
    assert note.port and str(note) == note.text and note.text.startswith("one-sided:")


def test_note_kinds():
    kinds = {"one-sided", "guessed-vendor", "port-conflict", "parallel", "shared-segment", "duplicate-hostname",
             "l2-bridge"}
    r = api.import_captures([Capture("sw1.txt", cdp("SW1", ("CORE-01", "Gi0/1", "Gi1/0/1"),
                                                         ("CORE-01", "Gi0/2", "Gi1/0/2"),
                                                         ("AP-1", "Gi0/3", "Gi0"), ("AP-2", "Gi0/3", "Gi0")))])
    got = {n.kind for n in r.notes}
    assert got and got <= kinds
    assert {"parallel", "shared-segment"} <= got
    assert all(n.device is None or n.device in {x["id"] for x in r.spec["nodes"]} for n in r.notes)


# ---------------------------------------------------------------- library and CLI behaviour
def test_library_prints_and_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    api.import_captures(fixture_captures("cisco-cdp") + [Capture("x", "")], csv_text="A,1,B,2\n")
    assert capsys.readouterr() == ("", "")
    assert os.listdir(tmp_path) == []


def test_cli_all_rejected(tmp_path):
    bad = tmp_path / "folder-name-not-shown" / "notes.txt"
    bad.parent.mkdir()
    bad.write_text("nothing here\n", encoding="utf-8")
    out = tmp_path / "out.yaml"
    r = subprocess.run([sys.executable, str(SCRIPTS / "import_neighbors.py"), str(bad), "-o", str(out)],
                       cwd=tmp_path, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1 and not out.exists()
    assert "rejected  notes.txt:" in r.stderr and "folder-name-not-shown" not in r.stderr


def test_cli_partial_rejection(tmp_path):
    files = sorted((IMPORT / "cisco-cdp").glob("*.txt"))
    extra = tmp_path / "links.csv"
    extra.write_text("CORE-01,Gi1/0/1,SW1,Gi0/1\n", encoding="utf-8")
    out = tmp_path / "out.yaml"
    r = subprocess.run([sys.executable, str(SCRIPTS / "import_neighbors.py"), *map(str, files), str(extra),
                        "-o", str(out), "--title", "T"], cwd=tmp_path, capture_output=True, text=True,
                       encoding="utf-8")
    assert r.returncode == 0 and out.exists()
    assert "rejected  links.csv:" in r.stderr and "CSV box" in r.stderr


# ---------------------------------------------------------------- anonymize
IPV4 = r"\b(?:\d{1,3}\.){3}\d{1,3}\b"


def originals(folder):
    """Every name and address of the fixture set: hostnames with and without domain, the domains,
    the capture file stems and every IPv4 address in the text. Lower-cased."""
    import re
    caps = fixture_captures(folder)
    found = set()
    for keep in (False, True):
        spec = api.import_captures(caps, keep_domain=keep).spec
        for n in spec["nodes"]:
            if n["id"].startswith("seg-"):        # a shared segment the importer drew, not a device
                continue
            name = n["label"].rstrip("…")
            found.add(name)
            if "." in name and not re.fullmatch(IPV4, name):
                found.add(name.split(".", 1)[1])
    found |= {Path(c.name).stem for c in caps}
    for c in caps:
        found |= set(re.findall(IPV4, c.text))
    return {s.lower() for s in found if s}


@pytest.mark.parametrize("folder", sorted(FIXTURES.values()))
@pytest.mark.parametrize("keep_domain", [False, True])
def test_anonymize_leaves_no_hostname_or_address(folder, keep_domain, tmp_path):
    """No original hostname, domain or address appears in the spec, the static, animated and
    draw.io outputs, the notes, the rejections, the summary or the CLI's messages."""
    caps = fixture_captures(folder)
    # a capture named after a device, rejected: its name must not come back either
    extra = Capture(caps[0].name, "nothing recognisable\n")
    r = api.import_captures(caps + [extra], anonymize=True, keep_domain=keep_domain)
    assert r.rejected and r.notes is not None
    spec = r.spec
    animated = dict(spec, flows=[{"id": "f1", "kind": "packet", "path": [spec["links"][0]["a"]["node"],
                                                                          spec["links"][0]["b"]["node"]]}])
    outputs = {
        "spec": dump(r),
        "svg": api.render_svg(spec, date="2000-01-01").svg,
        "anim": api.render_anim(animated, date="2000-01-01").svg,
        "drawio": api.render_drawio(spec).xml,
        "notes": "\n".join(n.text + " " + str(n.device) + " " + str(n.port) for n in r.notes),
        "rejected": "\n".join(str(x) for x in r.rejected),
        "summary": r.summary,
    }
    files = sorted((IMPORT / folder).glob("*.txt"))
    out = tmp_path / "out.yaml"
    args = ["--anonymize"] + (["--keep-domain"] if keep_domain else [])
    cli = subprocess.run([sys.executable, str(SCRIPTS / "import_neighbors.py"), *map(str, files), *args,
                          "-o", str(out)], cwd=tmp_path, capture_output=True, text=True, encoding="utf-8")
    assert cli.returncode == 0
    outputs["cli"] = cli.stdout + cli.stderr
    outputs["cli-spec"] = out.read_text(encoding="utf-8")
    leaks = {(where, s) for where, text in outputs.items() for s in originals(folder) if s in text.lower()}
    assert not leaks


def test_anonymize_note_texts():
    """Every note kind, anonymized: the texts and device ids show labels only. The fixture sets
    give no notes, so this builds one of each (hostnames chosen not to look like labels)."""
    hosts = ["ACCESS-SW-A", "DIST-CORE-A", "WAP-A", "WAP-B", "EDGE-SW-Z", "HUB-X", "AGG-S5735-01"]
    caps = [
        Capture("access-sw-a.txt", cdp("ACCESS-SW-A", ("DIST-CORE-A", "Gi0/1", "Gi1/0/1"),
                                       ("DIST-CORE-A", "Gi0/2", "Gi1/0/2"),
                                       ("WAP-A", "Gi0/3", "Gi0"), ("WAP-B", "Gi0/3", "Gi0"),
                                       ("HUB-X", "Gi0/4", "Gi0/1"))),
        Capture("dist-core-a.txt", cdp("DIST-CORE-A", ("EDGE-SW-Z", "Gi1/0/8", "Gi0/1"),
                                       ("HUB-X", "Gi1/0/9", "Gi0/1"))),
        Capture("hub-x.txt", "nothing recognisable\n"),
    ]
    # HUB-X Gi0/1 seen from two captured devices: two devices (duplicate-hostname). The CSV row
    # puts a second neighbour on EDGE-SW-Z Gi0/1: a port conflict (CSV rows never split).
    r = api.import_captures(caps, csv_text="ACCESS-SW-A,Gi0/9,AGG-S5735-01,GE0/0/1\n"
                                           "WAP-A,Gi0,EDGE-SW-Z,Gi0/1\n", anonymize=True)
    assert {n.kind for n in r.notes} == {"one-sided", "guessed-vendor", "port-conflict", "parallel",
                                         "shared-segment", "duplicate-hostname"}
    ids = {n["id"] for n in r.spec["nodes"]}
    assert all(n.device is None or n.device in ids for n in r.notes)
    text = "\n".join([dump(r), r.summary, *(str(x) for x in r.rejected),
                      *(f"{n.text} {n.device} {n.port}" for n in r.notes)]).lower()
    assert [h for h in hosts if h.lower() in text] == []
    # no hostname fragment either: the Huawei model guessed from AGG-S5735-01 is dropped
    assert "s5735" not in text
    guessed = next(n for n in r.notes if n.kind == "guessed-vendor")
    assert "model" not in next(x for x in r.spec["nodes"] if x["id"] == guessed.device)


def test_anonymize_keeps_platform_models_without_versions():
    """Anonymized, a model from the platform field stays (it names no site); a software version
    after it, or in brackets, is dropped. Without anonymize nothing changes."""
    detail = ("SW-HOST-Q#show cdp neighbors detail\n-------------------------\nDevice ID: CORE-HOST-Q\n"
              "Entry address(es):\n  IP address: 192.0.2.20\n"
              "Platform: cisco C9300-48P 17.9.4a (CAT9K_IOSXE),  Capabilities: Switch IGMP\n"
              "Interface: Gi0/1,  Port ID (outgoing port): Gi1/0/1\n\n")
    caps = [Capture("sw.txt", detail)]
    plain_spec = api.import_captures(caps).spec
    anon = api.import_captures(caps, anonymize=True).spec
    assert {n.get("model") for n in plain_spec["nodes"]} == {None, "C9300-48P 17.9.4a (CAT9K_IOSXE)"}
    assert {n.get("model") for n in anon["nodes"]} == {None, "C9300-48P"}
    cdp_set = api.import_captures(fixture_captures("cisco-cdp"), anonymize=True).spec
    assert "C9200-48P" in {n.get("model") for n in cdp_set["nodes"]}
    assert not any(n.get("sublabel") for n in anon["nodes"])


# ---------------------------------------------------------------- duplicate hostnames
def config(host, mgmt):
    """A minimal running-config: hostname and one management address (RFC 5737)."""
    return (f"hostname {host}\n!\ninterface Vlan1\n ip address {mgmt} 255.255.255.0\n!\n"
            "interface FastEthernet0/1\n no shutdown\n!\n")


def every_order(caps, **kw):
    """The import of every order of caps; asserts they are all the same, returns one."""
    results = [api.import_captures(list(order), **kw) for order in itertools.permutations(caps)]
    assert len({dump(r) for r in results}) == 1
    assert len({tuple(r.notes) for r in results}) == 1
    return results[0]


def labels(r):
    return sorted(n["label"] for n in r.spec["nodes"])


def test_cdp_and_config_of_one_host_merge():
    r = every_order([Capture("sw-cdp.txt", cdp("SW1", ("CORE-01", "Fa0/1", "Gi1/0/1"))),
                     Capture("sw-run.txt", config("SW1", "192.0.2.11"))])
    assert labels(r) == ["CORE-01", "SW1"]
    dup = [n for n in r.notes if n.kind == "duplicate-hostname"]
    assert len(dup) == 1 and "merged" in dup[0].text and dup[0].device == "sw1"


def test_same_name_captures_with_different_cabling_split():
    """Two lab switches both called Switch: Fa0/1 goes to R-A on one, to R-B on the other."""
    r = every_order([Capture("one.txt", cdp("Switch", ("R-A", "Fa0/1", "Gi0/1"))),
                     Capture("two.txt", cdp("Switch", ("R-B", "Fa0/1", "Gi0/1")))])
    assert labels(r) == ["R-A", "R-B", "Switch", "Switch-2"]
    dup = [n for n in r.notes if n.kind == "duplicate-hostname"]
    assert len(dup) == 1 and "split into 2 devices" in dup[0].text and "Fa0/1 reports different" in dup[0].text
    ends = {frozenset((l["a"]["node"], l["b"]["node"])) for l in r.spec["links"]}
    assert len(ends) == 2 and all(len(e) == 2 for e in ends)


def test_same_name_captures_with_different_identity_split():
    r = every_order([Capture("a.txt", config("SW1", "192.0.2.11")),
                     Capture("b.txt", config("SW1", "192.0.2.12"))])
    assert labels(r) == ["SW1", "SW1-2"]
    dup = next(n for n in r.notes if n.kind == "duplicate-hostname")
    assert "different management address" in dup.text and "192.0.2" not in dup.text


def test_neighbour_of_a_split_host_resolves_by_back_reference():
    """R-A is captured and sees Switch on Fa0/1; both Switch captures exist: R-A's entry joins the
    Switch that reports R-A back, so no third switch appears."""
    r = every_order([Capture("one.txt", cdp("Switch", ("R-A", "Fa0/1", "Gi0/1"))),
                     Capture("two.txt", cdp("Switch", ("R-B", "Fa0/1", "Gi0/1"))),
                     Capture("ra.txt", cdp("R-A", ("Switch", "Gi0/1", "Fa0/1")))])
    assert labels(r) == ["R-A", "R-B", "Switch", "Switch-2"]
    assert not [n for n in r.notes if n.kind == "one-sided"]


def test_uncaptured_neighbour_on_one_port_from_two_devices_splits():
    r = every_order([Capture("ra.txt", cdp("R-A", ("R-B", "Gi0/0", "Gi0/0"), ("Switch", "Gi0/1", "FastEthernet0/1"))),
                     Capture("rb.txt", cdp("R-B", ("R-A", "Gi0/0", "Gi0/0"), ("Switch", "Gi0/1", "FastEthernet0/1")))])
    assert labels(r) == ["R-A", "R-B", "Switch", "Switch-2"]
    assert len(r.spec["links"]) == 3
    assert not [n for n in r.notes if n.kind == "port-conflict"]
    dup = [n for n in r.notes if n.kind == "duplicate-hostname"]
    assert len(dup) == 1 and dup[0].port == "Fa0/1" and "hub" in dup[0].text
    assert "Fa0/1 seen from R-A and R-B" in dup[0].text


def test_port_conflict_note_shows_the_port_as_written():
    r = api.import_captures([Capture("ra.txt", cdp("R-A", ("SW9", "Gi0/1", "FastEthernet0/1")))],
                            csv_text="R-B,Gi0/1,SW9,Fa0/1\n")
    pc = [n for n in r.notes if n.kind == "port-conflict"]
    assert len(pc) == 1 and "port Fa0/1 " in pc[0].text and "100m" not in pc[0].text


def test_duplicate_hostname_notes_anonymized():
    r = every_order([Capture("one.txt", cdp("SWITCH-QZX-Q", ("ROUTER-QZX-A", "Fa0/1", "Gi0/1"))),
                     Capture("two.txt", cdp("SWITCH-QZX-Q", ("ROUTER-QZX-B", "Fa0/1", "Gi0/1"))),
                     Capture("three.txt", cdp("ROUTER-QZX-C", ("HUB-QZX-Z", "Gi0/1", "Fa0/1"))),
                     Capture("four.txt", cdp("ROUTER-QZX-D", ("HUB-QZX-Z", "Gi0/1", "Fa0/1")))], anonymize=True)
    dup = [n for n in r.notes if n.kind == "duplicate-hostname"]
    assert len(dup) == 2
    text = (dump(r) + "".join(f"{n.text} {n.device} {n.port}" for n in r.notes)).lower()
    assert "qzx" not in text


# ---------------------------------------------------------------- lab fixture: two "Switch"es
LAB = REPO / "tests" / "fixtures" / "captures" / "cisco" / "lab-duplicate-names"


def test_lab_duplicate_names_fixture():
    """Packet Tracer lab: RouterA and RouterB captured, each with a 2960 called "Switch" on its
    Gi0/1 (Fa0/1 at the switch end). Two switches, not one with a port conflict."""
    caps = [Capture(p.name, p.read_text(encoding="utf-8")) for p in sorted(LAB.glob("*.txt"))]
    r = every_order(caps)
    assert labels(r) == ["RouterA", "RouterB", "Switch", "Switch-2"]
    assert len(r.spec["links"]) == 3
    assert not [n for n in r.notes if n.kind == "port-conflict"]
    dup = [n for n in r.notes if n.kind == "duplicate-hostname"]
    assert len(dup) == 1 and dup[0].port == "Fa0/1"
    types = {n["label"]: (n["type"], n["tier"]) for n in r.spec["nodes"]}
    assert types["Switch"][0] == types["Switch-2"][0] == "switch-l2"
    assert types["Switch"][1] != types["RouterA"][1]          # not in the routers' row



LAB2 = REPO / "tests" / "fixtures" / "captures" / "cisco" / "lab-two-switches"


def test_lab_two_switches_fixture():
    """Packet Tracer lab, only the switches captured (brief CDP): Router (a 2901, platform
    "C2900", capability R) on Switch0 Fa0/1 with subinterfaces, Switch0 Fa0/2 to Switch1 Fa0/1.
    Both switches are called "Switch". The Router is a router, not an L3 switch."""
    caps = [Capture(p.name, p.read_text(encoding="utf-8")) for p in sorted(LAB2.glob("*.txt"))]
    r = every_order(caps)
    assert labels(r) == ["Router", "Switch", "Switch-2"]
    assert len(r.spec["links"]) == 2                          # Gi0/0.10 and .20 fold into Gi0/0
    dup = [n for n in r.notes if n.kind == "duplicate-hostname"]
    assert len(dup) == 1
    types = {n["label"]: n["type"] for n in r.spec["nodes"]}
    assert types == {"Router": "router", "Switch": "switch-l2", "Switch-2": "switch-l2"}

@pytest.mark.parametrize("platform,caps,want", [
    ("cisco 2960", "Switch", "switch-l2"), ("cisco 3560", "Switch Router", "switch-l3"),
    ("cisco 2911", "Router", "router"), ("cisco 1941", "Router", "router"),
    ("cisco 4331", "Router", "router"), ("cisco ISR4431/K9", "Router", "router"),
])
def test_catalyst_numbers_are_switches_isr_numbers_routers(platform, caps, want):
    assert import_neighbors.infer(platform, caps)[1] == want


# ---------------------------------------------------------------- platform family beats capabilities
# (CDP platform, software family as in the version / LLDP system description). ISRs advertise
# "Router Switch IGMP" (LLDP "B, R"); the platform still makes them routers.
ROUTERS = [
    ("cisco CISCO1921/K9", "C1900"), ("cisco CISCO1941W-E/K9", "C1900"), ("cisco C1900", "C1900"),
    ("cisco CISCO2901/K9", "C2900"), ("cisco CISCO2911/K9", "C2900"), ("cisco C2900", "C2900"),
    ("cisco CISCO3925/K9", "C3900"), ("cisco CISCO3945E/K9", "C3900e"), ("cisco C3900", "C3900"),
    ("cisco ISR4321/K9", "ISR"), ("cisco ISR4331/K9", "ISR"), ("cisco ISR4451-X/K9", "ISR"),
    ("cisco C1111-8P", "ISR"), ("cisco C8200-1N-4T", "c8000be"), ("cisco C8300-1N1S-6T", "c8000be"),
]
SWITCHES = [
    ("cisco WS-C2960X-48FPD-L", "C2960X"), ("cisco 2960", "C2960"), ("cisco WS-C3560CX-12PC-S", "C3560CX"),
    ("cisco WS-C3750X-48P", "C3750E"), ("cisco WS-C3850-24P", "CAT3K_CAA"),
    ("cisco C9200L-24P-4G", "CAT9K_LITE_IOSXE"), ("cisco C9300-48P", "CAT9K_IOSXE"),
    ("cisco C9500-24Y4C", "CAT9K_IOSXE"),
]


def _cdp_entry(platform, family, caps):
    soft = (f"Cisco IOS Software, {family} Software ({family}-UNIVERSALK9-M), Version 15.9(3)M"
            if family.upper().startswith("C") else f"Cisco IOS XE Software, Version 17.09.04a, {family} Software")
    text = ("SW1#show cdp neighbors detail\n-------------------------\nDevice ID: R1\nEntry address(es):\n"
            f"  IP address: 192.0.2.1\nPlatform: {platform},  Capabilities: {caps}\n"
            "Interface: GigabitEthernet1/0/1,  Port ID (outgoing port): GigabitEthernet0/0\n"
            f"Holdtime : 150 sec\n\nVersion :\n{soft}\n\nadvertisement version: 2\n")
    (e,) = import_neighbors.parse_cdp_detail(text)
    return e


def _lldp_entry(family, caps):
    text = ("SW1#show lldp neighbors detail\n------------------------------------------------\n"
            "Local Intf: Gi1/0/1\nChassis id: 0200.0000.0001\nPort id: Gi0/0\nSystem Name: R1\n\n"
            f"System Description: \nCisco IOS Software, {family} Software ({family}-UNIVERSALK9-M), "
            f"Version 15.9(3)M\n\nSystem Capabilities: B,R\nEnabled Capabilities: {caps}\n"
            "Management Addresses:\n    IP: 192.0.2.1\n")
    (e,) = import_neighbors.parse_lldp_detail(text)
    return e


@pytest.mark.parametrize("platform,family", ROUTERS)
@pytest.mark.parametrize("form", ["cdp", "lldp"])
def test_router_family_beats_capabilities(form, platform, family):
    e = _cdp_entry(platform, family, "Router Switch IGMP") if form == "cdp" else _lldp_entry(family, "B,R")
    assert import_neighbors.infer(e["platform"], e["caps"]) == ("cisco", "router")


@pytest.mark.parametrize("platform,family", SWITCHES)
@pytest.mark.parametrize("form", ["cdp", "lldp"])
@pytest.mark.parametrize("routed", [False, True])
def test_catalyst_is_a_switch_layer_by_capabilities(form, platform, family, routed):
    if form == "cdp":
        e = _cdp_entry(platform, family, "Router Switch IGMP" if routed else "Switch IGMP")
    else:
        e = _lldp_entry(family, "B,R" if routed else "B")
    assert import_neighbors.infer(e["platform"], e["caps"]) == ("cisco", "switch-l3" if routed else "switch-l2")


@pytest.mark.parametrize("platform,caps", [("TestOS", "Router Switch IGMP"), ("", "B,R"),
                                           ("cisco", "Router Switch IGMP")])
def test_router_and_switch_capabilities_without_known_platform_stay_l3(platform, caps):
    assert import_neighbors.infer(platform, caps)[1] == "switch-l3"


# ---------------------------------------------------------------- brief tables and spaced names
CDP_BRIEF = """\
SW1#show cdp neighbors
Device ID        Local Intrfce     Holdtme    Capability  Platform  Port ID
Radio Hub North  Gig 1/0/7         150              S I   IE-3300-8 Gig 1/1
A VERY LONG DEVICE NAME.example.net
                 Gig 1/0/8         150              R I   ISR4331/K Gig 0/0/1
SEP02005E100099  Gig 1/0/5         139             H P M  IP Phone  Port 1

Total cdp entries displayed : 3
"""
NXOS_CDP_BRIEF = """\
NX1# show cdp neighbors
Device-ID          Local Intrfce  Hldtme Capability  Platform      Port ID
LEAF-SWITCH-NUMBER-0001(ABC1234567)
                    Eth1/1         150    R S I s   N9K-C93180YC- Eth1/49
"""
LLDP_BRIEF = """\
SW1#show lldp neighbors
Device ID           Local Intf     Hold-time  Capability      Port ID
WAN-RTR-1.example.neGi1/0/1        120        R               Gi0/0/1
Site North Hill     Gi1/0/20       120        B               0200.5e10.0012
A wrapped radio site name
                    Gi1/0/21       120        B               0200.5e10.0013

Total entries displayed: 3
"""


def test_cdp_brief_columns_keep_spaces_and_wrapped_names():
    got = [(e["dev"], e["local"], e["port"], e["platform"]) for e in import_neighbors.parse_tables(CDP_BRIEF)]
    assert got == [("Radio Hub North", "Gig 1/0/7", "Gig 1/1", "IE-3300-8"),
                   ("A VERY LONG DEVICE NAME.example.net", "Gig 1/0/8", "Gig 0/0/1", "ISR4331/K"),
                   ("SEP02005E100099", "Gig 1/0/5", "Port 1", "IP Phone")]


def test_nxos_cdp_brief_header_and_wrap():
    got = [(e["dev"], e["local"], e["port"]) for e in import_neighbors.parse_tables(NXOS_CDP_BRIEF)]
    assert got == [("LEAF-SWITCH-NUMBER-0001(ABC1234567)", "Eth1/1", "Eth1/49")]


def test_lldp_brief_columns_glued_spaced_and_wrapped():
    got = [(e["dev"], e["local"], e["port"], e["truncated"]) for e in import_neighbors.parse_tables(LLDP_BRIEF)]
    assert got == [("WAN-RTR-1.example.ne", "Gi1/0/1", "Gi0/0/1", True),
                   ("Site North Hill", "Gi1/0/20", "0200.5e10.0012", False),
                   ("A wrapped radio site name", "Gi1/0/21", "0200.5e10.0013", False)]


def test_lldp_detail_system_name_keeps_spaces():
    text = ("SW1#show lldp neighbors detail\nLocal Intf: Gi1/0/25\nChassis id: 0200.5e00.0001\n"
            "Port id: 0200.5e10.0001\nSystem Name: Radio Link North \n\nSystem Description: \n"
            "- not advertised\n\nEnabled Capabilities: B,W\n\nTotal entries displayed: 1\n")
    assert [e["dev"] for e in import_neighbors.parse_lldp_detail(text)] == ["Radio Link North"]


# ---------------------------------------------------------------- names and the split rule
def lldp(host, *neighbours):
    """A Cisco `show lldp neighbors detail` capture. neighbours: (system name, local port, port id)."""
    lines = [f"{host}#show lldp neighbors detail"]
    for dev, local, port in neighbours:
        lines += ["------------------------------------------------", f"Local Intf: {local}",
                  "Chassis id: 0200.5e00.0001", f"Port id: {port}", f"System Name: {dev}", "",
                  "System Description: ", "TestOS", "", "Enabled Capabilities: B", ""]
    return "\n".join(lines + ["Total entries displayed: 1", ""])


@pytest.mark.parametrize("raw", ["WAN-RTR-1.example.net", "wan-rtr-1.example.ne", "WAN-RTR-1(ABC1234567)",
                                 "WAN-RTR-1.example.net(ABC1234567)", " wan-rtr-1 "])
def test_name_key_ignores_domain_serial_and_case(raw):
    assert import_neighbors.name_key(raw) == "wan-rtr-1"


def test_bare_and_truncated_names_fold_into_the_one_full_name():
    r = every_order([Capture("a.txt", cdp("SW1", ("R1.campus.example.net", "Gi0/1", "Gi0/0"))),
                     Capture("b.txt", cdp("SW2", ("R1", "Gi0/1", "Gi0/1"))),
                     Capture("c.txt", "SW3#show lldp neighbors\nDevice ID           Local Intf     Hold-time  "
                                      "Capability      Port ID\nR1.campus.example.neGi1/0/1        120        R"
                                      "               Gi0/2\n\nTotal entries displayed: 1\n")])
    assert labels(r) == ["R1", "SW1", "SW2", "SW3"]
    assert not [n for n in r.notes if n.kind == "duplicate-hostname"]


def test_same_hostname_in_two_domains_stays_two_devices():
    r = every_order([Capture("a.txt", cdp("SW1", ("SRV1.a.example", "Gi0/1", "eth0"),
                                          ("SRV1.b.example", "Gi0/2", "eth0")))])
    assert labels(r) == ["SRV1.a.example", "SRV1.b.example", "SW1"]
    dup = [n for n in r.notes if n.kind == "duplicate-hostname"]
    assert len(dup) == 1 and "2 domains" in dup[0].text


def test_bare_name_matching_two_domains_is_its_own_device():
    r = every_order([Capture("a.txt", cdp("SW1", ("SRV1.a.example", "Gi0/1", "eth0"),
                                          ("SRV1.b.example", "Gi0/2", "eth0"))),
                     Capture("b.txt", cdp("SW2", ("SRV1", "Gi0/1", "eth1")))])
    assert labels(r) == ["SRV1", "SRV1.a.example", "SRV1.b.example", "SW1", "SW2"]
    texts = [n.text for n in r.notes if n.kind == "duplicate-hostname"]
    assert any("matches none" in t for t in texts) and any("2 domains" in t for t in texts)


def test_lldp_captures_of_two_switches_with_one_name_split():
    """Two different switches both called SW: Gi1/0/1 reaches different switches (interface port ids)."""
    r = every_order([Capture("one.txt", lldp("SW", ("DIST-A", "Gi1/0/1", "Gi1/0/48"))),
                     Capture("two.txt", lldp("SW", ("DIST-B", "Gi1/0/1", "Gi1/0/48")))])
    assert labels(r) == ["DIST-A", "DIST-B", "SW", "SW-2"]


@pytest.mark.parametrize("macs", [("0200.5e10.0001", "0200.5e10.0002"), ("02:00:5e:10:00:01", "02:00:5e:10:00:02"),
                                  ("02-00-5e-10-00-01", "02-00-5e-10-00-02"), ("02005e100001", "02005e100002")])
def test_mac_port_ids_never_split(macs):
    """The same with MAC port ids: radios or L2 bridges, proof of nothing: one SW."""
    r = every_order([Capture("one.txt", lldp("SW", ("SITE-A", "Gi1/0/1", macs[0]))),
                     Capture("two.txt", lldp("SW", ("SITE-B", "Gi1/0/1", macs[1])))])
    assert "SW" in labels(r) and "SW-2" not in labels(r)


def test_cdp_and_lldp_of_one_hostname_always_merge():
    r = every_order([Capture("c.txt", cdp("SW", ("DIST-A", "Gi1/0/1", "Gi1/0/48"))),
                     Capture("l.txt", lldp("SW", ("DIST-B", "Gi1/0/1", "Gi1/0/48")))])
    assert "SW-2" not in labels(r)


def test_l2_bridge_between_cdp_and_lldp_is_drawn_as_a_chain():
    """Gi1/0/25: LLDP stops at a radio (MAC port id), CDP passes through it to DIST-A."""
    r = every_order([Capture("c.txt", cdp("SW", ("DIST-A", "Gi1/0/25", "Gi1/0/48"))),
                     Capture("l.txt", lldp("SW", ("Radio Link North", "Gi1/0/25", "0200.5e10.0001")))])
    ends = {(l["a"]["node"], l["a"].get("port"), l["b"]["node"], l["b"].get("port")) for l in r.spec["links"]}
    assert ends == {("sw", "Gi1/0/25", "radio-link-north", None), ("radio-link-north", None, "dist-a", "Gi1/0/48")}
    assert [n.kind for n in r.notes if n.kind == "l2-bridge"] == ["l2-bridge"]


@pytest.mark.parametrize("form", ["System Description: \n- not advertised\n",
                                  "System Description - not advertised\n",
                                  "System Description: \n\n", ""], ids=["colon-dash", "dash", "empty", "absent"])
def test_lldp_missing_description_is_empty_and_a_radio_site_is_a_tower(form):
    """However IOS says there is no description, the next field is never read as one, and a
    bridge sending a MAC as port id with no platform is drawn as a tower (references/import.md)."""
    text = lldp("SW", ("Site North", "Gi1/0/20", "0200.5e10.0011")).replace("System Description: \nTestOS\n", form)
    assert "TestOS" not in text
    assert import_neighbors.parse_lldp_detail(text)[0]["platform"] == ""
    nodes = {n["label"]: n["type"] for n in api.import_captures([Capture("sw.txt", text)]).spec["nodes"]}
    assert nodes["Site North"] == "tower"


# ---------------------------------------------------------------- fixture: one switch, four captures
RADIO = REPO / "tests" / "fixtures" / "captures" / "cisco" / "cdp-lldp-radio"
RADIO_SETS = [("cdp-brief",), ("cdp-detail",), ("lldp-brief",), ("lldp-detail",),
              ("cdp-brief", "lldp-brief"), ("cdp-detail", "lldp-detail"), ("cdp-brief", "lldp-detail"),
              ("cdp-detail", "lldp-brief"), ("cdp-brief", "cdp-detail", "lldp-brief", "lldp-detail")]


@pytest.mark.parametrize("stems", RADIO_SETS, ids=["+".join(s) for s in RADIO_SETS])
def test_cdp_lldp_radio_fixture(stems):
    """CORE-PA-SW1 captured by CDP and/or LLDP, brief and/or detail, in every order: one switch,
    vendor cisco (never palo-alto from "-PA-"), each neighbour once and in full, the radio on
    Gi1/0/25 between the switch and what CDP sees behind it."""
    r = every_order([Capture(f"{s}.txt", (RADIO / f"{s}.txt").read_text(encoding="utf-8")) for s in stems])
    has_cdp, has_lldp = any(s.startswith("cdp") for s in stems), any(s.startswith("lldp") for s in stems)
    want = {"CORE-PA-SW1", "WAN-RTR-1", "DC-NX-A", "DC-NX-B", "AP-FLOOR1", "ACC-SW-7", "ACC-SW-8",
            "Shared segment Gi1/0/16"}
    if has_cdp:
        want |= {"REMOTE-SW-1"}
    if has_lldp:
        want |= {"Radio Link North", "EDGE-RTR-2", "Site North", "Site North Hill", "Hill Relay",
                 "Shared segment Gi1/0/20"}
    assert labels(r) == sorted(want)
    nodes = {n["label"]: n for n in r.spec["nodes"]}
    assert nodes["CORE-PA-SW1"]["vendor"] == "cisco"
    if has_lldp:   # radio sites (B, MAC port id, no description, three IOS spellings of none)
        assert {n: nodes[n]["type"] for n in ("Site North", "Site North Hill", "Hill Relay")} == \
            dict.fromkeys(("Site North", "Site North Hill", "Hill Relay"), "tower")
        assert nodes["Radio Link North"]["type"] == "microwave"
    assert all(iconlib.node_vendor(n) != "palo-alto" for n in r.spec["nodes"])
    assert not [n for n in r.notes if n.kind == "duplicate-hostname" and "split" in n.text]

    ids = {n["label"]: n["id"] for n in r.spec["nodes"]}
    ends = {(l["a"]["node"], l["a"].get("port"), l["b"]["node"], l["b"].get("port")) for l in r.spec["links"]}
    core, radio, remote = ids["CORE-PA-SW1"], ids.get("Radio Link North"), ids.get("REMOTE-SW-1")
    if has_cdp and has_lldp:
        assert {(core, "Gi1/0/25", radio, None), (radio, None, remote, "Gi1/0/48")} <= ends
    elif has_cdp:
        assert (core, "Gi1/0/25", remote, "Gi1/0/48") in ends
    else:
        assert (core, "Gi1/0/25", radio, None) in ends

    label_of = {i: n for n, i in ids.items()}

    def members(port):
        seg = ids[f"Shared segment {port}"]
        return sorted(label_of[b] for a, _, b, _ in ends if a == seg)

    assert members("Gi1/0/16") == ["ACC-SW-7", "ACC-SW-8"]
    if has_lldp:
        assert members("Gi1/0/20") == ["EDGE-RTR-2", "Hill Relay", "Site North", "Site North Hill"]


@pytest.mark.parametrize("label,want", [("CORE-PA-SW1", None), ("PA-FW1", "palo-alto"), ("Site N9K-A", "cisco"),
                                        ("core-fg-1", None), ("FG-A", "fortinet"), ("dc arista leaf", "arista")])
def test_label_hints_start_a_word(label, want):
    assert iconlib.node_vendor({"id": "x", "type": "switch-l3", "label": label}) == want


def test_model_hints_still_match_inside_a_word():
    assert iconlib.node_vendor({"id": "x", "type": "switch-l2", "label": "SW1", "model": "cisco/WS-C3850"}) == "cisco"
