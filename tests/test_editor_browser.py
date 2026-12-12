"""The editor and the page in a real Firefox (m5): Tab, Shift+Tab, Enter, paste, Esc then Tab,
native undo, the fallback when execCommand("insertText") is refused, live preview, and the
error list that jumps to its line.

Stdlib only: geckodriver's WebDriver HTTP API over urllib, so no new dependency. It runs when
NETCASSO_BROWSER_TESTS=1 and geckodriver and Firefox are found, and is skipped otherwise; the
browser job with Playwright on three engines comes in m9 and replaces it in CI.
"""
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request

import pytest

from netcasso.resources import DATA
from server_helpers import running

GECKO = shutil.which("geckodriver")
pytestmark = pytest.mark.skipif(
    os.environ.get("NETCASSO_BROWSER_TESTS") != "1" or not GECKO or not shutil.which("firefox"),
    reason="set NETCASSO_BROWSER_TESTS=1 with geckodriver and Firefox installed")

KEYS = {"Tab": "\ue004", "Enter": "\ue007", "Escape": "\ue00c", "Shift": "\ue008", "Control": "\ue009"}


class Browser:
    def __init__(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.proc = subprocess.Popen([GECKO, "--port", str(self.port)],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + 20
        while True:
            try:
                self.sid = self._call("POST", "/session", {"capabilities": {"alwaysMatch": {
                    "browserName": "firefox", "moz:firefoxOptions": {"args": ["-headless"]}}}})["sessionId"]
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.2)

    def _call(self, method, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())["value"]

    def cmd(self, method, path, body=None):
        return self._call(method, f"/session/{self.sid}{path}", body)

    def go(self, url):
        self.cmd("POST", "/url", {"url": url})

    def js(self, script, *args):
        return self.cmd("POST", "/execute/sync", {"script": script, "args": list(args)})

    def wait(self, script, timeout=10):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            value = self.js(script)
            if value:
                return value
            time.sleep(0.1)
        raise AssertionError(f"timed out waiting for: {script}")

    def keys(self, *seq):
        """seq: plain text, or a key name from KEYS, or a tuple of key names held together."""
        actions = []
        for item in seq:
            if isinstance(item, tuple):
                codes = [KEYS.get(k, k) for k in item]
                actions += [{"type": "keyDown", "value": c} for c in codes]
                actions += [{"type": "keyUp", "value": c} for c in reversed(codes)]
            elif item in KEYS:
                actions += [{"type": "keyDown", "value": KEYS[item]}, {"type": "keyUp", "value": KEYS[item]}]
            else:
                for ch in item:
                    actions += [{"type": "keyDown", "value": ch}, {"type": "keyUp", "value": ch}]
        self.cmd("POST", "/actions", {"actions": [{"type": "key", "id": "kb", "actions": actions}]})
        self.cmd("DELETE", "/actions")

    def close(self):
        try:
            self.cmd("DELETE", "")
        finally:
            self.proc.terminate()
            self.proc.wait(10)


@pytest.fixture(scope="module")
def page():
    with running() as srv:
        b = Browser()
        try:
            b.go(srv.url)
            b.wait("return !document.getElementById('app').hidden "
                   "&& !document.getElementById('example').disabled")
            yield b
        finally:
            b.close()


VALUE = "return document.getElementById('yaml').value"


def fresh(b, text="", caret=None):
    """Empty the editor with no undo history worth keeping, then focus it with the caret at
    `caret` (default: the end)."""
    b.js("const a = document.getElementById('yaml'); a.value = arguments[0]; a.focus();"
         "const c = arguments[1] === null ? a.value.length : arguments[1];"
         "a.setSelectionRange(c, c); a.dispatchEvent(new Event('input'));", text, caret)


def test_tab_inserts_two_spaces(page):
    fresh(page)
    page.keys("a", "Tab", "b")
    assert page.js(VALUE) == "a  b"


def test_enter_keeps_indentation_and_adds_two_after_a_colon(page):
    fresh(page)
    page.keys("nodes:", "Enter", "- id: R1", "Enter", "type: router")
    assert page.js(VALUE) == "nodes:\n  - id: R1\n  type: router"


def test_shift_tab_outdents_and_tab_indents_a_selection(page):
    fresh(page, "a:\n  b: 1\n  c: 2\n", 0)
    page.js("document.getElementById('yaml').setSelectionRange(3, 15)")   # lines 2 and 3
    page.keys(("Shift", "Tab"))
    assert page.js(VALUE) == "a:\nb: 1\nc: 2\n"
    page.keys("Tab")
    assert page.js(VALUE) == "a:\n  b: 1\n  c: 2\n"


def test_undo_reverts_an_editor_change(page):
    fresh(page, "x")
    page.keys("Tab")
    assert page.js(VALUE) == "x  "
    page.keys(("Control", "z"))
    assert page.js(VALUE) == "x"


def test_paste_turns_tabs_into_spaces(page):
    """A real copy and paste (Firefox drops the data of a synthetic paste event): the text with
    tabs is copied from a capture slot with Ctrl+C, then pasted into the editor with Ctrl+V."""
    page.js("const s = document.getElementById('slot-1'); s.closest('details').open = true;"
            "s.value = 'a:\\n\\tb: 1\\n'; s.focus(); s.select();")
    page.keys(("Control", "c"))
    page.js("document.getElementById('slot-1').value = '';")
    fresh(page)
    page.keys(("Control", "v"))
    assert page.js(VALUE) == "a:\n  b: 1\n"
    page.keys(("Control", "z"))               # one undo step takes the whole paste back
    assert page.js(VALUE) == ""


def test_escape_then_tab_leaves_the_editor(page):
    fresh(page)
    page.keys("Escape", "Tab")
    assert page.js("return document.activeElement.id") != "yaml"
    assert page.js(VALUE) == ""
    page.js("document.getElementById('yaml').focus()")
    page.keys("Escape", "x", "Tab")          # another key in between: Tab indents again
    assert page.js(VALUE) == "x  "
    assert page.js("return document.activeElement.id") == "yaml"


def test_refused_execcommand_falls_back_to_setting_the_text(page):
    """execCommand("insertText") returning false: the edit still happens (without undo), and
    the input event still fires, so the gutter and the preview follow."""
    fresh(page, "a:")
    page.js("window.__exec = document.execCommand; document.execCommand = () => false;")
    try:
        page.keys("Enter", "b", "Tab")
        assert page.js(VALUE) == "a:\n  b  "
        assert page.js("return document.getElementById('gutter').textContent") == "1\n2"
        assert page.js("const a = document.getElementById('yaml'); return [a.selectionStart, a.selectionEnd]") == [8, 8]
        page.js("document.getElementById('yaml').setSelectionRange(0, 8)")
        page.keys(("Shift", "Tab"))
        assert page.js(VALUE) == "a:\nb  "
    finally:
        page.js("document.execCommand = window.__exec;")


def test_gallery_live_preview_and_error_jump(page):
    """Roadmap m5 done-when 1 and 2, automated: open an example, edit it, break it, jump to the
    error, fix it."""
    fresh(page)
    page.js("const s = document.getElementById('example'); s.value = 'fw-ha-failover';"
            "document.getElementById('open-example').click();")
    page.wait("return document.getElementById('yaml').value.includes('netcasso:')")
    page.wait("return !document.getElementById('preview').hidden && document.getElementById('preview').src")
    first = page.js("return document.getElementById('preview').src")
    assert page.js("return document.getElementById('dl-anim').disabled") is False
    text = page.js(VALUE)
    expected = (DATA / "examples" / "fw-ha-failover.yaml").read_text(encoding="utf-8")
    assert text == expected

    # delete the first link's kind: the error names the path and the line, the old preview stays
    broken = text.replace(", kind: wan }", " }", 1)
    page.js("const a = document.getElementById('yaml'); a.focus(); a.select();"
            "document.execCommand('insertText', false, arguments[0]);", broken)
    button = page.wait("const b = document.querySelector('#problems button.issue'); return b && b.textContent")
    assert button == "links/0 (line 19): 'kind' is required"
    assert page.js("return document.getElementById('preview-box').classList.contains('stale')") is True
    assert page.js("return document.getElementById('preview').src") == first
    assert page.js("return document.getElementById('dl-svg').disabled") is True

    line = int(button.split("(line ")[1].split(")")[0])
    page.js("document.querySelector('#problems button.issue').click()")
    caret_line = page.js("const a = document.getElementById('yaml');"
                         "return a.value.slice(0, a.selectionStart).split('\\n').length")
    assert caret_line == line and page.js("return document.activeElement.id") == "yaml"

    page.keys(("Control", "z"))               # undo the break: the error clears
    page.wait("return document.getElementById('problems-box').hidden")
    page.wait("return !document.getElementById('preview-box').classList.contains('stale')")
    assert page.js(VALUE) == expected


def test_spec_without_flows_disables_animated_svg_with_a_reason(page):
    fresh(page)
    page.js("const s = document.getElementById('example'); s.value = 'spine-leaf-evpn';"
            "document.getElementById('open-example').click();")
    page.wait("return document.getElementById('anim-why').textContent")
    assert page.js("return document.getElementById('dl-anim').disabled") is True
    assert "no flows" in page.js("return document.getElementById('anim-why').textContent")
    assert page.js("return document.getElementById('dl-svg').disabled") is False
