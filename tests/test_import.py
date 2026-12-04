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
from netcasso.engine import import_neighbors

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
    kinds = {"one-sided", "guessed-vendor", "port-conflict", "parallel", "shared-segment"}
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
