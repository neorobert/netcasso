"""Every check of Phase 3 4.4 (condition 1), against a real server on an ephemeral port."""
import inspect
import json
import re
import socket
import time

import pytest

from netcasso.server import security as sec
from netcasso.server import app
from netcasso.server.app import make_server
from server_helpers import api, request, running, send


@pytest.fixture(scope="module")
def srv():
    with running() as s:
        yield s


def ok_import(srv):
    return {"captures": [{"name": "slot 1", "text": "hostname SW1\n"}]}


# ---------------------------------------------------------------- Host (421)
@pytest.mark.parametrize("host", [
    "evil.example", "127.0.0.1", "localhost", "127.0.0.1:1", "127.0.0.1.evil.example:{port}",
    "evil.example:{port}", "[::1]:{port}", "0.0.0.0:{port}", "127.0.0.1:{port}.evil", "",
])
def test_foreign_host_is_421(srv, host):
    assert request(srv, host=host.format(port=srv.port)).status == 421


def test_missing_host_is_421(srv):
    assert request(srv, host=None, version="HTTP/1.0").status == 421


def test_two_hosts_is_421(srv):
    assert request(srv, headers={"Host": f"localhost:{srv.port}"}).status == 421


@pytest.mark.parametrize("host", ["127.0.0.1:{port}", "localhost:{port}", "LOCALHOST:{port}"])
def test_own_host_is_accepted(srv, host):
    assert request(srv, host=host.format(port=srv.port)).status == 200


# ---------------------------------------------------------------- Origin (403)
@pytest.mark.parametrize("origin", ["http://evil.example", "null", "https://127.0.0.1:{port}",
                                    "http://127.0.0.1:1", "http://127.0.0.1:{port}.evil.example"])
def test_foreign_origin_is_403(srv, origin):
    origin = origin.format(port=srv.port)
    assert request(srv, origin=origin).status == 403
    r = request(srv, "POST", "/api/import", body=ok_import(srv), origin=origin, token=srv.token)
    assert r.status == 403


def test_api_post_without_origin_is_403(srv):
    r = request(srv, "POST", "/api/import", body=ok_import(srv), token=srv.token)
    assert r.status == 403


@pytest.mark.parametrize("origin", ["http://127.0.0.1:{port}", "http://localhost:{port}"])
def test_own_origin_is_accepted(srv, origin):
    r = request(srv, "POST", "/api/import", body=ok_import(srv), origin=origin.format(port=srv.port),
                token=srv.token)
    assert r.status == 200


# ---------------------------------------------------------------- Sec-Fetch-Site (403)
@pytest.mark.parametrize("site,status", [("cross-site", 403), ("same-site", 403),
                                         ("same-origin", 200), ("none", 200)])
def test_sec_fetch_site(srv, site, status):
    assert request(srv, headers={"Sec-Fetch-Site": site}).status == status
    r = api(srv, "/api/import", ok_import(srv)) if status == 200 else request(
        srv, "POST", "/api/import", body=ok_import(srv), origin=f"http://127.0.0.1:{srv.port}",
        token=srv.token, headers={"Sec-Fetch-Site": site})
    assert r.status == status


# ---------------------------------------------------------------- token (401)
@pytest.mark.parametrize("token", [None, "wrong", "x" * 43, "y" * 200, "é" * 43, ""])
def test_bad_token_is_401(srv, token):
    r = request(srv, "POST", "/api/import", body=ok_import(srv),
                origin=f"http://127.0.0.1:{srv.port}", token=token)
    assert r.status == 401
    assert r.json() == {"error": "missing or wrong token"}


def test_two_tokens_is_401(srv):
    r = request(srv, "POST", "/api/import", body=ok_import(srv), origin=f"http://127.0.0.1:{srv.port}",
                token=srv.token, headers={"X-Netcasso-Token": srv.token})
    assert r.status == 401


def test_token_is_43_url_safe_characters(srv):
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", srv.token)
    assert srv.url == f"http://127.0.0.1:{srv.port}/#k={srv.token}"


# ---------------------------------------------------------------- method (405, 501)
@pytest.mark.parametrize("method", ["PUT", "DELETE", "PATCH", "OPTIONS", "HEAD", "TRACE"])
def test_other_methods_are_405(srv, method):
    assert request(srv, method, "/").status == 405
    assert request(srv, method, "/api/import", origin=f"http://127.0.0.1:{srv.port}",
                   token=srv.token).status == 405


def test_get_on_api_needs_the_token_then_is_405(srv):
    assert request(srv, "GET", "/api/import").status == 401
    assert request(srv, "GET", "/api/import", token=srv.token).status == 405


def test_post_on_a_static_path_is_405(srv):
    assert request(srv, "POST", "/", body=b"{}").status == 405


def test_unknown_method_is_501_without_echo(srv):
    r = request(srv, "FOOBAR", "/<script>x</script>")
    assert r.status == 501
    assert r.header("Content-Security-Policy") == sec.CSP
    assert b"FOOBAR" not in r.body and b"script" not in r.body


def test_bad_request_line_is_not_echoed(srv):
    r = send(srv, b"GET /<script>marker</script> HTTP/7.0\r\n\r\n")
    assert r.status in (400, 505)
    assert b"marker" not in r.body and b"script" not in r.body
    assert r.header("X-Content-Type-Options") == "nosniff"


# ---------------------------------------------------------------- body (413, 411, 400)
def test_over_25_mb_is_refused_before_the_body_is_sent(srv):
    head = (f"POST /api/import HTTP/1.1\r\nHost: 127.0.0.1:{srv.port}\r\n"
            f"Origin: http://127.0.0.1:{srv.port}\r\nX-Netcasso-Token: {srv.token}\r\n"
            f"Content-Length: {25 * 1024 * 1024 + 1}\r\n\r\n").encode()
    t0 = time.monotonic()
    r = send(srv, head, timeout=5)               # no body at all: the answer can't wait for it
    assert r.status == 413
    assert time.monotonic() - t0 < 4


@pytest.mark.parametrize("headers,status", [
    ({}, 411),
    ({"Transfer-Encoding": "chunked"}, 411),
    ({"Content-Length": "abc"}, 400),
    ({"Content-Length": "-1"}, 400),
    ({"Content-Length": "1e3"}, 400),
])
def test_bad_content_length(srv, headers, status):
    r = request(srv, "POST", "/api/import", headers=headers, origin=f"http://127.0.0.1:{srv.port}",
                token=srv.token)
    assert r.status == status


def test_two_content_lengths_is_400(srv):
    body = json.dumps(ok_import(srv)).encode()
    r = request(srv, "POST", "/api/import", body=body, origin=f"http://127.0.0.1:{srv.port}",
                token=srv.token, headers={"Content-Length": str(len(body)), "Content-length": "5"})
    assert r.status == 400


def test_short_body_is_400(srv):
    r = request(srv, "POST", "/api/import", body=b'{"captures"', origin=f"http://127.0.0.1:{srv.port}",
                token=srv.token, headers={"Content-Length": "100"}, then_close_write=True)
    assert r.status == 400


@pytest.mark.parametrize("body", [b"not json", b"\xff\xfe", b"[1, 2]", b"[" * 100000])
def test_bad_json_is_400(srv, body):
    assert api(srv, "/api/import", body).status == 400


def test_capture_over_2_mb_names_the_slot_only(srv):
    big = "MARKER-" + "x" * (2 * 1024 * 1024)
    r = api(srv, "/api/import", {"captures": [{"name": "a", "text": "hostname SW1\n"},
                                              {"name": "b", "text": big}]})
    assert r.status == 413
    assert r.json() == {"error": "slot 2 is over 2 MB"}


def test_yaml_over_2_mb_is_413(srv):
    r = api(srv, "/api/preview", {"seq": 1, "yaml": "#" * (2 * 1024 * 1024 + 1)})
    assert (r.status, r.json()) == (413, {"error": "the YAML is over 2 MB"})


# ---------------------------------------------------------------- every API route
VALID = {"/api/import": {"captures": [{"name": "slot 1", "text": "hostname SW1\n"}]},
         "/api/preview": {"seq": 1, "yaml": "netcasso: 1\n"},
         "/api/render": {"yaml": "netcasso: 1\nmeta: {title: x}\nnodes: [{id: R1, type: router, label: R1}]\n",
                         "format": "svg"},
         "/api/examples": {}}


def test_every_route_is_listed_here():
    assert set(VALID) == set(app.ROUTES)


@pytest.mark.parametrize("route", sorted(VALID))
def test_every_route_gets_every_check(srv, route):
    own = f"http://127.0.0.1:{srv.port}"
    body = VALID[route]
    assert request(srv, "POST", route, body=body, origin=own).status == 401
    assert request(srv, "POST", route, body=body, origin=own, token="wrong").status == 401
    assert request(srv, "POST", route, body=body, origin="http://evil.example", token=srv.token).status == 403
    assert request(srv, "POST", route, body=body, token=srv.token).status == 403
    assert request(srv, "POST", route, body=body, origin=own, token=srv.token,
                   host="evil.example").status == 421
    assert request(srv, "GET", route, token=srv.token).status == 405
    assert request(srv, "POST", route, origin=own, token=srv.token).status == 411
    assert api(srv, route, b"not json").status == 400
    assert api(srv, route, {**body, "unknown-key": 1}).status == 400
    head = (f"POST {route} HTTP/1.1\r\nHost: 127.0.0.1:{srv.port}\r\nOrigin: {own}\r\n"
            f"X-Netcasso-Token: {srv.token}\r\nContent-Length: {25 * 1024 * 1024 + 1}\r\n\r\n").encode()
    assert send(srv, head, timeout=5).status == 413
    r = api(srv, route, body)
    assert r.status == 200 and r.header("Cache-Control") == "no-store"


# ---------------------------------------------------------------- static allowlist (404)
@pytest.mark.parametrize("path", [
    "/../pyproject.toml", "/%2e%2e/", "/%2e%2e/pyproject.toml", "/static/", "/static/index.html",
    "/app.js/..", "//etc/passwd", "/..\\..\\pyproject.toml", "/\\index.html", "/server/app.py",
    "/security.py", "/index.html/", "/INDEX.HTML", "http://evil.example/",
])
def test_paths_outside_the_allowlist_are_404(srv, path):
    r = request(srv, "GET", path)
    assert r.status == 404, path


def test_unknown_api_route_is_404(srv):
    assert api(srv, "/api/nope", {}).status == 404


@pytest.mark.parametrize("path", ["/", "/index.html", "/?x=1", "/#frag"])
def test_index_is_served(srv, path):
    r = request(srv, "GET", path)
    assert r.status == 200
    assert r.header("Content-Type") == "text/html; charset=utf-8"
    assert r.body.startswith(b"<!DOCTYPE html>")


# ---------------------------------------------------------------- binding
def test_listens_on_loopback_only(srv):
    assert srv.socket.getsockname()[0] == "127.0.0.1"
    assert srv.socket.family == socket.AF_INET


def test_make_server_has_no_host_parameter():
    params = inspect.signature(make_server).parameters
    assert list(params) == ["port", "token", "log"]


def test_port_taken_raises():
    with running() as s:
        with pytest.raises(OSError):
            make_server(s.port)


# ---------------------------------------------------------------- headers on every response
def _all_kinds(srv):
    return {
        "200 static": request(srv),
        "200 api": api(srv, "/api/import", ok_import(srv)),
        "400": api(srv, "/api/import", b"nope"),
        "401": request(srv, "POST", "/api/import", body=b"{}", origin=f"http://127.0.0.1:{srv.port}"),
        "403": request(srv, origin="http://evil.example"),
        "404": request(srv, "GET", "/nope"),
        "405": request(srv, "PUT", "/"),
        "411": request(srv, "POST", "/api/import", origin=f"http://127.0.0.1:{srv.port}", token=srv.token),
        "413": api(srv, "/api/preview", {"seq": 1, "yaml": "#" * (2 * 1024 * 1024 + 1)}),
        "421": request(srv, host="evil.example"),
        "501": request(srv, "FOO", "/"),
    }


def test_security_headers_on_every_response(srv):
    for kind, r in _all_kinds(srv).items():
        assert r.header("Content-Security-Policy") == sec.CSP, kind
        assert r.header("X-Content-Type-Options") == "nosniff", kind
        assert r.header("Referrer-Policy") == "no-referrer", kind
        assert r.header("Cache-Control") == "no-store", kind
        assert r.header("Server") == "netcasso", kind
        assert not [h for h in r.headers if h.startswith("access-control-")], kind
        assert str(r.status) == kind.split()[0], kind


# ---------------------------------------------------------------- access log (N-03)
def test_log_has_one_line_per_request_and_no_secrets():
    with running() as s:
        request(s, "GET", "/?k=SECRET-QUERY")
        api(s, "/api/import", {"captures": [{"name": "SECRET-NAME", "text": "SECRET-BODY"}]})
        api(s, "/api/preview", {"seq": 1, "yaml": "netcasso: SECRET-PREVIEW"})
        api(s, "/api/render", {"yaml": "netcasso: SECRET-RENDER", "format": "drawio"})
        api(s, "/api/examples", {"id": "SECRET-EXAMPLE"})
        api(s, "/api/import", b"SECRET-BADJSON")
        request(s, "POST", "/api/import", body=b"SECRET-NOTOKEN", origin=f"http://127.0.0.1:{s.port}")
        request(s, "FOO", "/x?k=SECRET-FOO")
        send(s, b"GET /\x01SECRET\x7f HTTP/7.0\r\n\r\n")
        lines = list(s.log_lines)
    assert len(lines) == 9
    for line in lines:
        assert re.fullmatch(r"[A-Z]+ \S+ \d{3} \d+ms", line), line
        assert "SECRET" not in line.replace("\\x01SECRET\\x7f", ""), line
    assert lines[0].startswith("GET / 200 ")
    assert lines[7].startswith("FOO /x 501 ")


def test_log_time_starts_at_the_request_not_at_the_connection():
    """Browsers open spare connections and send on them later: that idle time is not the
    server's (the m4 hand test logged ~900 ms for files served in a few)."""
    with running() as s:
        with socket.create_connection(("127.0.0.1", s.port), timeout=5) as c:
            time.sleep(0.5)
            c.sendall(f"GET /app.js HTTP/1.1\r\nHost: 127.0.0.1:{s.port}\r\n\r\n".encode())
            while c.recv(65536):
                pass
        lines = list(s.log_lines)
    assert len(lines) == 1 and lines[0].startswith("GET /app.js 200 "), lines
    assert int(lines[0].split()[-1][:-2]) < 400, lines


def test_error_responses_never_quote_the_request(srv):
    marker = "SECRET-7f3a"
    responses = [
        api(srv, "/api/import", {"captures": [{"name": "a", "text": 1}], "x": marker}),
        api(srv, "/api/import", {"captures": [{"name": marker * 50, "text": "t"}]}),
        api(srv, "/api/import", {"captures": [], "options": {marker: True}}),
        api(srv, "/api/render", {"yaml": f"meta: [{marker}", "format": "svg"}),
        api(srv, "/api/render", {"yaml": "netcasso: 1", "format": marker}),
        api(srv, "/api/preview", {"seq": marker, "yaml": ""}),
        api(srv, "/api/render", {"yaml": f"netcasso: 1\nmeta: {{title: {marker}}}\nnodes: {marker}\n",
                                 "format": "anim"}),
        api(srv, "/api/render", {"yaml": f"netcasso: 1\nmeta: {{title: x}}\nnodes: [{{id: {marker}, "
                                         f"type: router, label: x}}]\n", "format": "anim"}),
        api(srv, "/api/render", {"yaml": f"netcasso: 1\nmeta: {{title: x}}\nnodes: [{{id: {marker}, "
                                         f"type: {marker}, label: x}}]\n", "format": "drawio"}),
        api(srv, "/api/examples", {"id": marker}),
        api(srv, "/api/examples", {"id": f"../{marker}"}),
    ]
    for r in responses:
        assert r.status == 400
        assert marker.encode() not in r.body


# ---------------------------------------------------------------- unit level
class Headers(dict):
    def get_all(self, name):
        v = self.get(name)
        return None if v is None else (v if isinstance(v, list) else [v])


def test_check_request_order():
    """Host is checked before Origin, Origin before the token, the token before the method."""
    h = Headers({"Origin": "http://evil.example"})
    assert sec.check_request("GET", "/", h, 8000, "t")[0] == 421
    h["Host"] = "127.0.0.1:8000"
    assert sec.check_request("PUT", "/api/x", h, 8000, "t")[0] == 403
    del h["Origin"]
    assert sec.check_request("PUT", "/api/x", h, 8000, "t")[0] == 401
    h["X-Netcasso-Token"] = "t"
    assert sec.check_request("PUT", "/api/x", h, 8000, "t")[0] == 405
    assert sec.check_request("POST", "/api/x", Headers(h, Origin="http://localhost:8000"), 8000, "t") is None
