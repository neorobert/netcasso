// Calls to the local Netcasso server.
//
// The per-launch token arrives in the URL fragment (#k=...), which the browser never sends to
// any server. It is kept in sessionStorage (this tab only, gone when the tab closes) and removed
// from the address bar, so a screenshot or a copied URL doesn't carry it. A reload still works.

const KEY = "netcasso-token";

export function takeToken() {
  const m = location.hash.match(/(?:^#|&)k=([A-Za-z0-9_-]+)/);
  if (m) {
    sessionStorage.setItem(KEY, m[1]);
    history.replaceState(null, "", location.pathname + location.search);
  }
  return sessionStorage.getItem(KEY);
}

// POST a JSON body, return the parsed JSON answer, or throw an Error with the server's message.
// The custom X-Netcasso-Token header means another site would need a CORS preflight, which
// this server never answers, so only this page can call the API.
// `signal` (an AbortController's) cancels the request; it then throws an AbortError, which
// callers ignore.
export async function post(path, body, { signal } = {}) {
  let res;
  try {
    res = await fetch(path, {
      method: "POST",
      cache: "no-store",
      headers: {
        "Content-Type": "application/json",
        "X-Netcasso-Token": sessionStorage.getItem(KEY) || "",
      },
      body: JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if (e && e.name === "AbortError") throw e;
    throw new Error("Netcasso is not answering. Is it still running in the terminal?");
  }
  let data = null;
  try {
    data = await res.json();
  } catch (e) {
    if (e && e.name === "AbortError") throw e;
    data = null;
  }
  if (!res.ok) {
    if (res.status === 401) {
      throw new Error("The key is missing or old. Open the address printed in the terminal.");
    }
    throw new Error((data && data.error) || `the server answered ${res.status}`);
  }
  return data;
}
