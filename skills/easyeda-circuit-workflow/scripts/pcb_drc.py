#!/usr/bin/env python3
"""Save the current PCB, run DRC, and print a summary (P8). Position unit is mil.

Usage:
  python3 scripts/pcb_drc.py               # count per rule + first violations of each. Exit code 1 if any
  python3 scripts/pcb_drc.py --limit 30    # more lines per rule (--full: all)
  python3 scripts/pcb_drc.py --save review/drc.json   # also save the whole list (cut lists go to .eda_out/pcb_drc.json)
  python3 scripts/pcb_drc.py --json        # violation list as JSON
"""
import argparse
import json
import sys

import outcap
from eda_exec import execute

JS = """await eda.pcb_Document.save(); const r=await eda.pcb_Drc.check(true,false,true); const o=[];
for(const g of r) for(const n of (g.list||[])) for(const e of (n.list||[n]))
  o.push({rule:g.name, net:e.net||n.name||'', obj1:e.obj1?.suffix||'', obj2:e.obj2?.suffix||'',
          pos:e.pos?[Math.round(e.pos.x*10),Math.round(e.pos.y*10)]:null});
return o;"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--save", help="save the whole violation list as JSON")
    outcap.add_args(ap, limit=5)
    a = ap.parse_args()
    r = execute(JS)
    if not r.get("success"):
        sys.exit(str(r)[:500])
    rows = r["result"] or []
    full = {"count": len(rows), "violations": rows}
    if a.save:
        outcap.save_full(full, "pcb_drc", a.save)
    if a.json:
        print(json.dumps(full, ensure_ascii=False, indent=2))
    else:
        lim, cut = outcap.limit_of(a), False
        for rule, n in outcap.count_by(rows, lambda v: v["rule"]):
            print(f"[{rule}] {n}")
            cut |= outcap.print_items([f"net={v['net']} {v['obj1']} {v['obj2']} @{v['pos']}"
                                       for v in rows if v["rule"] == rule], lim)
        print(json.dumps({"count": len(rows)}))
        if cut:
            outcap.note_saved(a.save or outcap.save_full(full, "pcb_drc"))
    sys.exit(1 if rows else 0)


if __name__ == "__main__":
    main()
