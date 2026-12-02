# Netcasso — network diagrams & animations skill

Network + Picasso. One YAML topology spec → static SVG, animated SVG, or editable draw.io.

## Layout
A built skill (`python tools/build_release.py`, ADR 0010):
```
netcasso/
├── SKILL.md                  # entry point Claude reads (keep it short)
├── references/               # loaded on demand
│   ├── spec.md  layout.md  style.md  animation.md  icons.md  licensing.md  import.md
├── scripts/                  # the commands SKILL.md documents
│   ├── validate.py  render_svg.py  render_anim_svg.py  render_drawio.py  import_neighbors.py
│   │                         # shims over the engine in lib/netcasso/
│   ├── export.py             # SVG -> PNG / PDF (Playwright, optional)
│   ├── check_drawio.py       # screenshot each .drawio page (needs npm mxgraph)
│   ├── add_icons.py  bundle_icons.py  convert_cisco_eps.py
├── lib/netcasso/             # the engine part of the netcasso package
│   ├── engine/               # renderers, validator, icon lookup, importer
│   └── data/                 # schema/, icons/ (manifest.json + sets), examples/
├── examples/                 # reference specs (a copy of lib/netcasso/data/examples)
├── LICENSE  NOTICE
```
In this repository the engine and its data live in `src/netcasso/`, the shims find them there,
and the examples are in `src/netcasso/data/examples/`. `evals/` holds prompts and expected
behaviour for skill-creator. Icon generators and the build script are in the repo's `tools/`.

## Quick check
```
pip install -r requirements.txt
python3 scripts/validate.py examples/*.yaml
python3 scripts/render_svg.py examples/dc-vpc-fex.yaml -o out/vpc.svg
python3 scripts/render_svg.py examples/fw-ha-failover.yaml --scene failover -o out/fw.svg
python3 scripts/export.py out/vpc.svg --png out/vpc.png --pdf out/vpc.pdf
python3 scripts/render_anim_svg.py examples/ikev2-pqc-handshake.yaml -o out/ike.anim.svg
python3 scripts/export.py out/ike.anim.svg --png out/ike-4s.png --at 4   # one frame
```
Open `*.anim.svg` in a browser to watch it play.
```
python3 scripts/render_drawio.py examples/fw-ha-failover.yaml -o out/fw.drawio
```
Open `.drawio` in draw.io desktop or app.diagrams.net; File > Export as > VSDX for Visio.
Rendered examples are in `examples/out/`.

## Roadmap
1. ~~Icons~~ — Netcasso originals (34 icons in four styles: blue default, mono, glass, neon; CC0), Carbon (39), generic (10); vendor packs in the personal copy only
2. ~~Renderers~~ — `render_svg.py`, `render_anim_svg.py`, `render_drawio.py`, `export.py`, `check_drawio.py`
3. ~~Round 1 tests~~ — readability, proportions, annotations, drop/NAT, lean workflow added after review
4. Round 2 tests, then trigger-description tuning
5. Animation extras: encapsulation at tunnel entry, reroute fade, MP4/GIF export
6. Package without `Bin/` and save the skill

## Packaging note
`tools/build_release.py` builds the skill from the repo. Only icon sets whose licence allows it
ship (`data/icons/`); vendor downloads (`Bin/`) never do.
