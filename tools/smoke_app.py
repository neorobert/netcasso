#!/usr/bin/env python3
"""Smoke-test an installed Netcasso app: the Windows manual test minus the browser (stdlib only).

  python tools/smoke_app.py <netcasso executable> <folder of captures>

Starts `netcasso --no-browser`, reads the printed URL and token, loads the page, checks that
the API refuses a call without the token, imports the captures (the packaged cisco-cdp ones:
7 devices, 8 links), previews and renders the SVG, then stops the app. Exit 0 or 1.
"""
import http.client
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

URL = re.compile(r"Netcasso running at http://127\.0\.0\.1:(\d+)/#k=([A-Za-z0-9_-]{43})")


class Fail(Exception):
    pass


def check(cond, what):
    if not cond:
        raise Fail(what)
    print(f"  ok  {what}")


def call(port, method, path, body=None, token=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
    headers = {"Origin": f"http://127.0.0.1:{port}"}
    if token:
        headers["X-Netcasso-Token"] = token
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=headers)
    r = conn.getresponse()
    payload = r.read()
    conn.close()
    return r.status, payload


def smoke(exe, folder):
    if os.name == "nt" and not Path(exe).suffix and Path(exe + ".exe").is_file():
        exe += ".exe"                    # pipx's launcher; don't rely on Windows adding it
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    t0 = time.monotonic()
    p = subprocess.Popen([exe, "--no-browser"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, creationflags=flags)
    try:
        line = p.stdout.readline()
        m = URL.fullmatch(line.strip())
        check(m is not None, f"URL printed after {time.monotonic() - t0:.1f} s")
        port, token = int(m.group(1)), m.group(2)

        status, page = call(port, "GET", "/")
        check(status == 200 and b"<title>Netcasso</title>" in page, "GET / serves the page")
        check(call(port, "GET", "/app.js")[0] == 200, "GET /app.js")
        check(call(port, "GET", "/../pyproject.toml")[0] == 404, "path outside the allowlist: 404")

        captures = [{"name": f"slot {i}", "text": f.read_text(encoding="utf-8")}
                    for i, f in enumerate(sorted(Path(folder).glob("*.txt")), 1)]
        check(len(captures) == 3, "three captures found")
        check(call(port, "POST", "/api/import", {"captures": captures})[0] == 401, "no token: 401")

        status, raw = call(port, "POST", "/api/import", {"captures": captures}, token)
        out = json.loads(raw)
        check(status == 200 and out["summary"].startswith("7 devices") and " 8 links" in out["summary"],
              f"import: {out.get('summary')}")
        status, raw = call(port, "POST", "/api/preview", {"seq": 1, "yaml": out["yaml"]}, token)
        prev = json.loads(raw)
        check(status == 200 and prev["ok"] and "<svg" in prev["svg"], "preview drawn")
        status, raw = call(port, "POST", "/api/render", {"yaml": out["yaml"], "format": "svg"}, token)
        ren = json.loads(raw)
        check(status == 200 and ren["content"] == prev["svg"] and ren["filename"].endswith(".svg"),
              f"render: {ren.get('filename')}")
    finally:
        if os.name == "nt":
            p.kill()
        else:
            p.send_signal(signal.SIGINT)
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
    log = p.stderr.read()
    p.stdout.close()
    p.stderr.close()
    if os.name != "nt":
        check(p.returncode == 0, "Ctrl+C stops it (exit 0)")
    check(re.search(r"^POST /api/render 200 \d+ms$", log, re.M) is not None, "access log written")
    check(token not in log, "token not in the log")


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    try:
        smoke(*argv)
    except Fail as e:
        print(f"FAIL smoke_app: {e}")
        return 1
    print("OK   smoke_app: page, import, preview and render on the installed app")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
