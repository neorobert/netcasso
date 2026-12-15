"""The local server: stdlib ThreadingHTTPServer on 127.0.0.1 (Phase 3 section 4, ADR 0001, 0003).

Every request goes through `Handler._handle`: the checks in `security.check_request` first,
then a static file from the packaged allowlist (GET) or an API route (POST, JSON in and out).
Nothing is written to disk and nothing is kept between requests.

Errors never echo the request: the stdlib's error page, which quotes the request line, is
replaced by a fixed body. Tracebacks go nowhere. The access log is one line per request through
the `log` callable (`METHOD /path STATUS 12ms`, no query string, no body, no headers, no error
text); the library never prints, `cli.py` passes a function that writes to stderr.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import socketserver
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import yaml

from .. import api, resources
from . import security as sec

IMPORT_OPTIONS = {"anonymize": bool, "keep_domain": bool, "endpoints": bool, "title": str}
NAME_MAX = 200


class BadRequest(Exception):
    """A request the API understood but refuses: status and a message that quotes no input."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status
        self.message = message


def _keys(obj, allowed, what):
    if not isinstance(obj, dict):
        raise BadRequest(f"{what} must be a JSON object")
    if set(obj) - set(allowed):
        raise BadRequest(f"{what}: unknown key")


def _text(value, what, *, size_name=None):
    """A string field, refused if it isn't one or (for files) if it is over 2 MB in UTF-8."""
    if not isinstance(value, str):
        raise BadRequest(f"{what} must be a string")
    if size_name and len(value.encode("utf-8", "surrogatepass")) > sec.MAX_FILE:
        raise BadRequest(f"{size_name} is over 2 MB", 413)
    return value


def _issues(issues):
    return [{"message": i.message, "path": i.path, "line": i.line} for i in issues]


def _spec_error(e: api.NetcassoError):
    issues = getattr(e, "issues", ())
    return _issues(issues) if issues else [{"message": str(e), "path": None, "line": None}]


# ---------------------------------------------------------------- routes
def route_import(body, srv=None):
    """{captures: [{name, text}], csv?, options?} -> {yaml?, notes, rejected, summary}"""
    _keys(body, {"captures", "csv", "options"}, "body")
    slots = body.get("captures", [])
    if not isinstance(slots, list):
        raise BadRequest("captures must be a list")
    captures = []
    for i, c in enumerate(slots, 1):
        _keys(c, {"name", "text"}, f"slot {i}")
        text = _text(c.get("text"), f"slot {i} text", size_name=f"slot {i}")
        name = _text(c.get("name", f"slot {i}"), f"slot {i} name") or f"slot {i}"
        if len(name) > NAME_MAX:
            raise BadRequest(f"slot {i} name is over {NAME_MAX} characters")
        captures.append(api.Capture(name, text))
    csv = body.get("csv")
    if csv is not None:
        csv = _text(csv, "csv", size_name="the CSV")
    options = body.get("options")
    options = {} if options is None else options
    _keys(options, IMPORT_OPTIONS, "options")
    for k, v in options.items():
        if not isinstance(v, IMPORT_OPTIONS[k]):
            raise BadRequest(f"options.{k} must be a {IMPORT_OPTIONS[k].__name__}")
    try:
        r = api.import_captures(captures, csv_text=csv or None, **options)
    except api.CaptureImportError as e:
        raise BadRequest(str(e)) from None
    out = {
        "notes": [{"kind": n.kind, "device": n.device, "port": n.port, "text": n.text} for n in r.notes],
        "rejected": [{"name": j.name, "reason": j.reason, "hint": j.hint} for j in r.rejected],
        "summary": r.summary,
    }
    if r.spec is not None:
        out["yaml"] = yaml.safe_dump(r.spec, sort_keys=False, allow_unicode=True)
    return out


# The renderer's layout warnings name labels ("label overlap: R1 / SW1"): the page gets a count
# per kind instead, so no warning repeats the spec (O-P4-6).
RENDER_WARNINGS = {"label overlap": "labels overlap in {n} place(s)",
                   "label over icon": "a label covers an icon in {n} place(s)"}


def _render_warnings(warnings):
    counts = {}
    for w in warnings:
        kind = w.split(":", 1)[0]
        kind = kind if kind in RENDER_WARNINGS else None
        counts[kind] = counts.get(kind, 0) + 1
    out = [RENDER_WARNINGS[k].format(n=n) for k, n in counts.items() if k]
    if None in counts:
        out.append(f"the renderer reported {counts[None]} other warning(s)")
    return [{"message": m, "path": None, "line": None} for m in out]


def _stem(spec):
    return sec.slug((spec.get("meta") or {}).get("title") if isinstance(spec.get("meta"), dict) else None)


def route_preview(body, srv=None):
    """{seq, yaml} -> {seq, ok, svg?, errors, warnings, info, can_animate, stem, ms}. An invalid spec
    is a normal answer (ok: false), not an HTTP error: the page keeps the last good preview.
    Errors, warnings and info lines are {message, path, line}. `ms` is the server's time for this preview
    (the page turns live preview off above about 2 s); `stem` names downloads."""
    _keys(body, {"seq", "yaml"}, "body")
    seq = body.get("seq")
    if type(seq) is not int or not 0 <= seq < 2 ** 53:
        raise BadRequest("seq must be a non-negative integer")
    text = _text(body.get("yaml"), "yaml", size_name="the YAML")
    t0 = time.perf_counter()
    out = {"seq": seq, "ok": False, "errors": [], "warnings": [], "info": [], "can_animate": False,
           "stem": "diagram"}
    spec, v = api.check_text(text)
    out["warnings"] = _issues(v.warnings)
    out["info"] = _issues(v.info)
    if spec is not None:
        out["stem"] = _stem(spec)
    if v.ok:
        try:
            r = api.render_svg(spec)
        except api.NetcassoError as e:
            out["errors"] = _spec_error(e)
        else:
            out.update(ok=True, svg=r.svg, can_animate=api.can_animate(spec))
            out["warnings"] += _render_warnings(r.warnings)
    else:
        out["errors"] = _issues(v.errors)
    out["ms"] = round((time.perf_counter() - t0) * 1000)
    return out


FORMATS = {"svg": ".svg", "anim": ".anim.svg", "drawio": ".drawio"}
LATER = {"raster-svg"}                            # m9


def route_render(body, srv=None):
    """{yaml, format: svg|anim|drawio} -> {content, filename}."""
    _keys(body, {"yaml", "format"}, "body")
    fmt = body.get("format")
    if fmt in LATER:
        raise BadRequest("format not available yet")
    if fmt not in FORMATS:
        raise BadRequest("unknown format")
    text = _text(body.get("yaml"), "yaml", size_name="the YAML")
    try:
        spec = api.load_spec(text)
        if fmt == "anim" and api.validate(spec).ok and not api.can_animate(spec):
            raise BadRequest("nothing to animate: the spec has no flows and no scene changes")
        if fmt == "svg":
            content = api.render_svg(spec).svg
        elif fmt == "anim":
            content = api.render_anim(spec).svg
        else:
            content = api.render_drawio(spec).xml
    except api.NetcassoError as e:
        issues = getattr(e, "issues", ())
        raise BadRequest(f"cannot render: {issues[0] if issues else e}") from None
    return {"content": content, "filename": _stem(spec) + FORMATS[fmt]}


def route_examples(body, srv):
    """{} -> {examples: [{id, title}]}; {id} -> {id, yaml}. `srv.examples` is the table built at
    start: an id is a key in it, never part of a path."""
    _keys(body, {"id"}, "body")
    examples = srv.examples
    if "id" not in body:
        return {"examples": [{"id": k, "title": t} for k, (t, _) in examples.items()]}
    ex = body["id"]
    if not isinstance(ex, str) or ex not in examples:
        raise BadRequest("unknown example")
    return {"id": ex, "yaml": examples[ex][1]}


def load_examples() -> dict:
    """{id: (title, text)} for the gallery, read once at start."""
    table = {}
    for ex, text in resources.examples().items():
        title = (api.load_spec(text).get("meta") or {}).get("title") or ex
        table[ex] = (str(title), text)
    return table


ROUTES = {"/api/import": ("import", route_import), "/api/preview": ("preview", route_preview),
          "/api/render": ("render", route_render), "/api/examples": ("examples", route_examples)}


# ---------------------------------------------------------------- HTTP
def _printable(s: str) -> str:
    return "".join(c if c.isprintable() and not c.isspace() else f"\\x{ord(c):02x}" for c in s)


class Handler(BaseHTTPRequestHandler):
    server_version = "netcasso"
    # The stdlib assumes HTTP/0.9 until the request line parses, and then answers a bad one
    # with a bare body: no status line and no security headers. Nobody speaks 0.9.
    default_request_version = "HTTP/1.0"
    timeout = 30                        # a half-sent request can't hold a thread forever
    # Headers and body leave in one write, flushed when the response is done: with the
    # stdlib's unbuffered writer they went as separate small writes, and Nagle could hold the
    # second one back until the client acknowledged the first.
    wbufsize = 64 * 1024
    disable_nagle_algorithm = True

    def version_string(self):            # no Python version in the Server header
        return "netcasso"

    # The stdlib writes the request line (query string included) to stderr: never.
    def log_message(self, format, *args):
        pass

    def log_request(self, code="-", size="-"):
        pass

    def log_error(self, format, *args):
        pass

    # The log times the server's work, from the request line to the response: not the time
    # a connection sat open before its request came (browsers open spare connections early).
    def handle_one_request(self):
        self._status = None
        self._t0 = None
        try:
            super().handle_one_request()
        finally:
            if self._status is not None:
                self.server.log(self._log_line(self._t0 or time.perf_counter()))

    def parse_request(self):             # called as soon as the request line is in
        self._t0 = time.perf_counter()
        return super().parse_request()

    def _log_line(self, t0):
        cmd = self.command if self.command and re.fullmatch(r"[A-Z]{1,16}", self.command) else "INVALID"
        path = _printable(sec.path_only(getattr(self, "path", "") or ""))[:200] or "-"
        return f"{cmd} {path} {self._status} {round((time.perf_counter() - t0) * 1000)}ms"

    def send_response(self, code, message=None):
        self._status = code
        super().send_response(code, message)

    def end_headers(self):               # on every response, send_error's included
        for k, v in sec.SECURITY_HEADERS.items():
            self.send_header(k, v)
        super().end_headers()

    def send_error(self, code, message=None, explain=None):
        """The stdlib's error page quotes parts of the request line: send the phrase only."""
        self.close_connection = True
        self._json(code, {"error": HTTPStatus(code).phrase.lower()})

    def _reply(self, code, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD" and code >= 200 and code not in (204, 304):
            self.wfile.write(body)

    def _json(self, code, obj):
        self._reply(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8")

    def _error(self, code, reason):
        self.close_connection = True
        self._json(code, {"error": reason})

    def _handle(self):
        try:
            self._dispatch()
        except Exception:                # the message could quote input: never shown
            if self._status is None:
                try:
                    self._error(500, "internal error in server")
                except OSError:
                    pass

    def _dispatch(self):
        srv = self.server
        refused = sec.check_request(self.command, self.path, self.headers, srv.port, srv.token)
        if refused:
            return self._error(*refused)
        where = sec.path_only(self.path)
        if self.command == "GET":
            f = srv.static.get(where)
            return self._reply(200, *f) if f else self._error(404, "not found")
        if where not in ROUTES:
            return self._error(404, "not found")
        stage, route = ROUTES[where]
        try:
            n = sec.body_length(self.headers)      # before reading anything
        except sec.Refusal as r:
            return self._error(r.status, r.reason)
        raw = self.rfile.read(n)
        if len(raw) != n:
            return self._error(400, "body shorter than Content-Length")
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            return self._error(400, "body is not JSON")
        try:
            with srv.lock:                         # the engine is not thread-safe (E2, E3)
                result = route(body, srv)
        except BadRequest as e:
            return self._error(e.status, e.message)
        except Exception:
            return self._error(500, f"internal error in {stage}")
        self._json(200, result)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = _handle
    do_TRACE = do_CONNECT = _handle


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Windows' SO_REUSEADDR lets a second process bind a port that is in use: off there.
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        # HTTPServer.server_bind calls socket.getfqdn(), a reverse DNS lookup: skip it.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

    def handle_error(self, request, client_address):
        pass                             # the default prints a traceback (N-03)


def make_server(port: int = 0, *, token: str | None = None, log=None) -> Server:
    """A server bound to 127.0.0.1 (there is no host parameter), not yet serving. Port 0 lets
    the OS pick a free one. Raises OSError when the port is taken. `.url` carries the token in
    the fragment (ADR 0013); call `serve_forever()` to start and `shutdown()` to stop."""
    srv = Server(("127.0.0.1", port), Handler)
    srv.port = srv.server_address[1]
    srv.token = token or secrets.token_urlsafe(32)
    srv.log = log or (lambda line: None)
    srv.lock = threading.Lock()
    srv.static = sec.load_static()
    srv.examples = load_examples()
    srv.url = f"http://127.0.0.1:{srv.port}/#k={srv.token}"
    return srv
