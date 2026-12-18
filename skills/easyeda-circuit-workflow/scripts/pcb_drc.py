#!/usr/bin/env python3
"""Save the current PCB, run DRC, and print errors one per line (P8). Position unit is mil.

Usage:
  python3 scripts/pcb_drc.py          # one violation per line. Exit code 1 if there are violations
  python3 scripts/pcb_drc.py --json   # violation list as JSON
"""
import argparse
import json
import sys

from eda_exec import execute

JS = """await eda.pcb_Document.save(); const r=await eda.pcb_Drc.check(true,false,true); const o=[];
for(const g of r) for(const n of (g.list||[])) for(const e of (n.list||[n]))
  o.push({rule:g.name, net:e.net||n.name||'', obj1:e.obj1?.suffix||'', obj2:e.obj2?.suffix||'',
          pos:e.pos?[Math.round(e.pos.x*10),Math.round(e.pos.y*10)]:null});
return o;"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    r = execute(JS)
    if not r.get("success"):
        sys.exit(str(r)[:500])
    rows = r["result"] or []
    if a.json:
        print(json.dumps({"count": len(rows), "violations": rows}, ensure_ascii=False, indent=2))
    else:
        for v in rows:
            print(f"[{v['rule']}] net={v['net']} {v['obj1']} {v['obj2']} @{v['pos']}")
        print(json.dumps({"count": len(rows)}))
    sys.exit(1 if rows else 0)


if __name__ == "__main__":
    main()
