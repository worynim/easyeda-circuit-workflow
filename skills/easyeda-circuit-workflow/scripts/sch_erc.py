#!/usr/bin/env python3
"""Save the currently open EasyEDA schematic, run DRC (ERC), and print a summary.

Usage: python3 scripts/sch_erc.py [--page N|name] [--limit N | --full] [--save FILE]
  --page   with several schematics, the one that sheet belongs to
  --limit  lines printed per rule (default 5); the whole list goes to --save or .eda_out/sch_erc.json when cut
Exit code: 0 if there are no errors/warnings, 1 otherwise
"""
import argparse
import json
import sys

import outcap
from eda_exec import execute, open_sch_js

ap = argparse.ArgumentParser()
ap.add_argument("--page")
ap.add_argument("--save", help="save the whole result as JSON")
outcap.add_args(ap, limit=5)
a = ap.parse_args()
res = execute(open_sch_js(a.page) + "await eda.sch_Document.save(); return await eda.sch_Drc.check(true, false, true);")
if not res.get("success"):
    sys.exit(f"DRC run failed: {str(res)[:500]}")
errors = res["result"] or []
rows = [{"type": e.get("type"), "rule": e.get("rule"), "net": e.get("net", ""),
         "parts": ", ".join(p.get("name", "") for p in e.get("primitives", []))} for e in errors]
if a.save:
    outcap.save_full(rows, "sch_erc", a.save)
lim, cut = outcap.limit_of(a), False
for (typ, rule), n in outcap.count_by(rows, lambda r: (r["type"], r["rule"])):
    print(f"[{typ}] {rule}: {n}")
    cut |= outcap.print_items([f"net={r['net']} {r['parts']}" for r in rows if (r["type"], r["rule"]) == (typ, rule)], lim)
print(json.dumps({"count": len(errors)}))
if cut:
    outcap.note_saved(a.save or outcap.save_full(rows, "sch_erc"))
sys.exit(1 if errors else 0)
