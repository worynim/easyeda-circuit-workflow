#!/usr/bin/env python3
"""Count crossings and total length of the straight connection lines (ratsnest) of the current placement.

Use it to compare placement candidates before routing (pcb-rules.md P16-P18, W21). Nets come from the schematic netlist,
matched to PCB parts by Unique ID, so the result is right even while PCB Designators are stale.

Usage:
  python3 scripts/pcb_ratsnest.py                       # 2-pin signal nets, every net except power/GND names
  python3 scripts/pcb_ratsnest.py --prefix M SR_        # only nets whose names start with these
  python3 scripts/pcb_ratsnest.py --max 0               # exit code 1 if crossings > 0
  python3 scripts/pcb_ratsnest.py --json out.json       # save pads and the crossing list

- Only nets with exactly 2 pins are counted (a straight line between them). Multi-pin nets (buses, power) are skipped.
- A crossing here means two straight lines intersect. It is a placement measure, not a routing result:
  0 means every signal can go without vias on one layer if the corridors allow it.

Read-only. It briefly opens the schematic and returns to the original document.
"""
import argparse
import itertools
import json
import math
import sys

from eda_exec import execute, open_pcb_js, open_sch_js

POWER = ("GND", "VCC", "VDD", "VSS", "VIN", "VBUS", "AGND", "PGND")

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
    return n.startswith(POWER) or (n[:1].isdigit() and "V" in n)   # 5V, 3V3, 12V ...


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
    if a.json:
        json.dump({"summary": s, "segments": segs, "crossings": cross, "pads": pads}, open(a.json, "w"), indent=0)
    if a.max is not None and s["crossings"] > a.max:
        sys.exit(1)


if __name__ == "__main__":
    main()
