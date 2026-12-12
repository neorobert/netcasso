// The YAML editor: a plain <textarea> with a few keys added (ADR 0004, Phase 3 5.2).
//
// - Tab inserts two spaces; with several lines selected it indents them. Shift+Tab outdents.
// - Enter keeps the line's indentation, plus two spaces after a line ending in ':'.
// - Pasted tabs become two spaces (YAML forbids tabs in indentation).
// - Esc then Tab leaves the editor: Tab is otherwise taken, and keyboard users must not be
//   trapped (N-12).
//
// Every change goes through document.execCommand("insertText"): it is the only call that
// edits a textarea and keeps the browser's own undo (Ctrl+Z). If a browser refuses it (returns
// false), the text is set directly instead: the edit still happens, but that one step can't be
// undone. The interface (getText, setText, gotoLine, onChange) is the one ADR 0004 names, so a
// fuller editor (Ace) could replace this file without touching the rest.

const INDENT = "  ";

// ---------------------------------------------------------------- pure text helpers
// Each returns {text, start, end}: the replacement for the range [from, to) of the old value,
// and the selection to set afterwards. Tested in a real browser (tests/test_editor_browser.py).

export function lineStart(value, pos) {
  return value.lastIndexOf("\n", pos - 1) + 1;
}

function lineEnd(value, pos) {
  const i = value.indexOf("\n", pos);
  return i === -1 ? value.length : i;
}

// Enter: the new line copies this line's leading spaces, plus two after a trailing ':'.
export function newlineFor(value, pos) {
  const start = lineStart(value, pos);
  const before = value.slice(start, pos);
  let indent = before.match(/^ */)[0];
  if (/:\s*$/.test(before) && !/^\s*#/.test(before)) indent += INDENT;
  return "\n" + indent;
}

// Tab or Shift+Tab over the lines touched by [selStart, selEnd).
export function shiftLines(value, selStart, selEnd, outdent) {
  const from = lineStart(value, selStart);
  // a selection ending right after a newline doesn't include the next line
  const last = selEnd > selStart && value[selEnd - 1] === "\n" ? selEnd - 1 : selEnd;
  const to = lineEnd(value, last);
  const lines = value.slice(from, to).split("\n");
  let firstDelta = 0;
  let total = 0;
  const out = lines.map((line, i) => {
    let next;
    if (outdent) {
      const n = Math.min(line.match(/^ */)[0].length, INDENT.length);
      next = line.slice(n);
    } else {
      next = INDENT + line;
    }
    const delta = next.length - line.length;
    if (i === 0) firstDelta = delta;
    total += delta;
    return next;
  });
  const text = out.join("\n");
  const start = Math.max(from, selStart + firstDelta);
  const end = selStart === selEnd ? start : selEnd + total;
  return { from, to, text, start, end };
}

export function cleanPaste(text) {
  return text.replace(/\r\n?/g, "\n").replace(/\t/g, INDENT);
}

// ---------------------------------------------------------------- the editor
export function createEditor(area, gutter) {
  const listeners = [];
  let escArmed = false;
  let shownLines = 0;

  // Replace [from, to) with text, then select [selStart, selEnd).
  function replace(from, to, text, selStart, selEnd) {
    area.focus();
    area.setSelectionRange(from, to);
    let done = false;
    try {
      done = document.execCommand("insertText", false, text);
    } catch {
      done = false;
    }
    if (!done) {
      // Fallback: set the text directly. Undo history loses this one step.
      area.setRangeText(text, from, to, "end");
      area.dispatchEvent(new Event("input", { bubbles: true }));
    }
    if (selStart !== undefined) area.setSelectionRange(selStart, selEnd ?? selStart);
  }

  function insert(text) {
    const { selectionStart: s, selectionEnd: e } = area;
    replace(s, e, text, s + text.length);
  }

  function onKeyDown(ev) {
    if (ev.key === "Escape") {
      escArmed = true;
      return;
    }
    if (ev.key === "Tab" && !ev.ctrlKey && !ev.altKey && !ev.metaKey) {
      if (escArmed) {
        escArmed = false; // let the browser move focus on
        return;
      }
      ev.preventDefault();
      const { value, selectionStart: s, selectionEnd: e } = area;
      const multi = value.slice(s, e).includes("\n");
      if (!ev.shiftKey && !multi) {
        insert(INDENT);
      } else {
        const r = shiftLines(value, s, e, ev.shiftKey);
        if (r.text !== value.slice(r.from, r.to)) replace(r.from, r.to, r.text, r.start, r.end);
      }
      return;
    }
    escArmed = false;
    if (ev.key === "Enter" && !ev.ctrlKey && !ev.altKey && !ev.metaKey && !ev.shiftKey && !ev.isComposing) {
      ev.preventDefault();
      insert(newlineFor(area.value, area.selectionStart));
    }
  }

  function onPaste(ev) {
    const text = ev.clipboardData && ev.clipboardData.getData("text/plain");
    if (!text || !/[\t\r]/.test(text)) return; // nothing to fix: the browser's own paste
    ev.preventDefault();
    insert(cleanPaste(text));
  }

  function lineCount() {
    let n = 1;
    for (let i = area.value.indexOf("\n"); i !== -1; i = area.value.indexOf("\n", i + 1)) n++;
    return n;
  }

  function drawGutter() {
    const n = lineCount();
    if (n !== shownLines) {
      const nums = [];
      for (let i = 1; i <= n; i++) nums.push(i);
      gutter.textContent = nums.join("\n");
      shownLines = n;
    }
    gutter.scrollTop = area.scrollTop;
  }

  area.addEventListener("keydown", onKeyDown);
  area.addEventListener("paste", onPaste);
  area.addEventListener("blur", () => {
    escArmed = false;
  });
  area.addEventListener("scroll", () => {
    gutter.scrollTop = area.scrollTop;
  });
  area.addEventListener("input", () => {
    drawGutter();
    for (const f of listeners) f();
  });
  drawGutter();

  return {
    getText: () => area.value,

    // Replace the whole text as one undo step, caret at the top.
    setText(text) {
      replace(0, area.value.length, cleanPaste(text), 0, 0);
      area.scrollTop = 0;
      drawGutter();
    },

    // Select line n (1-based), focus the editor and scroll the line into view.
    gotoLine(n) {
      const value = area.value;
      let start = 0;
      for (let i = 1; i < n; i++) {
        const nl = value.indexOf("\n", start);
        if (nl === -1) break;
        start = nl + 1;
      }
      area.focus();
      area.setSelectionRange(start, lineEnd(value, start));
      const lh = parseFloat(getComputedStyle(area).lineHeight) || 18;
      area.scrollTop = Math.max(0, (n - 1) * lh - area.clientHeight / 3);
      gutter.scrollTop = area.scrollTop;
    },

    onChange(f) {
      listeners.push(f);
    },
  };
}
