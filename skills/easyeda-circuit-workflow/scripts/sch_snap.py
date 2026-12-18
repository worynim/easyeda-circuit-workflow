#!/usr/bin/env python3
"""Save the view of the currently active editor (schematic or PCB) as a PNG. With a region given, zoom to it before capturing.

Usage:
  python3 scripts/sch_snap.py review/sch.png                    # current view as is
  python3 scripts/sch_snap.py review/u1.png 100,400,500,100     # left,top,right,bottom (document coordinates)
  python3 scripts/sch_snap.py review/sch.png --sch              # open the first schematic page, then capture

The saved image is shrunk to --max-px on its long side (default 1280, 0 = keep; needs Pillow): images cost tokens by
pixel count. Zoom to a small region rather than capturing a large view.
Use it to get a zoomed image without a screen-control tool (app_zoom). After capturing, open the image and read every piece of text to check.
For per-layer PCB images, use pcb_snap.py.
"""
import argparse
import base64
import sys

import outcap
from eda_exec import execute, open_sch_js

CAPTURE = """const b = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(); if(!b) return {err:'no image'};
const buf = new Uint8Array(await b.arrayBuffer()); let s=''; for (let i=0;i<buf.length;i+=8192) s+=String.fromCharCode(...buf.subarray(i,i+8192));
return {data:btoa(s)};"""


def build_js(region=None, open_sch=False, page=None):
    js = open_sch_js(page) if open_sch or page else ""
    if region:
        x1, y1, x2, y2 = region
        js += (f"await eda.dmt_EditorControl.zoomToRegion({x1},{x2},{y1},{y2});"
               " await new Promise(r=>setTimeout(r,800));")
    return js + CAPTURE


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", help="PNG path to save")
    ap.add_argument("region", nargs="?", help="left,top,right,bottom")
    ap.add_argument("--sch", action="store_true", help="activate the first schematic page, then capture")
    ap.add_argument("--page", help="open this schematic sheet (number or name), then capture")
    ap.add_argument("--max-px", type=int, default=1280, help="shrink to this long side in px (0 = keep)")
    a = ap.parse_args()
    region = [float(v) for v in a.region.split(",")] if a.region else None
    if region and len(region) != 4:
        sys.exit("The region is four values: left,top,right,bottom.")
    r = execute(build_js(region, a.sch, a.page))
    if not r.get("success") or "err" in (r.get("result") or {}):
        sys.exit(str(r)[:500])
    print(outcap.save_image(base64.b64decode(r["result"]["data"]), a.out, a.max_px))


if __name__ == "__main__":
    main()
