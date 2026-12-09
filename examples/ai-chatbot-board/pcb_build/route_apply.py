#!/usr/bin/env python3
"""route_out.json 의 선·비아를 EasyEDA PCB에 그린다. 기존 선·비아는 먼저 지운다(부품은 그대로)."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "skills", "easyeda-circuit-workflow", "scripts"))
from eda_exec import execute

r = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "route_out.json")))
js = ["const L=await eda.pcb_PrimitiveLine.getAll(); if(L.length) await eda.pcb_PrimitiveLine.delete(L.map(x=>x.getState_PrimitiveId()));",
      "const V=await eda.pcb_PrimitiveVia.getAll(); if(V.length) await eda.pcb_PrimitiveVia.delete(V.map(x=>x.getState_PrimitiveId()));",
      "let n=0;"]
for t in r["tracks"]:
    js.append(f"await eda.pcb_PrimitiveLine.create({json.dumps(t['net'])},{t['layer']},{t['a'][0]},{t['a'][1]},{t['b'][0]},{t['b'][1]},{t['w']}); n++;")
for v in r["vias"]:
    js.append(f"await eda.pcb_PrimitiveVia.create({json.dumps(v['net'])},{v['x']},{v['y']},12,24); n++;")
# 비아를 새로 만든 직후에는 연결 정보가 갱신되지 않아 DRC가 끊김으로 보는 경우가 있어 한 번 움직였다 되돌린다
js.append("for(const v of await eda.pcb_PrimitiveVia.getAll()){ const x=v.getState_X(); await eda.pcb_PrimitiveVia.modify(v.getState_PrimitiveId(),{x:x+5}); await eda.pcb_PrimitiveVia.modify(v.getState_PrimitiveId(),{x}); }")
js.append("await eda.pcb_Document.save(); return n;")
print(execute("\n".join(js)))
