"""The `netcasso` command (migration step 7): subcommands that match the old scripts byte for
byte, and the app start (bind first, print the URL, open the browser, Ctrl+C stops)."""
import os
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from netcasso import cli
from netcasso.resources import DATA
from netcasso.server import app

EXAMPLES = DATA / "examples"
ANIMATED = EXAMPLES / "fw-ha-failover.yaml"
CDP = sorted((EXAMPLES / "import" / "cisco-cdp").glob("*.txt"))
URL = re.compile(r"Netcasso running at (http://127\.0\.0\.1:(\d+)/#k=[A-Za-z0-9_-]{43})")


def run(capsys, fn, *args):
    code = fn(*args)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_help_lists_exactly_the_three_commands(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    assert e.value.code == 0
    out = capsys.readouterr().out
    assert "{import,validate,render}" in out
    assert re.findall(r"^    (\w+) ", out, re.M) == ["import", "validate", "render"]


def test_validate(capsys, tmp_path):
    broken = tmp_path / "broken.yaml"
    broken.write_text("netcasso: 1\nnodes: 3\n", encoding="utf-8")
    assert run(capsys, cli.main, ["validate", str(broken)])[0] == 1
    assert run(capsys, cli.main, ["validate", str(ANIMATED)])[0] == 0
    assert run(capsys, cli.main, ["validate", str(ANIMATED), str(broken)])[0] == 1


def test_validate_prints_the_info_line(capsys, tmp_path):
    spec = tmp_path / "fw.yaml"
    spec.write_text("netcasso: 1\nmeta: {title: t}\nnodes:\n  - {id: FW9, type: firewall, label: FW9, vendor: fortinet}\n",
                    encoding="utf-8")
    code, out, _ = run(capsys, cli.main, ["validate", str(spec)])
    assert code == 0 and "0 warning(s)" in out
    assert "  info    No vendor icons installed: vendor shown in the subtitle and labels" in out


@pytest.mark.parametrize("fmt,old,extra", [
    ("svg", cli.render_svg_main, ["--date", "2026-01-02"]),
    ("svg", cli.render_svg_main, ["--date", "2026-01-02", "--scene", "failover"]),
    ("anim", cli.render_anim_main, ["--date", "2026-01-02"]),
    ("drawio", cli.render_drawio_main, []),
    ("drawio", cli.render_drawio_main, ["--no-scenes"]),
])
def test_render_matches_the_old_scripts(capsys, tmp_path, fmt, old, extra):
    a, b = tmp_path / "new.out", tmp_path / "old.out"
    code_new, out_new, _ = run(capsys, cli.main, ["render", str(ANIMATED), "--format", fmt,
                                                  "-o", str(a), *extra])
    code_old, out_old, _ = run(capsys, old, [str(ANIMATED), "-o", str(b), *extra])
    assert code_new == code_old == 0
    assert a.read_bytes() == b.read_bytes()
    assert out_new.replace(str(a), "OUT") == out_old.replace(str(b), "OUT")


def test_render_default_output_names(capsys, tmp_path):
    spec = tmp_path / "lab.yaml"
    spec.write_bytes(ANIMATED.read_bytes())
    for fmt, name in (("svg", "lab.svg"), ("anim", "lab.anim.svg"), ("drawio", "lab.drawio")):
        assert run(capsys, cli.main, ["render", str(spec), "--format", fmt])[0] == 0
        assert (tmp_path / name).is_file()


@pytest.mark.parametrize("args", [
    ["--format", "anim", "--scene", "x"], ["--format", "drawio", "--date", "2026-01-02"],
    ["--format", "svg", "--no-scenes"], ["--format", "png"], [],
])
def test_render_option_misuse_exits_2(capsys, args):
    with pytest.raises(SystemExit) as e:
        cli.main(["render", str(ANIMATED), *args])
    assert e.value.code == 2


def test_render_invalid_spec_exits_1(capsys, tmp_path):
    broken = tmp_path / "broken.yaml"
    broken.write_text("netcasso: 1\nnodes: 3\n", encoding="utf-8")
    assert run(capsys, cli.main, ["render", str(broken), "--format", "svg"])[0] == 1


def test_import_gives_the_stored_campus_spec(capsys, tmp_path):
    out = tmp_path / "campus.yaml"
    stored = (EXAMPLES / "import" / "campus-cdp.yaml").read_text(encoding="utf-8")
    title = "Campus core and access (from CDP + config)"
    assert f"title: {title}\n" in stored
    code, _, err = run(capsys, cli.main, ["import", *map(str, CDP), "-o", str(out), "--title", title])
    assert code == 0
    assert out.read_text(encoding="utf-8") == stored
    assert "7 devices (3 with captures), 8 links" in err


def test_import_and_old_import_main_match(capsys, tmp_path):
    a, b = tmp_path / "a.yaml", tmp_path / "b.yaml"
    _, _, err_new = run(capsys, cli.main, ["import", *map(str, CDP), "-o", str(a), "--anonymize"])
    _, _, err_old = run(capsys, cli.import_main, [*map(str, CDP), "-o", str(b), "--anonymize"])
    assert a.read_bytes() == b.read_bytes()
    assert err_new.replace(str(a), "OUT") == err_old.replace(str(b), "OUT")


def test_import_without_input_exits_2(capsys, tmp_path):
    with pytest.raises(SystemExit) as e:
        cli.main(["import", "-o", str(tmp_path / "x.yaml")])
    assert e.value.code == 2


# ---------------------------------------------------------------- the app
def test_app_binds_prints_then_opens_the_browser(capsys, monkeypatch):
    events = []
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: events.append(("open", url)))

    def stop(self, poll_interval=0.5):
        events.append(("serve", poll_interval))
        raise KeyboardInterrupt
    monkeypatch.setattr(app.Server, "serve_forever", stop)
    code, out, err = run(capsys, cli.main, [])
    assert code == 0
    url = URL.search(out).group(1)
    assert events == [("open", url), ("serve", 0.5)]
    assert "Netcasso stopped." in err


def test_no_browser_opens_nothing(capsys, monkeypatch):
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: pytest.fail("browser opened"))
    monkeypatch.setattr(app.Server, "serve_forever", lambda self, poll_interval=0.5: (_ for _ in ()).throw(KeyboardInterrupt))
    assert run(capsys, cli.main, ["--no-browser"])[0] == 0


def test_port_taken_exits_1_before_anything_opens(capsys, monkeypatch):
    monkeypatch.setattr(cli.webbrowser, "open", lambda url: pytest.fail("browser opened"))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        port = s.getsockname()[1]
        code, out, err = run(capsys, cli.main, ["--port", str(port)])
    assert code == 1
    assert out == ""
    assert err.startswith(f"netcasso: cannot listen on 127.0.0.1:{port}:")


@pytest.mark.parametrize("port", ["-1", "65536", "http"])
def test_bad_port_exits_2(capsys, port):
    with pytest.raises(SystemExit) as e:
        cli.main(["--port", port])
    assert e.value.code == 2


def test_python_m_netcasso_starts_serves_and_stops():
    """The real process: time to the printed URL (N-07: 3 s on a dev box; CI runners are
    slower and shared, so they get 15 s), GET / answers, Ctrl+C exits 0."""
    t0 = time.monotonic()
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    p = subprocess.Popen([sys.executable, "-m", "netcasso", "--no-browser"], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True, env=env, creationflags=flags)
    try:
        line = p.stdout.readline()
        elapsed = time.monotonic() - t0
        m = URL.fullmatch(line.strip())
        assert m, line
        assert elapsed <= (15 if os.environ.get("CI") else 3), f"{elapsed:.2f} s to the URL"
        port = int(m.group(2))
        with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
            s.sendall(f"GET / HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\n\r\n".encode())
            # Read to the end: the server logs a request before it closes the connection,
            # so after EOF the log line is written and Ctrl+C can't race it.
            reply = b""
            while chunk := s.recv(65536):
                reply += chunk
            assert reply.startswith(b"HTTP/1.0 200")
    finally:
        if os.name == "nt":
            p.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            p.send_signal(signal.SIGINT)
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()
            raise
    err = p.stderr.read()
    if os.name != "nt":
        assert p.returncode == 0
        assert "Netcasso stopped." in err
    assert re.search(r"^GET / 200 \d+ms$", err, re.M)
    p.stdout.close()
    p.stderr.close()


def test_import_help_prefers_detail_commands(capsys):
    with pytest.raises(SystemExit):
        cli.main(["import", "--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "detail commands preferred; short tables work but names may be truncated" in out
