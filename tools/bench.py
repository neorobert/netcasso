#!/usr/bin/env python3
"""N-07 benchmark, report-only: prints the numbers and always exits 0 (Phase 4, m5).

  python tools/bench.py [--runs 15]

In one warm process (the engine imported once, as in the app), it times what a live preview
does: `check_text` (parse, validate, lines) then `render_svg`, for synthetic spine-leaf specs
of 30 and 100 nodes (tools/synthetic.py). It also times the animated SVG and draw.io renders
of the 100-node spec, which happen on download only. The N-07 targets are printed beside the
numbers; they are checked by hand at release (m10), not here.
"""
import argparse
import platform
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import synthetic  # noqa: E402

from netcasso import api  # noqa: E402

TARGETS = {30: (0.5, 1.0), 100: (2.0, 3.0)}    # seconds: median, p95


def timed(fn, runs):
    fn()                                          # warm-up, not counted
    out = []
    for _ in range(runs):
        t = time.perf_counter()
        fn()
        out.append(time.perf_counter() - t)
    return out


def p95(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(0.95 * (len(xs) - 1)))]


def preview(text):
    spec, v = api.check_text(text)
    assert spec is not None and v.ok, [str(e) for e in v.errors]
    api.render_svg(spec)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=int, default=15)
    a = ap.parse_args(argv)
    print(f"N-07 bench (report-only), Python {platform.python_version()}, {platform.system()}, "
          f"{a.runs} runs each")
    rows = []
    for nodes in (30, 100):
        text = synthetic.text(4, nodes)
        xs = timed(lambda: preview(text), a.runs)
        med, top = TARGETS[nodes]
        rows.append((f"preview {nodes} nodes", xs, f"target median <= {med} s, p95 <= {top} s"))
    spec = api.load_spec(synthetic.text(4, 100))
    rows.append(("anim 100 nodes", timed(lambda: api.render_anim(spec), max(3, a.runs // 3)), "on download"))
    rows.append(("drawio 100 nodes", timed(lambda: api.render_drawio(spec), max(3, a.runs // 3)), "on download"))
    for name, xs, note in rows:
        print(f"  {name:<18} median {statistics.median(xs):6.3f} s   p95 {p95(xs):6.3f} s   ({note})")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:                        # report-only: never fail the job
        print(f"bench could not run: {type(e).__name__}")
        sys.exit(0)
