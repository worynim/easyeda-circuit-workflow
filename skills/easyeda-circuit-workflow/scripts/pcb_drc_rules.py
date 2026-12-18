#!/usr/bin/env python3
"""Audit the PCB's design rules before trusting DRC. 0 DRC violations only means the board meets the rules that are set;
if the rules are looser than the fab or this skill's targets, a bad board passes.

Usage:
  python3 scripts/pcb_drc_rules.py                      # read the current rule configuration from the bridge
  python3 scripts/pcb_drc_rules.py --save rules.json    # also keep the raw rules for the report
  python3 scripts/pcb_drc_rules.py --from rules.json    # offline, from a saved dump
  python3 scripts/pcb_drc_rules.py --layers 4 --unit mm # multilayer fab limits; values in the rules are mm

What it reads (pcb_Drc, BETA): current configuration name and content, net rules, net-by-net rules, region rules,
net classes, differential pairs. The configuration's inner format is not documented ("decided by EDA"), so values are
found by key names (clearance/spacing, track width, via hole/diameter, board edge). For each kind it takes the
smallest value found, as that is the loosest rule, and compares it with:
  FAIL  below the fab minimum (--fab, default jlc; values at time of writing, recheck on the fab's capability page)
  WARN  below this skill's target (clearance 0.2 mm, edge 0.3 mm, via 0.3/0.6 mm: the pcb_route_check.py and
        pcb_plan_route.py defaults). Track width only has a fab limit: impedance traces may be narrower than the floor.
  NOT EVALUATED  no value of that kind was found. This is not a pass.
Differential pairs with no net-class or net rule naming them are a WARN (impedance/gap rules probably not set).

Units: the PCB API works in mil, so values are read as mil unless the dump has a unit field or --unit says otherwise.
The first time on a new EasyEDA version, compare the printed values with Design → Design Rules once.
Exit code: 0 only if every kind was found and passed; 1 otherwise.
"""
import argparse
import json
import re
import sys

MIL = 0.0254

FAB = {  # mm. JLCPCB rigid PCB capabilities (1 oz), https://jlcpcb.com/capabilities/pcb-capabilities
    "jlc": {2: {"clearance": 0.10, "track": 0.10, "via_hole": 0.15, "via_d": 0.25, "edge": 0.2},
            4: {"clearance": 0.09, "track": 0.09, "via_hole": 0.15, "via_d": 0.25, "edge": 0.2}},
}
TARGET = {"clearance": 0.2, "edge": 0.3, "via_hole": 0.3, "via_d": 0.6}
NAMES = {"clearance": "copper clearance", "track": "track width (min)", "via_hole": "via hole", "via_d": "via diameter",
         "edge": "copper to board edge"}

JS = """const out = {};
const get = async (k, f) => { try { out[k] = await f(); } catch (e) { out[k] = { error: String(e) }; } };
await get('name', () => eda.pcb_Drc.getCurrentRuleConfigurationName());
await get('config', () => eda.pcb_Drc.getCurrentRuleConfiguration());
await get('netRules', () => eda.pcb_Drc.getNetRules());
await get('netByNetRules', () => eda.pcb_Drc.getNetByNetRules());
await get('regionRules', () => eda.pcb_Drc.getRegionRules());
await get('netClasses', () => eda.pcb_Drc.getAllNetClasses());
await get('diffPairs', () => eda.pcb_Drc.getAllDifferentialPairs());
return out;"""


def flatten(obj, path=""):
    """(path, number, unit or None) for every numeric leaf. Numeric strings count too ("6", "0.2mm")."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out += flatten(v, f"{path}.{k}" if path else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += flatten(v, f"{path}[{i}]")
    elif isinstance(obj, bool):
        pass
    elif isinstance(obj, (int, float)):
        out.append((path, float(obj), None))
    elif isinstance(obj, str):
        m = re.fullmatch(r"\s*(-?\d+(?:\.\d+)?)\s*(mm|mil)?\s*", obj)
        if m:
            out.append((path, float(m.group(1)), m.group(2)))
    return out


def classify(path):
    p = path.lower()
    if re.search(r"\b(ticket|ruleorder|order|rulestate|state|color|count|version|id|enable[d]?)\b|layer(?!.*(clear|spac|width))", p):
        return None
    if re.search(r"via", p):
        if re.search(r"hole|drill", p):
            return "via_hole"
        if re.search(r"diam|size|outer|width", p):
            return "via_d"
        return None
    if re.search(r"(board|edge|outline)", p) and re.search(r"clear|spac|gap|distance", p):
        return "edge"
    if re.search(r"diff|gap|impedance|length", p):
        return None
    if re.search(r"clear|spac|safe", p):
        return "clearance"
    if re.search(r"track|trace|wire|line", p) and re.search(r"width", p) and not re.search(r"max|default|prefer", p):
        return "track"
    return None


def unit_of(dump, given):
    if given:
        return given
    text = json.dumps(dump.get("config") or {}).lower()
    m = re.search(r'"unit[s]?"\s*:\s*"(mm|mil|inch)"', text)
    return m.group(1) if m else "mil"


def audit(dump, layers=2, fab="jlc", unit=None):
    unit = unit_of(dump, unit)
    scale = {"mil": MIL, "mm": 1.0, "inch": 25.4}[unit]
    found = {}
    for src in ("config", "netRules", "netByNetRules", "regionRules"):
        for path, v, u in flatten(dump.get(src)):
            kind = classify(path)
            if kind and v > 0:
                found.setdefault(kind, []).append((v * ({"mil": MIL, "mm": 1.0}[u] if u else scale), f"{src}.{path}"))
    limits = FAB[fab][4 if layers >= 4 else 2]
    rows = []
    for kind in NAMES:
        if kind not in found:
            rows.append({"kind": kind, "state": "NOT EVALUATED", "value_mm": None, "where": "", "fab_mm": limits[kind],
                         "target_mm": TARGET.get(kind)})
            continue
        v, where = min(found[kind])
        state = "FAIL" if v < limits[kind] - 1e-6 else "WARN" if kind in TARGET and v < TARGET[kind] - 1e-6 else "PASS"
        rows.append({"kind": kind, "state": state, "value_mm": round(v, 4), "where": where, "fab_mm": limits[kind],
                     "target_mm": TARGET.get(kind), "n_values": len(found[kind])})
    warnings = []
    pairs = dump.get("diffPairs") if isinstance(dump.get("diffPairs"), list) else []
    rule_text = json.dumps([dump.get(k) for k in ("netRules", "netByNetRules", "netClasses")], ensure_ascii=False)
    for p in pairs:
        names = [p.get("name"), p.get("positiveNet"), p.get("negativeNet")]
        if not any(n and json.dumps(n, ensure_ascii=False) in rule_text for n in names):
            warnings.append(f"differential pair {p.get('name')} has no net class or net rule naming it "
                            "(set width/gap from the impedance calculator: high-speed-rules.md M4)")
    errors = [f"{k}: {v['error']}" for k, v in dump.items() if isinstance(v, dict) and "error" in v]
    if not dump.get("config") or "error" in (dump.get("config") or {}):
        errors.append("current rule configuration could not be read: every kind is NOT EVALUATED")
    return {"name": dump.get("name"), "unit": unit, "fab": fab, "layers": layers, "rows": rows,
            "warnings": warnings, "errors": errors}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="src", help="saved rules dump")
    ap.add_argument("--save", help="save the raw rules dump")
    ap.add_argument("--layers", type=int, default=2, help="copper layers, picks the fab limits (default 2)")
    ap.add_argument("--fab", choices=FAB, default="jlc")
    ap.add_argument("--unit", choices=("mil", "mm", "inch"), help="unit of values in the rules (default: detect, else mil)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.src:
        with open(a.src, encoding="utf-8") as f:
            d = json.load(f)
        d = d.get("result", d)
    else:
        from eda_exec import execute
        res = execute(JS)
        if not res.get("success"):
            sys.exit(f"Query failed: {str(res)[:500]}")
        d = res["result"]
    if a.save:
        with open(a.save, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
    r = audit(d, a.layers, a.fab, a.unit)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"Rule configuration: {r['name']}   unit read as {r['unit']}   fab {r['fab']} {r['layers']}-layer limits")
        print(f"{'Kind':<22} {'State':<14} {'Loosest mm':>10} {'Fab mm':>7} {'Target':>7}  Where")
        for row in r["rows"]:
            v = "-" if row["value_mm"] is None else f"{row['value_mm']:.3f}"
            t = "-" if row["target_mm"] is None else f"{row['target_mm']:.2f}"
            print(f"{NAMES[row['kind']]:<22} {row['state']:<14} {v:>10} {row['fab_mm']:>7.2f} {t:>7}  {row['where']}")
        for w in r["warnings"]:
            print(f"WARN: {w}")
        for e in r["errors"]:
            print(f"ERROR: {e}")
        print("Put this table in the report next to the DRC result. NOT EVALUATED is not a pass.")
    ok = all(row["state"] == "PASS" for row in r["rows"]) and not r["warnings"] and not r["errors"]
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
