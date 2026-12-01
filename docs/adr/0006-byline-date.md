# 0006: Byline date: meta.date, --date, SOURCE_DATE_EPOCH, today

Status: proposed 2026-12-01.

## Context
The byline carries `date.today()`, the only variance N-08 allows. It must be possible to fix it.

## Options
- `SOURCE_DATE_EPOCH` only. Standard for builds, but invisible to app users.
- A `meta.date` field only. Visible in the spec, but CI would have to edit specs.
- Both, plus an explicit argument.

## Decision
The first one that is set: `meta.date` (new optional schema field, `YYYY-MM-DD`), then the API's
`date=` or the CLI's `--date`, then `SOURCE_DATE_EPOCH` (as a UTC date), then today. The API
resolves the date and passes it to `render()`, so the engine no longer calls `date.today()`.

## Consequences
- A schema addition, optional, so existing specs are unchanged.
- No golden changes. Tests set `SOURCE_DATE_EPOCH`. The `<DATE>` neutralising stays until a later,
  deliberate regeneration.
