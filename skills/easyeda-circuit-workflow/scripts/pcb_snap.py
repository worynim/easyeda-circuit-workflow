#!/usr/bin/env python3
"""Save the currently open PCB view, fitted to the board outline, as a PNG.

Usage: python3 scripts/pcb_snap.py review/out.png [layer,...]
  With layers given, only those layers are shown in the capture, and afterwards (even on failure) all layers are shown again.
  E.g. top 1,3,11,12 / bottom 2,4,11,12

API note: pcb_Layer.setLayerVisible(layer|layer[], setOtherLayerInvisible)
  If the second argument is true, layers not listed are hidden. Omitting layer targets all layers.
"""
import base64
import json
import sys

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
    layers = [int(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else []
    r = execute(build_js(layers))
    if not r.get("success") or "err" in (r.get("result") or {}):
        sys.exit(str(r)[:500])
    open(sys.argv[1], "wb").write(base64.b64decode(r["result"]["data"]))
    print(sys.argv[1])


if __name__ == "__main__":
    main()
