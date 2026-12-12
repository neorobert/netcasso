"""Request checks for the local server (Phase 3 section 4.4, ADR 0003, ADR 0013).

Pure functions and constants, no I/O. `app.py` runs `check_request` on every request before
routing, then `body_length` before reading any body. Messages are fixed strings: none of them
repeats anything from the request.
"""
from __future__ import annotations

import hmac
import re
import unicodedata
from importlib.resources import files

MAX_BODY = 25 * 1024 * 1024        # per request, checked before reading
MAX_FILE = 2 * 1024 * 1024         # per capture, CSV or YAML, checked after parsing (UTF-8 bytes)
TOKEN_HEADER = "X-Netcasso-Token"

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",           # small files; no stale page after an upgrade
}

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
}


class Refusal(Exception):
    """A request refused before it reaches a route: an HTTP status and a fixed reason."""

    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


def path_only(target: str) -> str:
    """The request target without its query string or fragment."""
    return target.split("?", 1)[0].split("#", 1)[0]


def is_api(target: str) -> bool:
    return path_only(target).startswith("/api/")


REPEATED = object()


def _one(headers, name):
    """The value of a header, None when absent, REPEATED when it appears more than once (a
    second Host, Origin or token is never legitimate, and is refused)."""
    values = headers.get_all(name) or []
    if len(values) > 1:
        return REPEATED
    return values[0] if values else None


def check_request(method: str, target: str, headers, port: int, token: str):
    """(status, reason) when the request must be refused, else None. Phase 3 4.4 order:
    Host, Origin, Sec-Fetch-Site, token (API only), method."""
    host = _one(headers, "Host")
    if host is None or host is REPEATED or host.strip().lower() not in (f"127.0.0.1:{port}",
                                                                        f"localhost:{port}"):
        return 421, "wrong Host"

    api = is_api(target)
    origin = _one(headers, "Origin")
    if origin is REPEATED:
        return 403, "wrong Origin"
    if origin is not None:
        if origin.strip().lower() not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
            return 403, "wrong Origin"
    elif api and method == "POST":
        return 403, "Origin required"

    site = _one(headers, "Sec-Fetch-Site")
    if site is REPEATED or (site is not None and site.strip().lower() not in ("same-origin", "none")):
        return 403, "cross-site request"

    if api:
        sent = _one(headers, TOKEN_HEADER)
        if sent is None or sent is REPEATED or not hmac.compare_digest(
                sent.strip().encode("utf-8", "surrogateescape"), token.encode("ascii")):
            return 401, "missing or wrong token"
        if method != "POST":
            return 405, "method not allowed"
    elif method != "GET":
        return 405, "method not allowed"
    return None


def body_length(headers) -> int:
    """The body size from Content-Length, or Refusal: chunked or missing 411, malformed 400,
    over MAX_BODY 413. Called before reading anything."""
    if headers.get_all("Transfer-Encoding"):
        raise Refusal(411, "Content-Length required; chunked bodies are refused")
    values = headers.get_all("Content-Length") or []
    if not values:
        raise Refusal(411, "Content-Length required")
    if len(values) > 1 or not re.fullmatch(r"[0-9]{1,12}", values[0].strip()):
        raise Refusal(400, "bad Content-Length")
    n = int(values[0].strip())
    if n > MAX_BODY:
        raise Refusal(413, "request is over 25 MB")
    return n


def load_static() -> dict:
    """{url path: (bytes, content type)} for the packaged static files, read once at start.
    `/` is index.html; every other file is `/<name>`. A URL is looked up here and never joined
    onto a filesystem path, so nothing outside this dict can be served."""
    table = {}
    for f in files("netcasso.server").joinpath("static").iterdir():
        ext = "." + f.name.rsplit(".", 1)[-1] if "." in f.name else ""
        if f.is_file() and ext in CONTENT_TYPES:
            table["/" + f.name] = (f.read_bytes(), CONTENT_TYPES[ext])
    if "/index.html" in table:
        table["/"] = table["/index.html"]
    return table


# ---------------------------------------------------------------- download file names
_RESERVED = re.compile(r"(con|prn|aux|nul|com[0-9]|lpt[0-9])")
SLUG_MAX = 80


def slug(title) -> str:
    """A file name stem from a diagram title (Phase 3 5.4): lower-case ASCII letters, digits
    and single dashes, at most 80 characters. Accents are dropped (é -> e). An empty result is
    "diagram"; a Windows device name (CON, COM1, ...) gets "-diagram" appended."""
    text = unicodedata.normalize("NFKD", str(title or ""))
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:SLUG_MAX].rstrip("-")
    if not s:
        return "diagram"
    if _RESERVED.fullmatch(s):
        s += "-diagram"
    return s
