# 0013: Token stays in the URL fragment on every platform

Status: accepted 2026-12-01. Supersedes the token fallback in ADR 0003 (Consequences). The rest of
ADR 0003 stands.

## Context
ADR 0003 puts the per-launch token in the URL fragment (`#k=`), which browsers never send to the
server. At Phase 3 approval a fallback was agreed in case Windows lost the fragment when handing
the URL to the default browser: the token would go in the query string (`/?k=`), and the page
would move it to `sessionStorage` and strip it with `history.replaceState`. Which form Windows
would use was left to a manual check (O-P3-5).

Manual test, 2026-12-01: on Windows, `webbrowser.open` kept the `#k=` fragment with Firefox as
the default browser.

## Options
- **Build the query fallback anyway.** More code and a token that reaches the server's request
  line, guarding against a failure nobody has seen.
- **Fragment on every platform; build the fallback only if a failure is reported.**

## Decision
The token stays in the fragment on all platforms. The query-string fallback is not built unless a
failure is reported; its design in ADR 0003 stays on record for that case. The printed URL
(`Netcasso running at http://127.0.0.1:PORT/#k=TOKEN`) remains the manual fallback: the user
can paste it into any browser.

## Consequences
- One token path, and the token never appears in a request line.
- No `--token-in-query` option in v0.1.
- Untested: Chromium-based default browsers on Windows (Chrome, Edge). A failure report there
  reopens the fallback through a new ADR.
