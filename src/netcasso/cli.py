"""Command-line front ends: the only module that parses argv, prints or sets an exit code.

`main(argv)` is the `netcasso` command (migration step 7): `netcasso import|validate|render`, and
`netcasso` alone starts the app on 127.0.0.1 and opens the browser.

Each `*_main(argv)` is one of the engine's old `main()`s (ADR 0002), with the same arguments and
messages; the skill's scripts and `python -m netcasso.engine.<module>` end up there. The
subcommands and the old mains share one core per job (`_render`, `_import`), so their output
can't drift apart.
"""
import argparse
import datetime
import sys
import threading
import webbrowser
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


def _render(fmt, spec_arg, out_arg, *, scene=None, date=None, no_scenes=False):
    """Render one spec file to svg, anim or drawio and print the result line: the body of the
    three old render mains, shared with `netcasso render`."""
    spec_path = Path(spec_arg)
    spec = _read_spec(spec_path)
    if spec is None:
        return 1
    if fmt == "svg":
        try:
            r = api.render_svg(spec, scene=scene, date=date)
        except NetcassoError as e:
            _print_spec_errors(spec_path, e)
            return 1
        out = Path(out_arg) if out_arg else spec_path.with_suffix(".svg")
        out.write_text(r.svg, encoding="utf-8", newline="\n")
        print(f"OK   {out}  ({len(r.svg) // 1024} KB, {len(r.warnings)} layout warning(s))")
    elif fmt == "anim":
        try:
            r = api.render_anim(spec, date=date)
        except NetcassoError as e:
            if not isinstance(e, SpecError) or e.issues:
                _print_spec_errors(spec_path, e)
            else:
                print(f"FAIL {spec_path}: {e}; use render_svg.py")
            return 1
        out = Path(out_arg) if out_arg else spec_path.with_name(spec_path.stem + ".anim.svg")
        out.write_text(r.svg, encoding="utf-8", newline="\n")
        print(f"OK   {out}  ({len(r.svg) // 1024} KB, {r.loop_s:.1f} s loop, {len(r.scenes)} scene(s))")
        for sc in r.scenes:
            print(f"  {sc.t0:5.1f}-{sc.t1:5.1f}s  {sc.id}: {sc.caption}")
        for n in r.notes:
            print(f"  note    {n}")
    else:
        try:
            r = api.render_drawio(spec, scenes=not no_scenes)
        except SpecError as e:
            _print_spec_errors(spec_path, e)
            return 1
        out = Path(out_arg) if out_arg else spec_path.with_suffix(".drawio")
        out.write_text(r.xml, encoding="utf-8", newline="\n")
        print(f"OK   {out}  ({len(r.xml) // 1024} KB, {r.pages} page(s))")
    for w in r.warnings:
        print(f"  warning {w}")
    return 0


def render_svg_main(argv):
    ap = argparse.ArgumentParser(description="Render a Netcasso spec to SVG")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out")
    ap.add_argument("--scene")
    ap.add_argument("--date", type=_iso_date, help=DATE_HELP)
    ap.add_argument("--no-cache", action="store_true",
                    help="accepted and ignored: no layout cache is written")
    a = ap.parse_args(argv)
    return _render("svg", a.spec, a.out, scene=a.scene, date=a.date)


def render_anim_main(argv):
    ap = argparse.ArgumentParser(description="Render a Netcasso spec to an animated SVG")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out")
    ap.add_argument("--date", type=_iso_date, help=DATE_HELP)
    a = ap.parse_args(argv)
    return _render("anim", a.spec, a.out, date=a.date)


def render_drawio_main(argv):
    ap = argparse.ArgumentParser(description="Render a Netcasso spec to draw.io")
    ap.add_argument("spec")
    ap.add_argument("-o", "--out")
    ap.add_argument("--no-scenes", action="store_true")
    a = ap.parse_args(argv)
    return _render("drawio", a.spec, a.out, no_scenes=a.no_scenes)


def validate_main(paths):
    if not paths:
        print(_validate.__doc__)
        return 1
    status = 0
    for p in paths:
        try:
            text = Path(p).read_text(encoding="utf-8")
        except OSError as e:
            print(f"FAIL {p}: cannot read: {e}")
            status = 1
            continue
        spec, v = api.check_text(text)
        if spec is None:                  # a YAML error: one issue, with its line
            print(f"FAIL {p}: cannot read: {v.errors[0]}")
            status = 1
            continue
        mark = "FAIL" if v.errors else "OK  "
        print(f"{mark} {p}: {len(v.errors)} error(s), {len(v.warnings)} warning(s)")
        for e in v.errors:
            print(f"  ERROR   {e}")
        for w in v.warnings:
            print(f"  warning {w}")
        for i in v.info:
            print(f"  info    {i}")
        status |= bool(v.errors)
    return status


IMPORT_DESCRIPTION = ("Netcasso spec from CDP/LLDP output and configs: detail commands preferred; "
                      "short tables work but names may be truncated")


def _add_import_args(ap):
    ap.add_argument("captures", nargs="*")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--title")
    ap.add_argument("--csv")
    ap.add_argument("--anonymize", action="store_true")
    ap.add_argument("--keep-domain", action="store_true")
    ap.add_argument("--no-endpoints", action="store_true", help="drop phones/PCs seen only as neighbours")


def _import(ap, args):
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


def import_main(argv):
    ap = argparse.ArgumentParser(description=IMPORT_DESCRIPTION)
    _add_import_args(ap)
    return _import(ap, ap.parse_args(argv))


# ---------------------------------------------------------------- the netcasso command
def _port(text):
    try:
        n = int(text)
    except ValueError:
        n = -1
    if not 0 <= n <= 65535:
        raise argparse.ArgumentTypeError("expected a port number from 0 to 65535")
    return n


def _serve(port, open_browser):
    """Start the app: bind 127.0.0.1 first (exit 1 if the port is taken, before anything
    opens), print the URL with the token, open the browser, serve until Ctrl+C."""
    from .server.app import make_server     # imports the engine now, not on the first request

    lock = threading.Lock()

    def log(line):
        # Request threads and the main thread share stderr: one locked write per line, or a
        # line and its newline can be split by another thread's output.
        with lock:
            sys.stderr.write(line + "\n")
            sys.stderr.flush()

    try:
        srv = make_server(port, log=log)
    except OSError as e:
        print(f"netcasso: cannot listen on 127.0.0.1:{port}: {e.strerror or e}", file=sys.stderr)
        return 1
    try:                                     # Ctrl+C at any point from here stops cleanly
        print(f"Netcasso running at {srv.url}", flush=True)
        log("Press Ctrl+C to stop.")
        if open_browser:
            try:
                webbrowser.open(srv.url)
            except Exception:                # headless box: the printed URL is the way in
                pass
        srv.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        log("Netcasso stopped.")
    finally:
        srv.server_close()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="netcasso",
        description="Draw and animate network diagrams from a YAML spec. "
                    "Without a command, start the app in your browser.")
    ap.add_argument("--port", type=_port, default=0, help="port on 127.0.0.1 (default: any free port)")
    ap.add_argument("--no-browser", action="store_true", help="print the URL, don't open a browser")
    sub = ap.add_subparsers(dest="command", metavar="{import,validate,render}")

    p_imp = sub.add_parser("import", help="build a spec from CDP/LLDP captures and configs",
                           description=IMPORT_DESCRIPTION)
    _add_import_args(p_imp)

    p_val = sub.add_parser("validate", help="check one or more specs",
                           description="Check Netcasso specs; exit 1 if any has an error")
    p_val.add_argument("specs", nargs="+")

    p_ren = sub.add_parser("render", help="render a spec to SVG, animated SVG or draw.io",
                           description="Render a Netcasso spec")
    p_ren.add_argument("spec")
    p_ren.add_argument("--format", required=True, choices=["svg", "anim", "drawio"])
    p_ren.add_argument("-o", "--out")
    p_ren.add_argument("--scene", help="svg: draw this scene's state")
    p_ren.add_argument("--date", type=_iso_date, help="svg, anim: " + DATE_HELP)
    p_ren.add_argument("--no-scenes", action="store_true", help="drawio: one page only")
    p_ren.add_argument("--no-cache", action="store_true",
                       help="accepted and ignored: no layout cache is written")

    a = ap.parse_args(argv)
    if a.command is None:
        return _serve(a.port, not a.no_browser)
    if a.command == "import":
        return _import(p_imp, a)
    if a.command == "validate":
        return validate_main(a.specs)
    if a.scene is not None and a.format != "svg":
        p_ren.error("--scene applies to --format svg only")
    if a.date is not None and a.format == "drawio":
        p_ren.error("--date applies to --format svg and anim only")
    if a.no_scenes and a.format != "drawio":
        p_ren.error("--no-scenes applies to --format drawio only")
    return _render(a.format, a.spec, a.out, scene=a.scene, date=a.date, no_scenes=a.no_scenes)
