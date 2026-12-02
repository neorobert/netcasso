#!/usr/bin/env python3
"""Screenshot every page of a .drawio file, to check render_drawio.py output by eye.

Usage: python3 scripts/check_drawio.py file.drawio [out-prefix] [--mxgraph DIR]

  out-prefix  PNG prefix (default: <file>-page) -> <prefix>-0.png, -1.png, ...
  --mxgraph   folder holding mxClient.min.js (default: ./node_modules/mxgraph/javascript)

Renders with JGraph's mxGraph library (the engine draw.io is built on; Apache-2.0):
  npm install mxgraph@4.2.2
It is close to, not identical to, the draw.io app: draw.io-only extras (named styles,
collapse buttons) may look slightly different. Prints cell counts and any decode errors.
Needs Playwright (see export.py).
"""
import argparse
import sys
from pathlib import Path


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("drawio")
    ap.add_argument("prefix", nargs="?")
    ap.add_argument("--mxgraph", default="node_modules/mxgraph/javascript")
    a = ap.parse_args(argv)
    src = Path(a.drawio).resolve()
    mx = Path(a.mxgraph).resolve()
    if not (mx / "mxClient.min.js").exists():
        print(f"FAIL mxClient.min.js not found in {mx} (npm install mxgraph@4.2.2, or pass --mxgraph)")
        return 1
    prefix = a.prefix or str(src.with_suffix("")) + "-page"
    html = src.with_suffix(".check.html")
    html.write_text(f"""<html><head><script>window.mxBasePath='{mx.as_uri()}/src';
window.mxLoadResources=false;window.mxLoadStylesheets=false;</script>
<script src="{(mx / 'mxClient.min.js').as_uri()}"></script></head><body style="margin:0"></body></html>""",
                    encoding="utf-8", newline="\n")
    from playwright.sync_api import sync_playwright
    xml = src.read_text(encoding="utf-8")
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page(viewport={"width": 1920, "height": 1080})
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(html.as_uri())
            n = pg.evaluate("x => mxUtils.parseXml(x).documentElement.getElementsByTagName('diagram').length", xml)
            for i in range(n):
                info = pg.evaluate("""([xml, i]) => {
                  document.body.innerHTML = '';
                  const d = mxUtils.parseXml(xml).documentElement.getElementsByTagName('diagram')[i];
                  const m = mxUtils.parseXml(mxUtils.getXml(d.getElementsByTagName('mxGraphModel')[0])).documentElement;
                  const c = document.createElement('div');
                  c.style.cssText = 'width:1920px;height:1080px;position:relative;overflow:hidden;background:'
                                    + (m.getAttribute('background') || '#fff');
                  document.body.appendChild(c);
                  const g = new mxGraph(c); g.setHtmlLabels(true); g.foldingEnabled = false;
                  new mxCodec(m.ownerDocument).decode(m, g.getModel());
                  const s = Math.min(1920 / +m.getAttribute('pageWidth'), 1080 / +m.getAttribute('pageHeight'));
                  g.view.scaleAndTranslate(s, 0, 0);
                  return {name: d.getAttribute('name'), cells: Object.keys(g.getModel().cells).length};
                }""", [xml, i])
                pg.wait_for_timeout(300)
                pg.screenshot(path=f"{prefix}-{i}.png")
                print(f"OK   {prefix}-{i}.png  page '{info['name']}', {info['cells']} cells")
            b.close()
    finally:
        html.unlink(missing_ok=True)
    for e in errs:
        print(f"  ERROR   {e}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
