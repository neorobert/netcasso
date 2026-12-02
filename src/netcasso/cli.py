"""Command-line front ends: the only module that parses argv, prints or sets an exit code.

Each `*_main(argv)` is one of the engine's old `main()`s (ADR 0002), with the same arguments and
messages. It reads the files, calls the API in `netcasso.api` and writes the output. The skill's
scripts and `python -m netcasso.engine.<module>` both end up here. The `netcasso` command with
subcommands comes with migration step 7.
"""
import argparse
import json
import sys
from pathlib import Path

import yaml

from . import api
from .api import SpecError
from .engine import import_neighbors, render_svg as _svg, validate as _validate


def _read_spec(spec_path):
    """The parsed spec, or None after printing why it can't be read."""
    try:
        return api.load_spec(Path(spec_path).read_text(encoding="utf-8"))
    except (OSError, SpecError) as e:
        print(f"FAIL {spec_path}: cannot read: {e}")
        return None


def _print_spec_errors(spec_path, err):
    print(f"FAIL {spec_path}: spec has {len(err.issues)} error(s); run validate.py for details")
    for e in err.issues:
        print(f"  ERROR   {e}")


def render_svg_main(argv):
    ap = argparse.ArgumentParser(description="Render a Netcasso spec to SVG")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out")
    ap.add_argument("--scene")
    ap.add_argument("--no-cache", action="store_true")
    a = ap.parse_args(argv)
    spec_path = Path(a.spec)
    spec = _read_spec(spec_path)
    if spec is None:
        return 1
    try:
        spec = api._checked(spec)
    except SpecError as e:
        _print_spec_errors(spec_path, e)
        return 1
    # the engine directly, once, for the layout cache; migration step 3 drops the cache
    svg, layout, warnings = _svg.render(spec, a.scene)
    out = Path(a.out) if a.out else spec_path.with_suffix(".svg")
    out.write_text(svg, encoding="utf-8")
    if not a.no_cache:
        out.with_suffix(".layout.json").write_text(json.dumps(layout, indent=1), encoding="utf-8")
    print(f"OK   {out}  ({len(svg) // 1024} KB, {len(warnings)} layout warning(s))")
    for w in warnings:
        print(f"  warning {w}")
    return 0


def render_anim_main(argv):
    ap = argparse.ArgumentParser(description="Render a Netcasso spec to an animated SVG")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out")
    a = ap.parse_args(argv)
    spec_path = Path(a.spec)
    spec = _read_spec(spec_path)
    if spec is None:
        return 1
    try:
        r = api.render_anim(spec)
    except SpecError as e:
        if e.issues:
            _print_spec_errors(spec_path, e)
        else:
            print(f"FAIL {spec_path}: {e}; use render_svg.py")
        return 1
    out = Path(a.out) if a.out else spec_path.with_name(spec_path.stem + ".anim.svg")
    out.write_text(r.svg, encoding="utf-8")
    print(f"OK   {out}  ({len(r.svg) // 1024} KB, {r.loop_s:.1f} s loop, {len(r.scenes)} scene(s))")
    for s in r.scenes:
        print(f"  {s.t0:5.1f}-{s.t1:5.1f}s  {s.id}: {s.caption}")
    for n in r.notes:
        print(f"  note    {n}")
    for w in r.warnings:
        print(f"  warning {w}")
    return 0


def render_drawio_main(argv):
    ap = argparse.ArgumentParser(description="Render a Netcasso spec to draw.io")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out")
    ap.add_argument("--no-scenes", action="store_true")
    a = ap.parse_args(argv)
    spec_path = Path(a.spec)
    spec = _read_spec(spec_path)
    if spec is None:
        return 1
    try:
        r = api.render_drawio(spec, scenes=not a.no_scenes)
    except SpecError as e:
        _print_spec_errors(spec_path, e)
        return 1
    out = Path(a.out) if a.out else spec_path.with_suffix(".drawio")
    out.write_text(r.xml, encoding="utf-8")
    print(f"OK   {out}  ({len(r.xml) // 1024} KB, {r.pages} page(s))")
    for w in r.warnings:
        print(f"  warning {w}")
    return 0


def validate_main(paths):
    if not paths:
        print(_validate.__doc__)
        return 1
    status = 0
    for p in paths:
        spec = _read_spec(p)
        if spec is None:
            status = 1
            continue
        v = api.validate(spec)
        mark = "FAIL" if v.errors else "OK  "
        print(f"{mark} {p}: {len(v.errors)} error(s), {len(v.warnings)} warning(s)")
        for e in v.errors:
            print(f"  ERROR   {e}")
        for w in v.warnings:
            print(f"  warning {w}")
        status |= bool(v.errors)
    return status


def import_main(argv):
    ap = argparse.ArgumentParser(description="Netcasso spec from CDP/LLDP output and configs")
    ap.add_argument("captures", nargs="*")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--title")
    ap.add_argument("--csv")
    ap.add_argument("--anonymize", action="store_true")
    ap.add_argument("--keep-domain", action="store_true")
    ap.add_argument("--no-endpoints", action="store_true", help="drop phones/PCs seen only as neighbours")
    args = ap.parse_args(argv)
    if not args.captures and not args.csv:
        ap.error("give at least one capture file or --csv")
    spec, summary, notes = import_neighbors.build(args.captures, args)
    text = yaml.safe_dump(import_neighbors.plain(spec), sort_keys=False, allow_unicode=True)
    Path(args.output).write_text(text, encoding="utf-8")
    print(f"OK   {args.output}: {summary}", file=sys.stderr)
    for n in notes:
        print(f"  note  {n}", file=sys.stderr)
    return 0
