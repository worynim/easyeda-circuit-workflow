#!/usr/bin/env python3
"""Save the currently open EasyEDA schematic, run DRC (ERC), and print the results.

Usage: python3 scripts/sch_erc.py [--page N|name]   (with several schematics, the one that sheet belongs to)
Exit code: 0 if there are no errors/warnings, 1 otherwise
"""
import json
import sys

from eda_exec import execute, open_sch_js

page = sys.argv[sys.argv.index("--page") + 1] if "--page" in sys.argv else None
res = execute(open_sch_js(page) + "await eda.sch_Document.save(); return await eda.sch_Drc.check(true, false, true);")
if not res.get("success"):
    sys.exit(f"DRC run failed: {res}")
errors = res["result"]
for e in errors:
    ids = ", ".join(p.get("name", "") for p in e.get("primitives", []))
    print(f"[{e.get('type')}] {e.get('rule')} net={e.get('net', '')} {ids}")
print(json.dumps({"count": len(errors)}))
sys.exit(1 if errors else 0)
