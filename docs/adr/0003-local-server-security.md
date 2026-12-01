# 0003: Local server: loopback, Host/Origin, token, allowlist, limits, one lock

Status: accepted 2026-12-01 (Phase 3 approval). The token fallback in Consequences is superseded
by [ADR 0013](0013-token-in-fragment-everywhere.md) (2026-12-01).

## Context
The app handles pasted device output that may contain secrets. Any web page open in the same
browser can send requests to 127.0.0.1 (CSRF), and DNS rebinding can make a foreign name resolve
to it. N-02 and N-13 are musts. The engine is not thread-safe.

## Options
- Loopback binding only, and rely on it. That doesn't stop CSRF or DNS rebinding.
- Loopback plus Host/Origin checks. Stops both for browsers that send the headers.
- Loopback, Host/Origin, plus a **per-launch secret token** required on API calls. Also covers
  other local processes and browsers that omit headers. Costs one URL fragment.

## Decision
The third option. Bind `127.0.0.1` with no `--host` option. Host must be `127.0.0.1:PORT` or
`localhost:PORT` (421 otherwise). Origin, when present, must match, and it is required on API
POSTs (403). Sec-Fetch-Site, if present, must be same-origin/none. A
`secrets.token_urlsafe(32)` token travels in the URL fragment (`#k=`) of the URL that is opened
and printed, is kept in `sessionStorage`, and is sent as `X-Netcasso-Token`, compared in constant
time (401). Static files come only from a dict of packaged files (404 otherwise; no path joins,
no listing). `Content-Length` is required and checked against 25 MB before reading (413; chunked
gives 411). 2 MB per file. A CSP that allows only self, blob and data. No CORS headers, ever. One
`threading.Lock` around render and import. A test for every check.

## Consequences
- N-02 now includes the token and the static allowlist (Phase 2 doc amended).
- Fallback, decided at approval: where Windows loses the fragment, the token goes in the query
  string (`/?k=`). The page moves it to `sessionStorage` and strips it with
  `history.replaceState`. The access log never records query strings, and
  `Referrer-Policy: no-referrer` keeps it out of `Referer`. `--token-in-query` forces this
  form. A manual check on Windows decides the Windows default (O-P3-5, open).
- One render at a time. Acceptable for one user (14.1).
