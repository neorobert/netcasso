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
# Then the way users install it (N-05, pipx form): `pipx install <wheel>` into a pipx home in
# the temp folder, `netcasso --help|validate|render`, and tools/smoke_app.py on the app.
# pipx comes from the runner image; the script fails clearly if it is missing.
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

command -v pipx >/dev/null || { echo "FAIL pipx not found: install it (python -m pip install --user pipx)"; exit 1; }
export PIPX_HOME="$tmp/pipx/home" PIPX_BIN_DIR="$tmp/pipx/bin" PIPX_MAN_DIR="$tmp/pipx/man"
# Git Bash turns a /d/a/... argument into D:\a\... only when it stands alone, not inside
# --pip-args, so give pipx a native path.
constraints="$repo/constraints.txt"
command -v cygpath >/dev/null && constraints="$(cygpath -m "$constraints")"
pipx install --python "$base" --pip-args "-c $constraints" "$tmp"/dist/*.whl
nc="$PIPX_BIN_DIR/netcasso"
"$nc" --help
"$nc" validate "$ex"
"$nc" render "$ex" --format svg -o pipx.svg
cmp pipx.svg module.svg                                      # same output as the venv install
caps="$("$py" -c "from netcasso import resources; print(resources.DATA / 'examples' / 'import' / 'cisco-cdp')" | tr -d '\r')"
"$py" "$repo/tools/smoke_app.py" "$nc" "$caps"
echo "OK   install check: wheel built, checked, installed (venv and pipx), rendered, app smoke-tested"
