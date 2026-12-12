// Live preview (Phase 3 5.3, condition 5).
//
// Typing schedules a render 400 ms after the last keystroke. Every request carries a rising
// sequence number that the server echoes back; only the answer to the newest request is
// applied, so a slow, older render can never replace a newer one. The previous request is
// also aborted, which saves the browser work (the server may already be rendering it, which
// is why the sequence check is the one that guarantees the order).
//
// Slow specs: when a render takes over 2 s on the server, live preview pauses and a Render
// button (Ctrl+Enter) takes over. A render under 1 s turns it back on. The gap between the two
// keeps the mode from flipping on every edit near one threshold. Unticking "Live preview"
// pauses it for good, until it is ticked again.

import { post } from "./api.js";

export const DEBOUNCE_MS = 400;
export const SLOW_MS = 2000;
export const FAST_MS = 1000;

export function createPreview({ getText, onResult, onError, onMode }) {
  let timer = null;
  let seq = 0;
  let controller = null;
  let pausedBySpeed = false; // switched off because renders were slow
  let pausedByUser = false; // the checkbox is unticked

  const live = () => !pausedBySpeed && !pausedByUser;

  function report(lastMs) {
    onMode({ live: live(), bySpeed: pausedBySpeed, byUser: pausedByUser, lastMs });
  }

  async function renderNow() {
    clearTimeout(timer);
    timer = null;
    if (controller) controller.abort();
    controller = new AbortController();
    const mine = ++seq;
    let r;
    try {
      r = await post("/api/preview", { seq: mine, yaml: getText() }, { signal: controller.signal });
    } catch (e) {
      if (e && e.name === "AbortError") return;
      if (mine === seq) onError(e);
      return;
    }
    if (!r || r.seq !== seq) return; // an older answer: a newer request owns the page
    if (r.ok && !pausedByUser) {
      if (!pausedBySpeed && r.ms > SLOW_MS) pausedBySpeed = true;
      else if (pausedBySpeed && r.ms < FAST_MS) pausedBySpeed = false;
    }
    onResult(r);
    report(r.ms);
  }

  return {
    // Called on every edit.
    changed() {
      if (!live()) return;
      clearTimeout(timer);
      timer = setTimeout(renderNow, DEBOUNCE_MS);
    },
    renderNow,
    setLive(on) {
      pausedByUser = !on;
      if (on) pausedBySpeed = false;
      report(null);
      if (on) renderNow();
    },
    isLive: live,
  };
}
