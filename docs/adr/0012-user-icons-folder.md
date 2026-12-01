# 0012: User icons folder (NETCASSO_ICONS_DIR), shared with --extra-icons

Status: accepted 2026-12-01 (Phase 3 approval).

## Context
`add_icons.py` registers vendor icon packs by writing to the skill's manifest. An installed
package can't be written to (`site-packages`), and vendor packs may never be committed or
shipped. Both the app and the private skill build need to find a user's packs.

## Options
- **No user packs in v0.1.** Simple, but users with vendor packs can't use them in the app.
- **`platformdirs` for the folder.** A new dependency for about 20 lines of code.
- **A stdlib-computed user config folder, with an environment override.**

## Decision
The folder is `$XDG_CONFIG_HOME/netcasso/icons` on Linux,
`~/Library/Application Support/netcasso/icons` on macOS and `%APPDATA%\netcasso\icons` on
Windows, overridden by `NETCASSO_ICONS_DIR`.
- It holds vendor folders and an overlay `manifest.json` (user `icons` and `vendors` only).
- `add_icons.py`, moved into the package (`python -m netcasso.add_icons`; not a `netcasso`
  subcommand, so R-17 is unchanged), writes the overlay.
- It is read once at startup. On an id clash the packaged entry wins, with a warning.
- Files are read only when the merged manifest lists them, and their resolved path must stay
  inside the folder.
- `tools/build_skill.py --extra-icons` uses the same folder and the same code.
- No management UI. The About page lists active user sets and their licence fields.

## Consequences
- Phase 2 gains R-31 (should).
- Tests and the licence guard run with `NETCASSO_ICONS_DIR` set to an empty folder, so goldens
  never depend on local packs.
- Renders of specs that use user packs are machine-specific by nature, and the legend credit
  shows their source.
