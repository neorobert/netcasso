"""Command-line front ends: the only module that parses argv, prints or sets an exit code.

Each `*_main(argv)` is one of the engine's old `main()`s (ADR 0002), with the same arguments and
messages. It reads the files, calls the API in `netcasso.api` and writes the output. The skill's
scripts and `python -m netcasso.engine.<module>` both end up here. The `netcasso` command with
subcommands comes with migration step 7.
"""
import argparse
import datetime
import sys
from pathlib import Path

import yaml

from . import api
from .api import NetcassoError, SpecError
from .engine import validate as _validate


def _read_spec(spec_path):
    """The parsed spec, or None after printing why it can't be read."""
    try:
        return api.load_spec(Path(spec_path).read_text(encoding="utf-8"))
    except (OSError, SpecError) as e:
        print(f"FAIL {spec_path}: cannot read: {e}")
        return None


def _print_spec_errors(spec_path, err):
    if not getattr(err, "issues", ()):
        print(f"FAIL {spec_path}: {err}")
        return
    print(f"FAIL {spec_path}: spec has {len(err.issues)} error(s); run validate.py for details")
    for e in err.issues:
        print(f"  ERROR   {e}")


def _iso_date(text):
    try:
        if len(text) == 10:
            return datetime.date.fromisoformat(text)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected YYYY-MM-DD")


DATE_HELP = "byline date YYYY-MM-DD; beats meta.date, then SOURCE_DATE_EPOCH, then today"


def render_svg_main(argv):
    ap = argparse.ArgumentParser(description="Render a Netcasso spec to SVG")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out")
    ap.add_argument("--scene")
    ap.add_argument("--date", type=_iso_date, help=DATE_HELP)
    ap.add_argument("--no-cache", action="store_true",
                    help="accepted and ignored: no layout cache is written")
    a = ap.parse_args(argv)
    spec_path = Path(a.spec)
    spec = _read_spec(spec_path)
    if spec is None:
        return 1
    try:
        r = api.render_svg(spec, scene=a.scene, date=a.date)
    except NetcassoError as e:
        _print_spec_errors(spec_path, e)
        return 1
    out = Path(a.out) if a.out else spec_path.with_suffix(".svg")
    out.write_text(r.svg, encoding="utf-8", newline="\n")
    print(f"OK   {out}  ({len(r.svg) // 1024} KB, {len(r.warnings)} layout warning(s))")
    for w in r.warnings:
        print(f"  warning {w}")
    return 0


def render_anim_main(argv):
    ap = argparse.ArgumentParser(description="Render a Netcasso spec to an animated SVG")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out")
    ap.add_argument("--date", type=_iso_date, help=DATE_HELP)
    a = ap.parse_args(argv)
    spec_path = Path(a.spec)
    spec = _read_spec(spec_path)
    if spec is None:
        return 1
    try:
        r = api.render_anim(spec, date=a.date)
    except NetcassoError as e:
        if not isinstance(e, SpecError) or e.issues:
            _print_spec_errors(spec_path, e)
        else:
            print(f"FAIL {spec_path}: {e}; use render_svg.py")
        return 1
    out = Path(a.out) if a.out else spec_path.with_name(spec_path.stem + ".anim.svg")
    out.write_text(r.svg, encoding="utf-8", newline="\n")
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
    out.write_text(r.xml, encoding="utf-8", newline="\n")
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
    # names are file names, not paths: messages and specs never show local folders
    captures = [api.Capture(Path(p).name, Path(p).read_text(encoding="utf-8", errors="replace"))
                for p in args.captures]
    csv_text = Path(args.csv).read_text(encoding="utf-8") if args.csv else None
    r = api.import_captures(captures, csv_text=csv_text, anonymize=args.anonymize,
                            keep_domain=args.keep_domain, endpoints=not args.no_endpoints,
                            title=args.title)
    for rej in r.rejected:
        print(f"  rejected  {rej.name}: {rej.reason}. {rej.hint}", file=sys.stderr)
    if r.spec is None:
        print(f"FAIL {args.output}: nothing imported, no file written", file=sys.stderr)
        return 1
    text = yaml.safe_dump(r.spec, sort_keys=False, allow_unicode=True)
    Path(args.output).write_text(text, encoding="utf-8", newline="\n")
    print(f"OK   {args.output}: {r.summary}", file=sys.stderr)
    for n in r.notes:
        print(f"  note  {n}", file=sys.stderr)
    return 0
