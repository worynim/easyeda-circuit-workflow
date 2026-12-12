#!/usr/bin/env python3
"""BOM audit (references/part-selection.md): check LCSC numbers, stock, tier, and loading fees for all schematic parts at once.

Usage:
  python3 scripts/bom_audit.py                    # read the schematic netlist from the bridge and check stock with jlcsearch
  python3 scripts/bom_audit.py --pcb              # also read PCB part sides, up to whether single-side (Economic) assembly works
  python3 scripts/bom_audit.py --netlist x.json   # from a saved netlist (easyeda_to_spice.py --save-netlist)
  python3 scripts/bom_audit.py --offline          # no internet lookup, only schematic properties (JLCPCB Part Class)
  python3 scripts/bom_audit.py --json

Checks:
  - No LCSC number (Supplier Part): often the property disappeared after placing or editing via the API (api-pitfalls.md)
  - User/community part numbers like C99…: not LCSC stock. If it is a hand-soldered module, write "module, bought separately"
  - 0 stock / lookup failed
  - Tier: Basic / Preferred / Extended. Expected cost = number of Extended types × loading fee (default $3, --fee)
  - (--pcb) If SMD parts are on both sides, Economic assembly (one side only) is not possible
Exit code: 1 if there are problems to check. Amounts and tiers change, so recheck on the order page.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://jlcsearch.tscircuit.com/api/search"
CUSTOM = re.compile(r"^C99\d{6,}$")  # EasyEDA user/community part number (not an item LCSC sells)

PCB_JS = """
const out = {};
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId()) || [];
  out[c.getState_Designator()] = { layer: c.getState_Layer(), smd: pins.some(p => p.getState_Layer() !== 12) };
}
return out;
"""


def tier_from_class(s):
    s = (s or "").lower()
    if "basic" in s:
        return "Basic"
    if "prefer" in s:
        return "Preferred"
    if "extend" in s:
        return "Extended"
    return ""


def bom_lines(netlist):
    """Netlist → groups per C number."""
    lines = {}
    for comp in (netlist.get("components") or {}).values():
        p = comp.get("props") or {}
        des = p.get("Designator")
        if not des or str(p.get("Add into BOM", "yes")).lower() == "no":
            continue
        lcsc = (p.get("Supplier Part") or p.get("LCSC Part") or "").strip()
        key = lcsc or f"(none) {p.get('Manufacturer Part') or p.get('Name') or des}"
        ln = lines.setdefault(key, {"lcsc": lcsc, "designators": [], "mfr_part": p.get("Manufacturer Part") or "",
                                    "class": tier_from_class(p.get("JLCPCB Part Class")),
                                    "footprint": p.get("Supplier Footprint") or ""})
        ln["designators"].append(des)
    for ln in lines.values():
        ln["designators"].sort(key=lambda d: (re.sub(r"\d+", "", d), int(re.sub(r"\D", "", d) or 0)))
        ln["qty"] = len(ln["designators"])
    return list(lines.values())


def lookup(lcsc, timeout=15):
    """Look up one C number in jlcsearch. None on failure."""
    url = f"{API}?{urllib.parse.urlencode({'q': lcsc, 'limit': 5})}"
    req = urllib.request.Request(url, headers={"User-Agent": "easyeda-circuit-workflow"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    for c in data.get("components", []) if isinstance(data, dict) else data:
        if f"C{c.get('lcsc')}" == lcsc or str(c.get("lcsc")) == lcsc:
            return {"stock": c.get("stock") or 0, "price": c.get("price"),
                    "tier": "Basic" if c.get("is_basic") else "Preferred" if c.get("is_preferred") else "Extended"}
    return {"stock": 0, "price": None, "tier": "", "not_found": True}


def audit(lines, live=None, sides=None, fee=3.0):
    """live: {C number: lookup result}, sides: {Designator: {layer, smd}}. Returns: (rows, summary, problems)."""
    problems = []
    for ln in lines:
        info = (live or {}).get(ln["lcsc"])
        ln["tier"] = (info or {}).get("tier") or ln["class"]
        ln["stock"] = (info or {}).get("stock") if info else None
        ln["price"] = (info or {}).get("price") if info else None
        tag = f"{ln['lcsc'] or '-'} {','.join(ln['designators'])}"
        if not ln["lcsc"]:
            ln["note"] = "no LCSC number"
            problems.append(f"{tag}: no LCSC number (Supplier Part)")
        elif CUSTOM.match(ln["lcsc"]):
            ln["note"] = "user part number: check whether module / bought separately"
            problems.append(f"{tag}: number is not an LCSC sales item. If it is a hand-soldered module, write 'module, bought separately'")
        elif live is not None and info is None:
            ln["note"] = "lookup failed"
        elif info and info.get("not_found"):
            ln["note"] = "not in jlcsearch"
            problems.append(f"{tag}: not found in jlcsearch (check for discontinued part or typo)")
        elif info and not info["stock"]:
            ln["note"] = "stock 0"
            problems.append(f"{tag}: stock 0")
        if ln["lcsc"] and not CUSTOM.match(ln["lcsc"]) and not ln["tier"]:
            ln["note"] = (ln.get("note") or "") + " tier unknown"
    real = [ln for ln in lines if ln["lcsc"] and not CUSTOM.match(ln["lcsc"])]
    ext = [ln for ln in real if ln["tier"] == "Extended"]
    summ = {"lines": len(lines), "parts": sum(ln["qty"] for ln in lines),
            "basic": sum(1 for ln in real if ln["tier"] == "Basic"),
            "preferred": sum(1 for ln in real if ln["tier"] == "Preferred"),
            "extended": len(ext), "loading_fee_usd": round(len(ext) * fee, 2)}
    if sides is not None:
        top = sorted(d for d, s in sides.items() if s.get("smd") and s.get("layer") == 1)
        bot = sorted(d for d, s in sides.items() if s.get("smd") and s.get("layer") == 2)
        summ["smd_top"], summ["smd_bottom"] = top, bot
        summ["single_side"] = not (top and bot)
        if top and bot:
            problems.append(f"SMD parts on both sides (top {len(top)}, bottom {', '.join(bot)}): single-side (Economic) assembly not possible")
    return lines, summ, problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--netlist", help="JLCEDA netlist JSON file")
    ap.add_argument("--page", help="schematic sheet number (from 1) or name (when there are several schematics)")
    ap.add_argument("--pcb", nargs="?", const="", default=None,
                    help="read part sides from the PCB (bridge). A PCB number or name can be given as the value")
    ap.add_argument("--offline", action="store_true", help="do not query jlcsearch")
    ap.add_argument("--fee", type=float, default=3.0, help="loading fee in USD per Extended part type (default 3)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.netlist:
        netlist = json.load(open(a.netlist))
    else:
        from eda_exec import execute, open_sch_js
        r = execute(open_sch_js(a.page) + 'return await eda.sch_Netlist.getNetlist("JLCEDA");')
        if not r.get("success") or not r.get("result"):
            sys.exit(f"Could not read the netlist: {str(r)[:300]}")
        netlist = json.loads(r["result"])
    sides = None
    if a.pcb is not None:
        from eda_exec import execute, open_pcb_js
        r = execute(open_pcb_js(a.pcb or None) + PCB_JS)
        if not r.get("success"):
            sys.exit(f"Could not read PCB parts: {str(r)[:300]}")
        sides = r["result"]
    lines = bom_lines(netlist)
    live = None
    if not a.offline:
        live = {ln["lcsc"]: lookup(ln["lcsc"]) for ln in lines if ln["lcsc"] and not CUSTOM.match(ln["lcsc"])}
        if live and all(v is None for v in live.values()):
            print("Could not reach jlcsearch; using only the tier from schematic properties. Check stock directly on JLCPCB.", file=sys.stderr)
    lines, summ, problems = audit(lines, live, sides, a.fee)
    if a.json:
        print(json.dumps({"lines": lines, "summary": summ, "problems": problems}, ensure_ascii=False, indent=2))
    else:
        print(f"{'LCSC':<12} {'Qty':>3} {'Tier':<9} {'Stock':>8} {'Price$':>7}  {'MfrPart':<22} Parts / note")
        for ln in sorted(lines, key=lambda x: x["designators"][0]):
            price = f"{ln['price']:.4f}" if isinstance(ln.get("price"), (int, float)) else "-"
            stock = ln["stock"] if ln.get("stock") is not None else "-"
            print(f"{ln['lcsc'] or '-':<12} {ln['qty']:>3} {ln['tier'] or '-':<9} {stock!s:>8} {price:>7}  "
                  f"{ln['mfr_part'][:22]:<22} {','.join(ln['designators'])} {ln.get('note') or ''}")
        print(f"\n{summ['lines']} types, {summ['parts']} parts: Basic {summ['basic']}, Preferred {summ['preferred']}, "
              f"Extended {summ['extended']} → expected loading fee ${summ['loading_fee_usd']}")
        if "single_side" in summ:
            print("Single-side assembly (Economic):", "possible" if summ["single_side"] else "not possible (SMDs on both sides)")
        for p in problems:
            print("  -", p)
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
