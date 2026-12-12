"""A live server on an ephemeral port, and raw HTTP over a socket.

Raw sockets, not http.client: the tests need requests a client library would fix up (no Host,
two Host headers, a body that never comes, an unknown method)."""
import contextlib
import json
import socket
import threading

from netcasso.server.app import make_server


@contextlib.contextmanager
def running(**kw):
    log = []
    srv = make_server(0, log=log.append, **kw)
    t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    t.start()
    try:
        srv.log_lines = log
        yield srv
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(5)


class Response:
    def __init__(self, raw: bytes):
        head, _, self.body = raw.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        self.status_line = lines[0]
        self.status = int(lines[0].split()[1])
        self.headers = {}
        for line in lines[1:]:
            k, _, v = line.partition(":")
            self.headers.setdefault(k.strip().lower(), []).append(v.strip())

    def header(self, name):
        values = self.headers.get(name.lower())
        return values[0] if values else None

    def json(self):
        return json.loads(self.body.decode("utf-8"))


def send(srv, data: bytes, *, then_close_write=False, timeout=5) -> Response:
    with socket.create_connection(("127.0.0.1", srv.port), timeout=timeout) as s:
        s.sendall(data)
        if then_close_write:
            s.shutdown(socket.SHUT_WR)
        chunks = []
        while True:
            try:
                b = s.recv(65536)
            except ConnectionResetError:
                break
            if not b:
                break
            chunks.append(b)
    return Response(b"".join(chunks))


DEFAULT = object()


def request(srv, method="GET", path="/", headers=None, body=None, *, host=DEFAULT, origin=None,
            token=None, version="HTTP/1.1", **kw) -> Response:
    """Build the request by hand. host=None leaves Host out; origin/token add those headers."""
    lines = [f"{method} {path} {version}"]
    if host is DEFAULT:
        host = f"127.0.0.1:{srv.port}"
    if host is not None:
        lines.append(f"Host: {host}")
    if origin is not None:
        lines.append(f"Origin: {origin}")
    if token is not None:
        lines.append(f"X-Netcasso-Token: {token}")
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode("utf-8")
    hdrs = dict(headers or {})
    if body is not None and "Content-Length" not in hdrs and "Transfer-Encoding" not in hdrs:
        hdrs["Content-Length"] = str(len(body))
    for k, v in hdrs.items():
        if v is not None:
            lines.append(f"{k}: {v}")
    lines.append("Connection: close")
    raw = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8")
    return send(srv, raw + (body or b""), **kw)


def api(srv, path, body, **kw) -> Response:
    """A well-formed API call: right Host, Origin and token."""
    return request(srv, "POST", path, body=body, origin=f"http://127.0.0.1:{srv.port}",
                   token=srv.token, headers={"Content-Type": "application/json"}, **kw)
