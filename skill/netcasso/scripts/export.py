#!/usr/bin/env python3
"""Export a Netcasso SVG to PNG and/or PDF with headless Chromium (Playwright).

Usage:
  python3 scripts/export.py in.svg [--png out.png] [--pdf out.pdf] [--scale 2] [--at SECONDS]

  --png    raster output (default: in.png when neither --png nor --pdf is given)
  --pdf    vector PDF, page sized to the SVG canvas
  --scale  device scale factor for PNG (default 2 = retina-quality)
  --at     for animated SVGs: capture the frame at this time in seconds (default 0)

Needs: pip install playwright && playwright install chromium (skip the install step
where Chromium is already provided).
MP4/GIF export of animated SVGs is planned (frame capture over one loop -> ffmpeg).
"""
import argparse
import re
import sys
from pathlib import Path


def svg_size(text):
    m = re.search(r'<svg\b[^>]*\bwidth="([\d.]+)"[^>]*\bheight="([\d.]+)"', text)
    return (int(float(m.group(1))), int(float(m.group(2)))) if m else (1920, 1080)


def main(argv):
    ap = argparse.ArgumentParser(description="Export a Netcasso SVG to PNG/PDF")
    ap.add_argument("svg")
    ap.add_argument("--png")
    ap.add_argument("--pdf")
    ap.add_argument("--scale", type=float, default=2)
    ap.add_argument("--at", type=float, default=0)
    a = ap.parse_args(argv)
    src = Path(a.svg).resolve()
    if not a.png and not a.pdf:
        a.png = str(src.with_suffix(".png"))
    w, h = svg_size(src.read_text(encoding="utf-8"))

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("SKIP export: Playwright is not installed (optional). The SVG is the deliverable; "
              "skip the visual check rather than installing a browser.")
        return 2
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception as e:  # browser binary missing or sandbox refuses to start it
            print(f"SKIP export: Chromium could not start ({str(e).splitlines()[0][:120]}). "
                  "The SVG is the deliverable; skip the visual check.")
            return 2
        page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=a.scale)
        page.goto(src.as_uri())
        page.wait_for_load_state("load")
        # freeze SMIL at a known time (0 = first frame) so captures are deterministic
        page.evaluate("t => { const s = document.documentElement;"
                      " if (s.pauseAnimations) { s.pauseAnimations(); s.setCurrentTime(t); } }", a.at)
        page.wait_for_timeout(50)
        if a.png:
            page.screenshot(path=a.png, clip={"x": 0, "y": 0, "width": w, "height": h})
            print(f"OK   {a.png}")
        if a.pdf:
            page.pdf(path=a.pdf, width=f"{w}px", height=f"{h}px", print_background=True,
                     margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
            print(f"OK   {a.pdf}")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
