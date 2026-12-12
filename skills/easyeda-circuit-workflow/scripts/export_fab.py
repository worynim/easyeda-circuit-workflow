#!/usr/bin/env python3
"""Fetch the fabrication files (Gerber, BOM, pick-and-place) of the currently open PCB through the bridge and save them.
Does not order or upload.

Usage: python3 scripts/export_fab.py <name> [-o fab]
"""
import argparse
import base64
import json
import os

from eda_exec import execute

EXT = {"gerber": ".zip", "bom": ".csv", "pnp": ".csv"}  # BOM/pick-and-place files are UTF-16 tab-separated

JS = """
const files = {
  gerber: await eda.pcb_ManufactureData.getGerberFile(%(name)s + "_Gerber"),
  bom: await eda.pcb_ManufactureData.getBomFile(%(name)s + "_BOM", "csv"),
  pnp: await eda.pcb_ManufactureData.getPickAndPlaceFile(%(name)s + "_PickAndPlace", "csv", "mm"),
};
const out = {};
for (const [k, f] of Object.entries(files)) {
  if (!f) { out[k] = null; continue; }
  const bytes = new Uint8Array(await f.arrayBuffer());
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  out[k] = { name: f.name, data: btoa(bin) };
}
return out;
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("-o", "--outdir", default="fab")
    a = ap.parse_args()
    res = execute(JS % {"name": json.dumps(a.name)}, timeout=300)
    if not res.get("success"):
        raise SystemExit(f"Export failed: {res}")
    os.makedirs(a.outdir, exist_ok=True)
    for kind, f in res["result"].items():
        if not f:
            print(f"{kind}: generation failed")
            continue
        name = f["name"]
        if not name.lower().endswith(EXT[kind]):  # EasyEDA sometimes returns names without an extension
            name += EXT[kind]
        path = os.path.join(a.outdir, name)
        with open(path, "wb") as fp:
            fp.write(base64.b64decode(f["data"]))
        print(f"{kind}: {path} ({os.path.getsize(path)} bytes)")


if __name__ == "__main__":
    main()
