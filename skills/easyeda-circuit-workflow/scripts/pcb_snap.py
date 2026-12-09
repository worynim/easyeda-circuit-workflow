#!/usr/bin/env python3
"""현재 열린 PCB 화면을 보드 외곽에 맞춰 PNG로 저장한다.

사용법: python3 scripts/pcb_snap.py review/out.png [층번호,...]
  층을 주면 그 층만 보이게 찍고 원래대로 되돌린다. 예) 윗면 1,3,11,12 / 아랫면 2,4,11,12
"""
import base64
import sys

from eda_exec import execute

js = """await eda.pcb_Document.zoomToBoardOutline(); await new Promise(r=>setTimeout(r,800));
const b = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(); if(!b) return {err:'no image'};
const buf = new Uint8Array(await b.arrayBuffer()); let s=''; for (let i=0;i<buf.length;i+=8192) s+=String.fromCharCode(...buf.subarray(i,i+8192));
return {data:btoa(s)};"""
layers = [int(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else []
if layers:
    show = f"await eda.pcb_Layer.setLayerVisible({layers[0]}, true);" + "".join(f"await eda.pcb_Layer.setLayerVisible({L}, false);" for L in layers[1:])
    js = show + js.replace("return {data:btoa(s)};", "const all=await eda.pcb_Layer.getAllLayers(); for(const l of all) await eda.pcb_Layer.setLayerVisible(l.id, false); return {data:btoa(s)};")
r = execute(js)
if not r.get("success") or "err" in r["result"]:
    sys.exit(str(r)[:500])
open(sys.argv[1], "wb").write(base64.b64decode(r["result"]["data"]))
print(sys.argv[1])
