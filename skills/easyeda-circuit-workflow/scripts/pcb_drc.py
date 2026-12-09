#!/usr/bin/env python3
"""현재 PCB를 저장하고 DRC를 실행해 오류를 한 줄씩 출력한다. 위치 단위는 mil.

사용법: python3 scripts/pcb_drc.py
"""
import json
import sys

from eda_exec import execute

js = """await eda.pcb_Document.save(); const r=await eda.pcb_Drc.check(true,false,true); const o=[];
for(const g of r) for(const n of (g.list||[])) for(const e of (n.list||[n]))
  o.push([g.name, e.net||n.name, e.obj1?.suffix||'', e.obj2?.suffix||'', e.pos?[Math.round(e.pos.x*10),Math.round(e.pos.y*10)]:'']);
return o;"""
r = execute(js)
if not r.get("success"):
    sys.exit(str(r)[:500])
for row in r["result"]:
    print(row)
print(json.dumps({"count": len(r["result"])}))
