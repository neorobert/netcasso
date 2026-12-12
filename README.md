# Netcasso

Netcasso draws and animates network diagrams from a YAML spec. Paste CDP or LLDP captures, or
write the spec by hand, and get a static SVG, an animated SVG that explains a failover or a
protocol exchange, and an editable draw.io file. It runs locally in your browser: offline, bound
to 127.0.0.1, no telemetry.

<!-- Screenshot placeholder: add docs/img/screenshot.png once the app exists (milestone m4). -->
*Screenshot coming with the first working app.*

## Status

**Pre-alpha.** This repository is turning the Netcasso Claude skill into a local web app. The
engine works today as Python scripts; the app does not exist yet. The plan and its decisions live
in [`docs/plan/`](docs/plan/), the architecture decisions in [`docs/adr/`](docs/adr/).

Created and maintained by Robert Djondene (@neorobert).

## Install

Not yet. From v0.1 the install will be one command:

```bash
pipx install netcasso
```

## Run the tests

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e . -r requirements-dev.txt -c constraints.txt
python -m pytest -q
python tools/check_clean.py
python tools/check_data.py
```

The golden tests re-render every example and compare it byte for byte with `tests/golden/`.
See [CONTRIBUTING.md](CONTRIBUTING.md) before changing any output.

## Data hygiene

Network captures and configs leak hostnames, addresses and secrets. Everything in this repository
is generic: placeholder names, documentation address ranges (RFC 5737, RFC 1918, RFC 3849) and
locally administered MACs. `tools/check_data.py` checks this in CI. Never paste or commit a raw
capture from a real network; [CONTRIBUTING.md](CONTRIBUTING.md) explains how to anonymize one.

## Licence

Apache-2.0 ([LICENSE](LICENSE)). The bundled icons are CC0-1.0 (Netcasso originals) or Apache-2.0
(IBM Carbon); see [NOTICE](NOTICE). Vendor icon packs are never bundled: you add your own.
