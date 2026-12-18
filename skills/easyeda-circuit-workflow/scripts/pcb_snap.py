#!/usr/bin/env python3
"""Save the currently open PCB view, fitted to the board outline, as a PNG.

Usage: python3 scripts/pcb_snap.py review/out.png [layer,...] [--max-px N]
  --max-px  shrink the saved image so its long side is at most N px (default 1280, 0 = keep; needs Pillow).
            For reading small text, capture a zoomed region with sch_snap.py instead of a bigger full-board image.
  With layers given, only those layers are shown in the capture, and afterwards (even on failure) all layers are shown again.
  E.g. top 1,3,11,12 / bottom 2,4,11,12

API note: pcb_Layer.setLayerVisible(layer|layer[], setOtherLayerInvisible)
  If the second argument is true, layers not listed are hidden. Omitting layer targets all layers.
"""
import argparse
import base64
import json
import sys

import outcap
from eda_exec import execute

CAPTURE = """await eda.pcb_Document.zoomToBoardOutline(); await new Promise(r=>setTimeout(r,800));
const b = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(); if(!b) return {err:'no image'};
const buf = new Uint8Array(await b.arrayBuffer()); let s=''; for (let i=0;i<buf.length;i+=8192) s+=String.fromCharCode(...buf.subarray(i,i+8192));
return {data:btoa(s)};"""


def build_js(layers):
    if not layers:
        return CAPTURE
    return (f"await eda.pcb_Layer.setLayerVisible({json.dumps(layers)}, true);\n"
            f"try {{\n{CAPTURE}\n}} finally {{ await eda.pcb_Layer.setLayerVisible(); }}")


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("layers", nargs="?", default="")
    ap.add_argument("--max-px", type=int, default=1280)
    a = ap.parse_args()
    layers = [int(x) for x in a.layers.split(",")] if a.layers else []
    r = execute(build_js(layers))
    if not r.get("success") or "err" in (r.get("result") or {}):
        sys.exit(str(r)[:500])
    print(outcap.save_image(base64.b64decode(r["result"]["data"]), a.out, a.max_px))


if __name__ == "__main__":
    main()
