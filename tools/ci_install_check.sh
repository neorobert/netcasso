#!/usr/bin/env bash
# Install check (N-05, first form; N-11 on the artefact). Run from the repo root:
#
#   bash tools/ci_install_check.sh <python>
#
# Builds the wheel with pip (no `build` dependency), checks its contents, installs it into a
# fresh venv, and renders a packaged example two ways:
#   1. through the skill shim in this checkout (the installed package comes first);
#   2. as `python -m netcasso.engine.render_svg` from a folder outside the checkout,
#      so only the wheel is involved.
# The CI install jobs run it on Linux, Windows, macOS and Ubuntu 22.04's system Python.
set -euo pipefail

base="${1:?usage: tools/ci_install_check.sh <python>}"
repo="$(pwd)"
[ -f "$repo/pyproject.toml" ] || { echo "run from the repo root"; exit 2; }
tmp="${RUNNER_TEMP:-$(mktemp -d)}/netcasso-install"
rm -rf "$tmp"
mkdir -p "$tmp/out"

"$base" -m venv "$tmp/venv"
py="$tmp/venv/bin/python"
[ -x "$py" ] || py="$tmp/venv/Scripts/python.exe"          # Windows
"$py" --version

"$py" -m pip wheel . --no-deps -w "$tmp/dist"
"$py" tools/check_wheel.py "$tmp"/dist/*.whl
"$py" -m pip install "$tmp"/dist/*.whl -c "$repo/constraints.txt"
cd "$tmp/out"                                                # away from the checkout from here on

"$py" - <<'EOF'
import netcasso
f = netcasso.__file__
print("netcasso", netcasso.__version__, "from", f)
assert "site-packages" in f.replace("\\", "/"), f"not the installed package: {f}"
EOF
ex="$("$py" -c "from netcasso import resources; print(resources.DATA / 'examples' / 'fw-ha-failover.yaml')" | tr -d '\r')"

"$py" "$repo/skill/netcasso/scripts/render_svg.py" "$ex" -o shim.svg --no-cache
"$py" -m netcasso.engine.render_svg "$ex" -o module.svg --no-cache
"$py" -m netcasso.engine.render_anim_svg "$ex" -o module.anim.svg
"$py" -m netcasso.engine.render_drawio "$ex" -o module.drawio
"$py" -m netcasso.engine.validate "$ex"
cmp shim.svg module.svg                                      # same engine, same output
for f in shim.svg module.svg module.anim.svg module.drawio; do
    [ -s "$f" ] || { echo "FAIL empty output: $f"; exit 1; }
done
echo "OK   install check: wheel built, checked, installed and rendered"
