// The page: YAML editor, live preview, problems, example gallery, downloads, and import.
//
// Text from the spec, from captures and from the server is only ever set with textContent, so
// it can't turn into markup. The preview is an <img> of a blob: URL: an SVG shown as an image
// can't run script or load anything.

import { post, takeToken } from "./api.js";
import { createEditor } from "./editor.js";
import { createPreview } from "./preview.js";

const MAX_FILE = 2 * 1024 * 1024; // the server's per-file limit, checked here first
const $ = (id) => document.getElementById(id);
const bytes = (text) => new TextEncoder().encode(text).length;

let editor = null;
let preview = null;
let previewUrl = null;
let last = null; // the newest preview answer
let savedText = ""; // the text as last opened, imported or downloaded as YAML (R-24)

function say(text) {
  $("status").textContent = text;
}

function plural(n, word) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

function dirty() {
  const text = editor.getText();
  return text.trim() !== "" && text !== savedText;
}

// ---------------------------------------------------------------- problems and warnings
function issueText(i) {
  if (i.path && i.line) return `${i.path} (line ${i.line}): ${i.message}`;
  if (i.line) return `line ${i.line}: ${i.message}`;
  if (i.path) return `${i.path}: ${i.message}`;
  return i.message;
}

// Each problem with a line is a button: Enter, Space or a click puts the cursor on that line.
function fillIssues(box, list, items) {
  list.replaceChildren(
    ...items.map((i) => {
      const li = document.createElement("li");
      if (i.line) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "issue";
        b.textContent = issueText(i);
        b.addEventListener("click", () => editor.gotoLine(i.line));
        li.append(b);
      } else {
        li.textContent = issueText(i);
      }
      return li;
    }),
  );
  box.hidden = items.length === 0;
}

// ---------------------------------------------------------------- preview
function showImage(svg) {
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  $("preview").src = previewUrl;
  $("preview").hidden = false;
  $("preview-empty").hidden = true;
}

let announced = null;

function onResult(r) {
  const empty = editor.getText().trim() === "";
  last = empty ? null : r;
  fillIssues($("problems-box"), $("problems"), empty ? [] : r.errors);
  fillIssues($("warnings-box"), $("warnings"), empty ? [] : r.warnings);
  const info = empty ? [] : r.info || [];
  $("info-line").textContent = info.map(issueText).join(" ");
  $("info-line").hidden = info.length === 0;
  if (empty) {
    $("preview").hidden = true;
    $("preview-empty").hidden = false;
  } else if (r.ok) {
    showImage(r.svg);
  }
  const stale = !r.ok && !$("preview").hidden;
  $("preview-box").classList.toggle("stale", stale);
  $("stale-note").hidden = !stale;
  // Say it once when the state changes, not on every keystroke.
  const state = empty ? "" : r.ok ? "Preview updated." : `${plural(r.errors.length, "problem")} in the spec.`;
  if (state !== announced) {
    say(state);
    announced = state;
  }
  updateDownloads();
}

function onPreviewError(e) {
  say(e.message);
  announced = null;
}

function onMode({ live, bySpeed, byUser, lastMs }) {
  $("render").hidden = live;
  $("live").checked = !byUser;
  const note = $("mode-note");
  if (bySpeed && lastMs) {
    note.textContent = `This diagram takes ${(lastMs / 1000).toFixed(1)} s to render; live preview is paused. Press Render (Ctrl+Enter) to update.`;
  } else if (byUser) {
    note.textContent = "Live preview is off. Press Render (Ctrl+Enter) to update.";
  } else if (!bySpeed) {
    note.textContent = "";
  }
  note.hidden = note.textContent === "";
}

// ---------------------------------------------------------------- downloads (R-13, R-15, R-16)
function updateDownloads() {
  const ok = !!(last && last.ok);
  $("dl-svg").disabled = !ok;
  $("dl-drawio").disabled = !ok;
  $("dl-anim").disabled = !(ok && last.can_animate);
  $("dl-yaml").disabled = editor.getText().trim() === "";
  let why = "";
  if (!ok) why = editor.getText().trim() === "" ? "" : "Fix the problems in the spec to download the diagram.";
  else if (!last.can_animate) why = "Animated SVG: the spec has no flows and no scene changes to animate.";
  $("anim-why").textContent = why;
}

// The usual way for a page to save a file: the browser picks the folder, and the server never
// writes anything to disk.
function save(content, filename, type) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

async function download(format, button) {
  button.disabled = true;
  say("Preparing the download…");
  announced = null;
  try {
    const r = await post("/api/render", { yaml: editor.getText(), format });
    const type = format === "drawio" ? "application/xml" : "image/svg+xml";
    save(r.content, r.filename, type);
    say(`Downloaded ${r.filename}.`);
  } catch (e) {
    say(e.message);
  } finally {
    updateDownloads();
  }
}

function downloadYaml() {
  const text = editor.getText();
  const stem = (last && last.stem) || "diagram";
  save(text, `${stem}.yaml`, "application/yaml");
  savedText = text;
  say(`Downloaded ${stem}.yaml.`);
  announced = null;
}

// ---------------------------------------------------------------- loading a spec
function load(text, what) {
  if (dirty() && !window.confirm(`Replace your unsaved edits with ${what}?`)) return false;
  editor.setText(text);
  savedText = editor.getText();
  preview.renderNow();
  return true;
}

// ---------------------------------------------------------------- gallery (R-08)
async function loadGallery() {
  const select = $("example");
  try {
    const r = await post("/api/examples", {});
    const first = document.createElement("option");
    first.value = "";
    first.textContent = "Choose an example…";
    select.replaceChildren(
      first,
      ...r.examples.map((e) => {
        const o = document.createElement("option");
        o.value = e.id;
        o.textContent = e.title;
        return o;
      }),
    );
    select.disabled = false;
    $("open-example").disabled = false;
  } catch (e) {
    say(e.message);
  }
}

async function openExample() {
  const id = $("example").value;
  if (!id) {
    say("Choose an example first.");
    $("example").focus();
    return;
  }
  try {
    const r = await post("/api/examples", { id });
    const title = $("example").selectedOptions[0].textContent;
    if (load(r.yaml, `the example "${title}"`)) say(`Opened the example "${title}".`);
    announced = null;
  } catch (e) {
    say(e.message);
  }
}

// ---------------------------------------------------------------- import (R-01)
function addSlot() {
  const n = $("slots").children.length + 1;
  const box = document.createElement("div");
  box.className = "slot";
  const label = document.createElement("label");
  const area = document.createElement("textarea");
  area.id = `slot-${n}`;
  area.rows = 6;
  area.spellcheck = false;
  area.dataset.name = `slot ${n}`;
  label.htmlFor = area.id;
  label.textContent = `Slot ${n}`;
  box.append(label, area);
  $("slots").append(box);
  return area;
}

function fillList(box, list, items, line) {
  list.replaceChildren(
    ...items.map((item) => {
      const li = document.createElement("li");
      li.textContent = line(item);
      return li;
    }),
  );
  box.hidden = items.length === 0;
}

async function doImport() {
  const captures = [...document.querySelectorAll("#slots textarea")]
    .map((area) => ({ name: area.dataset.name, text: area.value }))
    .filter((c) => c.text.trim() !== "");
  if (captures.length === 0) {
    say("Paste at least one capture first.");
    return;
  }
  const big = captures.find((c) => bytes(c.text) > MAX_FILE);
  if (big) {
    say(`${big.name} is over 2 MB.`);
    return;
  }
  $("import").disabled = true;
  say("Importing…");
  announced = null;
  try {
    const r = await post("/api/import", { captures });
    $("summary-box").hidden = false;
    $("summary").textContent = r.summary;
    fillList($("rejected-box"), $("rejected"), r.rejected, (j) => `${j.name}: ${j.reason}. ${j.hint}`);
    fillList($("notes-box"), $("notes"), r.notes, (n) => n.text);
    if (!r.yaml) {
      say("Nothing could be imported.");
      return;
    }
    if (load(r.yaml, "the imported spec")) say("Imported. The spec is in the editor.");
  } catch (e) {
    say(e.message);
  } finally {
    $("import").disabled = false;
  }
}

// ---------------------------------------------------------------- start
function start() {
  if (!takeToken()) {
    $("no-token").hidden = false;
    // Pasting the #k= address into this same tab changes only the fragment: the browser
    // doesn't reload the page, so watch for it.
    window.addEventListener("hashchange", start, { once: true });
    return;
  }
  $("no-token").hidden = true;
  $("app").hidden = false;

  editor = createEditor($("yaml"), $("gutter"));
  preview = createPreview({
    getText: editor.getText,
    onResult,
    onError: onPreviewError,
    onMode,
  });
  editor.onChange(() => {
    updateDownloads();
    preview.changed();
  });

  $("yaml").addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
      ev.preventDefault();
      preview.renderNow();
    }
  });
  $("render").addEventListener("click", () => preview.renderNow());
  $("live").addEventListener("change", () => preview.setLive($("live").checked));

  $("open-example").addEventListener("click", openExample);
  $("dl-svg").addEventListener("click", (ev) => download("svg", ev.currentTarget));
  $("dl-anim").addEventListener("click", (ev) => download("anim", ev.currentTarget));
  $("dl-drawio").addEventListener("click", (ev) => download("drawio", ev.currentTarget));
  $("dl-yaml").addEventListener("click", downloadYaml);

  addSlot();
  $("add-slot").addEventListener("click", () => addSlot().focus());
  $("import").addEventListener("click", doImport);

  // R-24: the app keeps nothing; a closed tab loses unsaved edits, so ask first.
  window.addEventListener("beforeunload", (ev) => {
    if (dirty()) {
      ev.preventDefault();
      ev.returnValue = "";
    }
  });

  updateDownloads();
  loadGallery();
}

start();
