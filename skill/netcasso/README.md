# Netcasso — network diagrams & animations skill

Network + Picasso. One YAML topology spec → static SVG, animated SVG, or editable draw.io.

## Layout
```
Netcasso/
├── SKILL.md                  # entry point Claude reads (keep it short)
├── references/               # loaded on demand
│   ├── spec.md  layout.md  style.md  animation.md  icons.md  licensing.md
├── schemas/topology.schema.json
├── scripts/
│   ├── validate.py           # working
│   ├── render_svg.py         # working: spec -> static SVG (+ --scene)
│   ├── export.py             # working: SVG -> PNG / PDF (Playwright)
│   ├── render_anim_svg.py    # working: spec -> looping animated SVG (SMIL)
│   ├── render_drawio.py      # working: spec -> editable .drawio (page per scene)
│   ├── check_drawio.py       # screenshot each .drawio page (needs npm mxgraph)
│   └── convert_cisco_eps.py  # working: Cisco EPS -> SVG
├── assets/icons/
│   ├── manifest.json
│   ├── netcasso/  netcasso-mono/  carbon/  generic/  overlays/  (+ vendor packs, personal copy)
├── examples/                 # reference specs (also the test fixtures)
├── evals/evals.json          # prompts + expected behaviour for skill-creator
├── tools/                    # make_icons.py, make_futuristic.py (draw the Netcasso sets), build_release.py
└── (Bin/ — vendor downloads, outside the skill package)
```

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
Exclude `Bin/` (vendor zips, build scraps) when packaging the skill; only the converted icons
in `assets/icons/` ship.
