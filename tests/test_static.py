"""The packaged page: what the CSP needs from it (no inline code), no outside URL (N-01), and
the allowlist serving exactly these files with the right types."""
import re
import socket
import time
from html.parser import HTMLParser
from pathlib import Path

import pytest

from netcasso.server import security as sec
from server_helpers import Response, request, running

STATIC = Path(sec.__file__).parent / "static"
FILES = sorted(p for p in STATIC.iterdir() if p.is_file())
NAMESPACES = ("http://www.w3.org/",)


class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.data = []
        self._in = None

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        self._in = tag

    def handle_endtag(self, tag):
        self._in = None

    def handle_data(self, data):
        if self._in in ("script", "style") and data.strip():
            self.data.append(self._in)


def test_allowlist_is_exactly_the_static_files():
    table = sec.load_static()
    assert set(table) == {"/"} | {"/" + p.name for p in FILES}
    assert table["/"] == table["/index.html"]
    for p in FILES:
        assert table["/" + p.name][0] == p.read_bytes()


def test_every_static_file_has_a_known_type():
    assert all(p.suffix in sec.CONTENT_TYPES for p in FILES)


def test_index_has_no_inline_code():
    page = Tags()
    page.feed((STATIC / "index.html").read_text(encoding="utf-8"))
    assert page.data == [], "inline <script> or <style> content"
    for tag, attrs in page.tags:
        assert tag != "style", "<style> element"
        if tag == "script":
            assert attrs.get("src", "").startswith("/"), "<script> without a local src"
        assert "style" not in attrs, f"style= on <{tag}>"
        assert not [a for a in attrs if a.lower().startswith("on")], f"event handler on <{tag}>"
        for k in ("href", "src"):
            assert not attrs.get(k, "").lower().startswith("javascript:"), f"{k} on <{tag}>"


def test_index_references_only_served_files():
    table = sec.load_static()
    page = Tags()
    page.feed((STATIC / "index.html").read_text(encoding="utf-8"))
    refs = [a.get("src") or a.get("href") for t, a in page.tags if t in ("script", "link")]
    for ref in refs:
        assert ref.startswith("data:") or ref in table, ref


@pytest.mark.parametrize("path", [p for p in FILES if p.suffix == ".js"], ids=lambda p: p.name)
def test_scripts_build_no_markup(path):
    """Text is set with textContent; nothing parses a string as HTML or code."""
    src = path.read_text(encoding="utf-8")
    for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(",
                "new Function", "setTimeout(\"", "setTimeout('"):
        assert bad not in src, bad
    for imp in re.findall(r"from\s+\"(\./[^\"]+)\"", src):
        assert (STATIC / imp[2:]).is_file(), imp


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_no_outside_url(path):
    """N-01: the page loads nothing from the network; namespaces aren't fetched."""
    text = path.read_text(encoding="utf-8")
    for url in re.findall(r"(?:https?:)?//[A-Za-z0-9.-]+\.[A-Za-z]{2,}[^\s\"')]*", text):
        assert url.startswith(NAMESPACES), url


def test_served_with_the_right_types():
    with running() as srv:
        for p in FILES:
            r = request(srv, "GET", "/" + p.name)
            assert r.status == 200
            assert r.header("Content-Type") == sec.CONTENT_TYPES[p.suffix]
            assert r.body == p.read_bytes()


def _browser_get(srv, path):
    """GET as a browser sends it (HTTP/1.1, keep-alive asked for): (seconds from the request
    to the last byte, response). The server answers HTTP/1.0 and closes, so EOF ends it."""
    with socket.create_connection(("127.0.0.1", srv.port), timeout=5) as s:
        t = time.perf_counter()
        s.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{srv.port}\r\n"
                  "Connection: keep-alive\r\nSec-Fetch-Site: same-origin\r\n\r\n".encode())
        chunks = []
        while b := s.recv(65536):
            chunks.append(b)
        return time.perf_counter() - t, Response(b"".join(chunks))


@pytest.mark.parametrize("path", ["/"] + ["/" + p.name for p in FILES])
def test_every_static_file_is_served_in_under_100ms(path):
    """The m4 hand test logged ~900 ms per file and never got /api.js. Each file, on its own
    fresh loopback connection, must come back whole in under 100 ms (best of three, so a busy
    CI runner's scheduler can't fail it)."""
    with running() as srv:
        times = []
        for _ in range(3):
            took, r = _browser_get(srv, path)
            assert r.status == 200, path
            assert int(r.header("Content-Length")) == len(r.body)
            times.append(took)
    assert min(times) < 0.1, f"{path}: {[round(t * 1000) for t in times]} ms"


def test_api_js_is_a_static_file_not_an_api_route():
    assert not sec.is_api("/api.js") and sec.is_api("/api/import")
    with running() as srv:
        r = request(srv, "GET", "/api.js")
    assert r.status == 200 and r.header("Content-Type") == sec.CONTENT_TYPES[".js"]
