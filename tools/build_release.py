#!/usr/bin/env python3
"""Build Netcasso skill packages from the working copy (run from anywhere; nothing in the tree changes).

  python3 tools/build_release.py                    # both profiles into <repo>/dist
  python3 tools/build_release.py --profile public   # one profile
  python3 tools/build_release.py --out D:/releases  # another output folder

personal  every icon set              -> dist/netcasso.skill          (claude.ai upload, bundled icons)
public    licence-clean icons only    -> dist/public/netcasso/        (folder for the public repo / directory)
                                      -> dist/netcasso-public.skill   (claude.ai upload, bundled icons)

Public rules, all read from the manifest so a new pack is excluded until its licence allows it:
  - keep an icon only if its `license` is in PUBLIC_LICENSES; drop the other files and folders,
    their bundles and LICENSE files, and empty the vendor's `sets` (its name hints stay, so a
    Cisco device still gets a "Cisco" label on the neutral icon);
  - drop `<!-- personal-only -->` ... `<!-- /personal-only -->` blocks from references/*.md;
  - refuse to build if an example or eval names a dropped icon.
Every build copies an allowlist of skill entries (never Bin/, Vendors_Bin/, dist/ or personal
notes; evals/ goes to the public folder only, not into uploads), the repo's LICENSE and NOTICE,
and the engine part of the package into lib/netcasso/ (ADR 0010), where the script shims find
it. The examples are also copied to examples/, the path SKILL.md documents. Then it validates and
renders every example with the copy's own engine before anything is written; renders are kept
in dist/renders/<profile>/ for a look.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skill" / "netcasso"
PKG = REPO / "src" / "netcasso"
NAME = "netcasso"
TOP_LEVEL = ["SKILL.md", "README.md", "requirements.txt", "references", "scripts", "evals"]
REPO_FILES = ["LICENSE", "NOTICE"]
NOT_IN_LIB = {"server"}                              # the app's server and front end stay out
NOT_UPLOADED = ("evals",)                            # repo-only: tests
SKIP_DIRS = {"__pycache__", "out", "node_modules", ".git"}
SKIP_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
PUBLIC_LICENSES = {"CC0-1.0", "Apache-2.0"}
UPLOAD_LIMIT = 200                                   # files in a claude.ai skill upload
ENV = {**os.environ, "PYTHONUTF8": "1",              # child scripts print UTF-8 on Windows too
       "PYTHONDONTWRITEBYTECODE": "1"}               # and leave no __pycache__ in the copy
PERSONAL_ONLY = re.compile(r"^<!-- personal-only -->\n.*?^<!-- /personal-only -->\n\n?", re.M | re.S)
GENERIC_LICENSE = """Icons in this folder: SVG Repo downloads marked CC0 1.0, and Netcasso original
drawings (internet-www, cloud-outline), also CC0 1.0. No conditions, no credit needed.
"""


def icons_of(root):
    return root / "lib" / NAME / "data" / "icons"


def _skip(d, names):
    return [n for n in names if n in SKIP_DIRS or n in SKIP_FILES or n.endswith((".pyc", ".layout.json"))]


def copy_skill(dst):
    for name in TOP_LEVEL:
        src = SKILL / name
        if src.is_dir():
            shutil.copytree(src, dst / name, ignore=_skip)
        elif src.is_file():
            shutil.copy2(src, dst / name)
    for name in REPO_FILES:
        shutil.copy2(REPO / name, dst / name)
    shutil.copytree(PKG, dst / "lib" / NAME, ignore=lambda d, names: _skip(d, names) + (
        [n for n in names if n in NOT_IN_LIB] if Path(d) == PKG else []))
    shutil.copytree(PKG / "data" / "examples", dst / "examples", ignore=_skip)


def make_public(root):
    icons = icons_of(root)
    mp = icons / "manifest.json"
    m = json.loads(mp.read_text(encoding="utf-8"))
    keep = [i for i in m["icons"] if i.get("license") in PUBLIC_LICENSES]
    drop = [i for i in m["icons"] if i.get("license") not in PUBLIC_LICENSES]
    kept_sets = {i["id"].split("/")[0] for i in keep}
    for i in drop:
        f = icons / i["file"]
        if f.exists():
            f.unlink()
    for d in [p for p in icons.iterdir() if p.is_dir()]:
        if d.name not in kept_sets and d.name != "overlays":
            shutil.rmtree(d)
        elif (d / "_bundle.json").exists():
            (d / "_bundle.json").unlink()           # rebuilt from the kept files when packing
    stray = [p for p in icons.rglob("*.svg")
             if f"{p.parent.name}/{p.name}" not in {i["file"] for i in keep}]
    for p in stray:
        p.unlink()
    m["icons"] = keep
    for v in m.get("vendors", {}).values():
        v["sets"] = [s for s in v.get("sets", []) if s in kept_sets]
    m["default_sets"] = [s for s in m.get("default_sets", []) if s in kept_sets]
    ids = {i["id"] for i in keep}
    for t, pref in list(m.get("preferred", {}).items()):
        if isinstance(pref, dict):
            m["preferred"][t] = {k: v for k, v in pref.items() if v in ids}
        elif pref not in ids:
            del m["preferred"][t]
    m["neutral_defaults"] = {t: v for t, v in m.get("neutral_defaults", {}).items() if v in ids}
    mp.write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    if (icons / "generic").is_dir():
        (icons / "generic" / "LICENSE").write_text(GENERIC_LICENSE, encoding="utf-8", newline="\n")
    for md in (root / "references").glob("*.md"):
        s = md.read_text(encoding="utf-8")
        md.write_text(PERSONAL_ONLY.sub("", s), encoding="utf-8", newline="\n")
    # nothing may still ask for a dropped icon
    gone = {i["id"] for i in drop}
    bad = []
    for f in list((root / "examples").rglob("*.yaml")) + list((root / "evals").rglob("*")):
        if f.is_file() and f.suffix in (".yaml", ".yml", ".md", ".json"):
            for n, line in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                mm = re.search(r"\bicon:\s*['\"]?([\w-]+/[\w.-]+)", line)
                if mm and mm.group(1) in gone:
                    bad.append(f"{f.relative_to(root)}:{n}: {mm.group(1)}")
    for md in (root / "references").glob("*.md"):
        for n, line in enumerate(md.read_text(encoding="utf-8").splitlines(), 1):
            for g in re.findall(r"`([\w-]+/[\w-]+)`", line):
                if g in gone:
                    bad.append(f"{md.relative_to(root)}:{n}: {g}")
    if bad:
        sys.exit("FAIL public build still names removed icons:\n  " + "\n  ".join(bad))
    print(f"  public: kept {len(keep)} icons in {sorted(kept_sets)}; removed {len(drop)}")


def check(root, renders):
    """Validate and render every example of this copy with this copy's own scripts and engine."""
    # PYTHONPATH puts the copy's lib/ ahead of an installed (or editable) netcasso
    env = {**ENV, "PYTHONPATH": str(root / "lib")}
    r = subprocess.run([sys.executable, "-c", "import netcasso; print(netcasso.__file__)"],
                       capture_output=True, text=True, encoding="utf-8", env=env)
    if r.returncode != 0 or root not in Path(r.stdout.strip()).resolve().parents:
        sys.exit("FAIL the build copy's engine is not the one imported:\n" + r.stdout + r.stderr)
    exs = sorted((root / "examples").glob("*.yaml")) + sorted((root / "examples").glob("import/*.yaml"))
    r = subprocess.run([sys.executable, "scripts/validate.py", *[str(e.relative_to(root)) for e in exs]],
                       cwd=root, capture_output=True, text=True, encoding="utf-8", env=env)
    if r.returncode != 0 or "FAIL" in r.stdout:
        sys.exit("FAIL validation in the build copy:\n" + r.stdout + r.stderr)
    warns = [ln.strip() for ln in r.stdout.splitlines() if ln.strip().startswith("warning")]
    renders.mkdir(parents=True, exist_ok=True)
    for e in exs:
        out = renders / f"{e.stem}.svg"
        r = subprocess.run([sys.executable, "scripts/render_svg.py", str(e.relative_to(root)), "-o", str(out),
                            "--no-cache"], cwd=root, capture_output=True, text=True, encoding="utf-8", env=env)
        if r.returncode != 0:
            sys.exit(f"FAIL render {e.name}:\n{r.stdout}{r.stderr}")
    print(f"  checked: {len(exs)} examples validate and render ({len(warns)} warnings) -> {renders}")
    return warns


def pack(root, target):
    """Bundle icons (one file per set) in a scratch copy and zip it as <name>/... ."""
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t) / NAME
        shutil.copytree(root, tmp, ignore=shutil.ignore_patterns(*NOT_UPLOADED))
        # the working copy's bundler: a skill's own bundler refuses to strip itself
        r = subprocess.run([sys.executable, str(SKILL / "scripts" / "bundle_icons.py"), str(icons_of(tmp)), "--strip"],
                           capture_output=True, text=True, encoding="utf-8", env=ENV)
        if r.returncode != 0:
            sys.exit("FAIL bundling:\n" + r.stdout + r.stderr)
        files = sorted(p for p in tmp.rglob("*") if p.is_file())
        if len(files) > UPLOAD_LIMIT:
            sys.exit(f"FAIL {target.name}: {len(files)} files, the upload limit is {UPLOAD_LIMIT}")
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                z.write(f, f"{NAME}/{f.relative_to(tmp).as_posix()}")
    print(f"  wrote {target} ({len(files)} files, {target.stat().st_size // 1024} KB)")


def size_report(root):
    """What Anthropic's directory checks would flag (5 MiB hard limit; >256 KiB non-image held)."""
    big = [(p, p.stat().st_size) for p in root.rglob("*") if p.is_file() and (
        p.stat().st_size > 5 * 2**20 or (p.stat().st_size > 256 * 2**10 and p.suffix not in (".svg", ".png", ".jpg")))]
    n = sum(1 for p in root.rglob("*") if p.is_file())
    print(f"  folder: {n} files" + ("" if n <= 512 else " (over 512: held for review)"))
    for p, s in big:
        print(f"  note: {p.relative_to(root)} is {s // 1024} KB (held for review in the directory)")


def build(profile, out):
    print(f"[{profile}]")
    with tempfile.TemporaryDirectory() as t:
        root = Path(t) / NAME
        root.mkdir()
        copy_skill(root)
        if profile == "public":
            make_public(root)
        check(root, out / "renders" / profile)
        if profile == "public":
            dest = out / "public" / NAME
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(root, dest)
            print(f"  wrote {dest}")
            size_report(dest)
            pack(root, out / f"{NAME}-public.skill")
        else:
            pack(root, out / f"{NAME}.skill")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--profile", choices=["personal", "public", "both"], default="both")
    ap.add_argument("--out", default=str(REPO / "dist"), help="default: dist/ in the repo (ignored by git)")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if out in (SKILL, PKG) or SKILL in out.parents or PKG in out.parents:
        sys.exit("--out must not be inside a folder that gets packaged")
    for p in (["personal", "public"] if a.profile == "both" else [a.profile]):
        build(p, out)
