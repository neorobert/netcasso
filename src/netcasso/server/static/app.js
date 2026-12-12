// The walking-skeleton page: paste captures, Import, see the diagram, download the SVG.
//
// Text from captures and from the server is only ever set with textContent, so it can't turn
// into markup. The preview is an <img> of a blob: URL: an SVG shown as an image can't run
// script or load anything.

import { post, takeToken } from "./api.js";

const MAX_FILE = 2 * 1024 * 1024; // the server's per-file limit, checked here first
const $ = (id) => document.getElementById(id);

let previewUrl = null;
let currentYaml = null;
let seq = 0;

function addSlot() {
  const n = $("slots").children.length + 1;
  const box = document.createElement("div");
  box.className = "slot";
  const label = document.createElement("label");
  const area = document.createElement("textarea");
  area.id = `slot-${n}`;
  area.rows = 8;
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

function say(text) {
  $("status").textContent = text;
}

function busy(on) {
  for (const id of ["import", "add-slot", "download"]) {
    if (on) $(id).disabled = true;
  }
  if (!on) {
    $("import").disabled = false;
    $("add-slot").disabled = false;
    $("download").disabled = currentYaml === null;
  }
}

function showPreview(svg) {
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  $("preview").src = previewUrl;
  $("preview-box").hidden = false;
}

function clearResult() {
  currentYaml = null;
  $("summary").textContent = "";
  $("errors").replaceChildren();
  fillList($("rejected-box"), $("rejected"), [], String);
  fillList($("notes-box"), $("notes"), [], String);
  $("preview-box").hidden = true;
}

async function doImport() {
  const captures = [...document.querySelectorAll("#slots textarea")]
    .map((area) => ({ name: area.dataset.name, text: area.value }))
    .filter((c) => c.text.trim() !== "");
  if (captures.length === 0) {
    say("Paste at least one capture first.");
    return;
  }
  const big = captures.find((c) => new TextEncoder().encode(c.text).length > MAX_FILE);
  if (big) {
    say(`${big.name} is over 2 MB.`);
    return;
  }
  busy(true);
  clearResult();
  say("Importing…");
  try {
    const r = await post("/api/import", { captures });
    $("result").hidden = false;
    $("summary").textContent = r.summary;
    fillList($("rejected-box"), $("rejected"), r.rejected, (j) => `${j.name}: ${j.reason}. ${j.hint}`);
    fillList($("notes-box"), $("notes"), r.notes, (n) => n.text);
    if (!r.yaml) {
      say("Nothing could be imported.");
      return;
    }
    say("Drawing…");
    const mine = ++seq;
    const p = await post("/api/preview", { seq: mine, yaml: r.yaml });
    if (p.seq !== seq) return; // an older answer: a newer request owns the page
    if (!p.ok) {
      fillList($("errors"), $("errors"), p.errors, (e) => e.message);
      say("The imported spec has errors.");
      return;
    }
    currentYaml = r.yaml;
    showPreview(p.svg);
    say("");
  } catch (e) {
    say(e.message);
  } finally {
    busy(false);
  }
}

async function doDownload() {
  if (currentYaml === null) return;
  busy(true);
  try {
    const r = await post("/api/render", { yaml: currentYaml, format: "svg" });
    // The usual way for a page to save a file: the browser picks the folder, and the server
    // never writes anything to disk.
    const url = URL.createObjectURL(new Blob([r.content], { type: "image/svg+xml" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = r.filename;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  } catch (e) {
    say(e.message);
  } finally {
    busy(false);
  }
}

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
  addSlot();
  $("add-slot").addEventListener("click", () => addSlot().focus());
  $("import").addEventListener("click", doImport);
  $("download").addEventListener("click", doDownload);
}

start();
