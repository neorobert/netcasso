# 0006: Byline date: meta.date, --date, SOURCE_DATE_EPOCH, today

Status: accepted 2026-12-01 (Phase 3 approval).

## Context
The byline carries `date.today()`, the only variance N-08 allows. It must be possible to fix it.

## Options
- `SOURCE_DATE_EPOCH` only. Standard for builds, but invisible to app users.
- A `meta.date` field only. Visible in the spec, but CI would have to edit specs.
- Both, plus an explicit argument.

## Decision
The first one that is set: the CLI's `--date` or the API's `date=`, then `meta.date` (new
optional schema field, `YYYY-MM-DD`), then `SOURCE_DATE_EPOCH` (as a UTC date), then today. An
explicit command beats the file, so a batch can be re-dated without editing specs (precedence
set at approval). The API
resolves the date and passes it to `render()`, so the engine no longer calls `date.today()`.

## Consequences
- A schema addition, optional, so existing specs are unchanged.
- No golden changes. Tests set `SOURCE_DATE_EPOCH`. The `<DATE>` neutralising stays until a later,
  deliberate regeneration.
