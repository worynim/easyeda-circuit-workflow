#!/usr/bin/env python3
"""현재 열린 PCB 화면을 보드 외곽에 맞춰 PNG로 저장한다.

사용법: python3 scripts/pcb_snap.py review/out.png [층번호,...]
  층을 주면 그 층들만 보이게 찍고, 찍은 뒤(실패해도) 모든 층을 다시 보이게 한다.
  예) 윗면 1,3,11,12 / 아랫면 2,4,11,12

API 메모: pcb_Layer.setLayerVisible(layer|layer[], setOtherLayerInvisible)
  두 번째 인자가 true면 지정하지 않은 층을 숨긴다. layer를 생략하면 모든 층이 대상이다.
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
