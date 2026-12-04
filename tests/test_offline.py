"""N-01 (b): with every non-loopback connection and name lookup refused (and recorded), the
CLI and the server do their whole job. (a) `unshare -rn` stays a manual check; (c) is the CSP,
tested in test_server_security.py."""
import socket

import pytest

from netcasso import cli
from netcasso.resources import DATA
from server_helpers import api, request, running

LOOPBACK = {"127.0.0.1", "::1", "localhost"}
CDP = sorted((DATA / "examples" / "import" / "cisco-cdp").glob("*.txt"))
SPEC = DATA / "examples" / "fw-ha-failover.yaml"


@pytest.fixture
def attempts(monkeypatch):
    seen = []

    def host_of(address):
        return address[0] if isinstance(address, tuple) else address

    def guard(host):
        if host not in LOOPBACK:
            seen.append(host)
            raise OSError("network access blocked by test_offline")

    real_connect, real_connect_ex = socket.socket.connect, socket.socket.connect_ex
    real_create, real_getaddrinfo = socket.create_connection, socket.getaddrinfo

    def connect(self, address):
        guard(host_of(address))
        return real_connect(self, address)

    def connect_ex(self, address):
        guard(host_of(address))
        return real_connect_ex(self, address)

    def create_connection(address, *a, **k):
        guard(host_of(address))
        return real_create(address, *a, **k)

    def getaddrinfo(host, *a, **k):
        if host is not None:
            guard(host)
        return real_getaddrinfo(host, *a, **k)

    def lookup(name, *a, **k):
        guard(name)
        raise OSError("name lookups blocked by test_offline")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "create_connection", create_connection)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    for name in ("gethostbyname", "gethostbyname_ex", "gethostbyaddr", "getnameinfo"):
        monkeypatch.setattr(socket, name, lookup)
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: pytest.fail("browser opened"))
    return seen


def test_the_guard_works(attempts):
    with pytest.raises(OSError):
        socket.create_connection(("192.0.2.1", 80), timeout=1)
    assert attempts == ["192.0.2.1"]


def test_cli_makes_no_outbound_request(attempts, tmp_path, capsys):
    out = tmp_path / "campus.yaml"
    assert cli.main(["import", *map(str, CDP), "-o", str(out)]) == 0
    assert cli.main(["validate", str(SPEC), str(out)]) == 0
    for fmt in ("svg", "anim", "drawio"):
        assert cli.main(["render", str(SPEC), "--format", fmt, "-o", str(tmp_path / f"x.{fmt}")]) == 0
    assert cli.main(["render", str(out), "--format", "svg", "-o", str(tmp_path / "c.svg")]) == 0
    assert attempts == []


def test_server_makes_no_outbound_request(attempts):
    with running() as srv:
        assert request(srv).status == 200
        caps = [{"name": f"slot {i}", "text": p.read_text(encoding="utf-8")} for i, p in enumerate(CDP, 1)]
        r = api(srv, "/api/import", {"captures": caps})
        assert r.status == 200
        text = r.json()["yaml"]
        assert api(srv, "/api/preview", {"seq": 1, "yaml": text}).json()["ok"] is True
        assert api(srv, "/api/render", {"yaml": text, "format": "svg"}).status == 200
    assert attempts == []
