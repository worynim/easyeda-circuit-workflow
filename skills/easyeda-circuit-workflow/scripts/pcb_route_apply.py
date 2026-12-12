#!/usr/bin/env python3
"""Draw the traces and vias of route_out.json, made by pcb_plan_route.py, into the EasyEDA PCB.

Usage:
  python3 scripts/pcb_route_apply.py route_out.json             # erase existing routing and replace it with the plan
  python3 scripts/pcb_route_apply.py route_out.json --add-only  # keep existing routing, only add
  python3 scripts/pcb_route_apply.py route_out.json --nets VSYS,3V3   # erase and replace only these nets' existing traces/vias

- Does not apply if fails is not empty (--force overrides it, but the principle is not to use it).
- Erased: top/bottom traces and vias that have a net. Vias without a net (mounting holes, etc.), parts, and pours (copper areas) are left as they are.
- If there is routing the user edited by hand, first keep a dump with pcb_route_check.py --save, and narrow the scope with --nets.
- New vias' connection info is not refreshed right away and DRC may see them as open, so they are moved 5 mil and back once (api-pitfalls.md).
- After applying, check again with pcb_route_check.py and pcb_drc.py.
"""
import argparse
import json
import sys

from eda_exec import execute


def build_js(r, add_only=False, nets=None):
    js = []
    if not add_only:
        cond_l = "(x.getState_Layer()===1||x.getState_Layer()===2)"
        cond_v = "x.getState_Net()!==''"
        if nets:
            ns = json.dumps(sorted(nets))
            cond_l += f"&&{ns}.includes(x.getState_Net())"
            cond_v += f"&&{ns}.includes(x.getState_Net())"
        js += [f"const L=(await eda.pcb_PrimitiveLine.getAll()).filter(x=>{cond_l}); if(L.length) await eda.pcb_PrimitiveLine.delete(L.map(x=>x.getState_PrimitiveId()));",
               f"const V=(await eda.pcb_PrimitiveVia.getAll()).filter(x=>{cond_v}); if(V.length) await eda.pcb_PrimitiveVia.delete(V.map(x=>x.getState_PrimitiveId()));"]
    js.append("let n=0;")
    for t in r["tracks"]:
        js.append(f"await eda.pcb_PrimitiveLine.create({json.dumps(t['net'])},{t['layer']},{t['a'][0]},{t['a'][1]},"
                  f"{t['b'][0]},{t['b'][1]},{t['w']}); n++;")
    for v in r["vias"]:
        js.append(f"await eda.pcb_PrimitiveVia.create({json.dumps(v['net'])},{v['x']},{v['y']},{v.get('h', 12)},{v.get('d', 24)}); n++;")
    js.append("for(const v of (await eda.pcb_PrimitiveVia.getAll()).filter(v=>v.getState_Net()!=='')){"
              " const id=v.getState_PrimitiveId(), x=v.getState_X();"
              " await eda.pcb_PrimitiveVia.modify(id,{x:x+5}); await eda.pcb_PrimitiveVia.modify(id,{x}); }")
    js.append("await eda.pcb_Document.save(); return n;")
    return "\n".join(js)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("route_out")
    ap.add_argument("--add-only", action="store_true", help="do not erase existing traces/vias")
    ap.add_argument("--nets", help="erase only these nets' existing traces/vias (comma-separated)")
    ap.add_argument("--force", action="store_true", help="apply even with fails (not recommended)")
    a = ap.parse_args()
    r = json.load(open(a.route_out))
    if r.get("fails") and not a.force:
        sys.exit(f"Plan check failed with {len(r['fails'])} issue(s): not applying. Fix the pcb_plan_route.py result first.")
    nets = set(a.nets.split(",")) if a.nets else None
    res = execute(build_js(r, a.add_only, nets))
    if not res.get("success"):
        sys.exit(f"Apply failed: {str(res)[:500]}")
    print(f"Created {res['result']}. Now check with pcb_route_check.py and pcb_drc.py.")


if __name__ == "__main__":
    main()
