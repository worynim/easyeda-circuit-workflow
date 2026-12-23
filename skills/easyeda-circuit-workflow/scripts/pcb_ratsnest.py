#!/usr/bin/env python3
"""Count crossings and total length of the straight connection lines (ratsnest) of the current placement.

Use it to compare placement candidates before routing (pcb-rules.md P16-P18, W21). Nets come from the schematic netlist,
matched to PCB parts by Unique ID, so the result is right even while PCB Designators are stale.

Usage:
  python3 scripts/pcb_ratsnest.py                       # 2-pin signal nets, then every signal and power net
  python3 scripts/pcb_ratsnest.py --chain J1 SW1 U2 U5  # is the power path J1 → SW1 → U2 → U5 laid out in one direction?
  python3 scripts/pcb_ratsnest.py --prefix M SR_        # only nets whose names start with these
  python3 scripts/pcb_ratsnest.py --max 0               # exit code 1 if crossings > 0
  python3 scripts/pcb_ratsnest.py --json out.json       # save pads and the crossing list

- First line: nets with exactly 2 pins (a straight line between them). --prefix and --max work on these.
- Second and third line: all signal nets and all power nets (GND left out), multi-pin ones as their shortest tree of
  straight lines. Shared clocks, buses and supplies are usually the hardest nets to route, so compare candidates on
  these lines too (P18).
- --chain lists parts in the order the current flows (P23). For each step it takes the closest pads that share a net,
  prints the hop length, and flags parts where the path turns back. Ratio = path length / straight line start to end.
- A crossing here means two straight lines intersect. It is a placement measure, not a routing result:
  0 means every signal can go without vias on one layer if the corridors allow it.

Read-only. It briefly opens the schematic and returns to the original document.
"""
import argparse
import itertools
import json
import math
import re
import sys

from eda_exec import execute, open_pcb_js, open_sch_js

GROUND = ("GND", "AGND", "DGND", "PGND", "VSS")
POWER = ("VCC", "VDD", "VIN", "VOUT", "VBUS", "VBAT", "VSYS", "VLED", *GROUND)
NOT_SUPPLY = ("_ADC", "_SENSE", "_FB", "_EN", "_PG")   # measuring and control nets named after a rail
TURN_BACK = 120   # degrees between two hops of a chain

DUMP_JS = """
const sch = JSON.parse(await eda.sch_Netlist.getNetlist("JLCEDA") || "{}");
__OPEN_PCB__
const pads = [];
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId()) || [];
  for (const p of pins) pads.push([c.getState_UniqueId ? c.getState_UniqueId() : '', c.getState_Designator(),
    String(p.getState_PadNumber()), p.getState_X(), p.getState_Y()]);
}
if (before && before.uuid && before.uuid !== __pcb.uuid) { try { await eda.dmt_EditorControl.openDocument(before.uuid); } catch (e) {} }
return { sch, pads };
"""


def is_power(net):
    n = net.upper().lstrip("+")
    if n.endswith(NOT_SUPPLY):
        return False
    return n.startswith(POWER) or bool(re.search(r"(^|_)\d+V\d*(_|$)", n))   # 5V, 3V3, 12V, MIC_3V3 ...


def is_ground(net):
    return net.upper().startswith(GROUND)


def tree(points):
    """Shortest tree of straight lines joining all points: [(p, q)]."""
    left, out = list(points[1:]), []
    best = [(math.dist(p, points[0]), points[0]) for p in left]
    while left:
        i = min(range(len(left)), key=lambda k: best[k][0])
        p, (_, q) = left.pop(i), best.pop(i)
        out.append((q, p))
        best = [min(b, (math.dist(r, p), p), key=lambda t: t[0]) for r, b in zip(left, best)]
    return out


def net_trees(pads, nets, power=False):
    """{net: [(p, q)]} for every signal net (or every power net except GND) with 2 or more pads."""
    g = {}
    for uid, _, num, x, y in pads:
        net = nets.get((uid, num), "")
        if net and not is_ground(net) and is_power(net) == power:
            g.setdefault(net, []).append((x, y))
    return {k: tree(v) for k, v in g.items() if len(v) > 1}


def tree_stats(trees, mil_per_mm=39.37):
    segs = [(net, s) for net, ss in trees.items() for s in ss]
    cross = sum(1 for (n, s), (m, t) in itertools.combinations(segs, 2) if n != m and segments_cross(s, t))
    return {"nets": len(trees), "crossings": cross, "length_mm": round(sum(math.dist(*s) for _, s in segs) / mil_per_mm, 1)}


def chain(parts, pads, nets, des, mil_per_mm=39.37):
    """Follow parts in current-flow order. -> {"hops": [...], "back": [part], "ratio": path / straight, "missing": [...]}"""
    by = {}
    for uid, pcb_des, num, x, y in pads:
        net = nets.get((uid, num), "")
        if net and not is_ground(net):
            by.setdefault(des.get(uid) or pcb_des, []).append((net, (x, y)))
    hops, missing = [], []
    for a, b in zip(parts, parts[1:]):
        c = [(math.dist(p, q), n, p, q) for n, p in by.get(a, []) for m, q in by.get(b, []) if n == m]
        if not c:
            missing.append(f"{a} → {b}")
            continue
        d, n, p, q = min(c)
        hops.append({"from": a, "to": b, "net": n, "mm": round(d / mil_per_mm, 1), "a": p, "b": q})
    out = {"hops": hops, "missing": missing, "back": [], "ratio": None}
    if not hops or missing:
        return out
    for h, k in zip(hops, hops[1:]):
        u, v = [(s["b"][0] - s["a"][0], s["b"][1] - s["a"][1]) for s in (h, k)]
        lu, lv = math.hypot(*u), math.hypot(*v)
        if lu and lv and math.degrees(math.acos(max(-1, min(1, (u[0] * v[0] + u[1] * v[1]) / lu / lv)))) > TURN_BACK:
            out["back"].append(h["to"])
    path = sum(math.dist(h["a"], h["b"]) for h in hops) + sum(math.dist(h["b"], k["a"]) for h, k in zip(hops, hops[1:]))
    straight = math.dist(hops[0]["a"], hops[-1]["b"])
    out["ratio"] = round(path / straight, 2) if straight else None
    return out


def sch_map(netlist):
    """{(unique id, pin number): net}, {unique id: designator}"""
    nets, des = {}, {}
    for comp in (netlist.get("components") or {}).values():
        p = comp.get("props") or {}
        uid = p.get("Unique ID") or p.get("UniqueId") or ""
        des[uid] = p.get("Designator", "")
        for pin in (comp.get("pinInfoMap") or {}).values():
            nets[(uid, str(pin.get("number")))] = pin.get("net") or ""
    return nets, des


def two_pin_nets(pads, nets, prefixes=None):
    """pads: [(uid, pcb designator, pin, x, y)] -> {net: [(x, y), (x, y)]} for nets with exactly 2 pins."""
    g = {}
    for uid, _, num, x, y in pads:
        net = nets.get((uid, num), "")
        if not net or is_power(net):
            continue
        if prefixes and not net.startswith(tuple(prefixes)):
            continue
        g.setdefault(net, []).append((x, y))
    return {k: v for k, v in g.items() if len(v) == 2}


def segments_cross(a, b):
    """True if segments a=(p1,p2) and b=(p3,p4) properly intersect (touching ends do not count)."""
    (p1, p2), (p3, p4) = a, b

    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(p1, p2, p3) * o(p1, p2, p4) < 0 and o(p3, p4, p1) * o(p3, p4, p2) < 0


def crossings(segs):
    """segs: {net: (p1, p2)} -> [(net a, net b)]"""
    items = list(segs.items())
    return [(a[0], b[0]) for a, b in itertools.combinations(items, 2) if segments_cross(a[1], b[1])]


def summarize(segs, cross, mil_per_mm=39.37):
    length = sum(math.dist(*v) for v in segs.values()) / mil_per_mm
    straight = sum(1 for (x1, y1), (x2, y2) in segs.values() if abs(x1 - x2) < 1 or abs(y1 - y2) < 1)
    return {"nets": len(segs), "crossings": len(cross), "length_mm": round(length, 1), "straight": straight}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prefix", nargs="*", help="only nets whose names start with these")
    ap.add_argument("--chain", nargs="+", metavar="PART", help="parts in the order the current flows, e.g. J1 SW1 U2 U5")
    ap.add_argument("--max", type=int, help="exit code 1 if crossings exceed this")
    ap.add_argument("--json", help="save pads, segments and crossings to this file")
    ap.add_argument("--page", help="schematic sheet number or name")
    ap.add_argument("--pcb", help="PCB number or name")
    a = ap.parse_args()

    js = ("const before = await eda.dmt_SelectControl.getCurrentDocumentInfo();" + open_sch_js(a.page)
          + DUMP_JS.replace("__OPEN_PCB__", open_pcb_js(a.pcb)))
    res = execute(js, timeout=180)
    if not res.get("success"):
        sys.exit(f"Read failed: {res}")
    nets, des = sch_map(res["result"]["sch"])
    pads = res["result"]["pads"]
    segs = two_pin_nets(pads, nets, a.prefix)
    cross = crossings(segs)
    s = summarize(segs, cross)
    print(f"2-pin signal nets {s['nets']}, crossings {s['crossings']}, straight-line length {s['length_mm']} mm, "
          f"axis-aligned {s['straight']}")
    per = {}
    for x, y in cross:
        per[x] = per.get(x, 0) + 1
        per[y] = per.get(y, 0) + 1
    if per:
        print("Most-crossed nets:", ", ".join(f"{k} {v}" for k, v in sorted(per.items(), key=lambda kv: -kv[1])[:10]))
    sig, pwr = tree_stats(net_trees(pads, nets)), tree_stats(net_trees(pads, nets, power=True))
    for name, t in (("All signal nets", sig), ("Power nets", pwr)):
        print(f"{name} (shortest trees) {t['nets']}, crossings {t['crossings']}, length {t['length_mm']} mm")
    ch = None
    if a.chain:
        ch = chain(a.chain, pads, nets, des)
        print("Chain: " + ", ".join(f"{h['from']} → {h['to']} {h['mm']} mm ({h['net']})" for h in ch["hops"]))
        if ch["missing"]:
            print("  no shared net between: " + ", ".join(ch["missing"]) + " (add the part in between)")
        else:
            print(f"  path / straight line = {ch['ratio']}, turns back at: {', '.join(ch['back']) or 'none'}")
    if a.json:
        json.dump({"summary": s, "signals": sig, "power": pwr, "chain": ch, "segments": segs, "crossings": cross,
                   "pads": pads}, open(a.json, "w"), indent=0)
    if a.max is not None and s["crossings"] > a.max:
        sys.exit(1)


if __name__ == "__main__":
    main()
