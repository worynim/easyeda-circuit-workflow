#!/usr/bin/env python3
"""Compare the schematic netlist with PCB pad nets. Use before and after importChanges (references/api-pitfalls.md).

Usage:
  python3 scripts/sync_check.py           # print differences. Exit code 1 if there are differences
  python3 scripts/sync_check.py --json
  python3 scripts/sync_check.py --page 1 --pcb 2   # with several schematics/PCBs (number or name, eda_exec.py --docs)

- Before applying: see what will change. After applying: there must be 0 differences.
- If the same Designator appears in both "not on PCB" and "only on PCB", the schematic and PCB Unique IDs differ
  and importChanges silently skipped that part.
- If the same pins are grouped together, the connection is the same even when net names differ. Nets that differ only in name are shown separately
  (nets not named in the schematic get auto names starting with `$` on the PCB).
- Parts excluded in the schematic with addIntoPcb:false may appear under "not on PCB". Check whether that is intended.

Read-only. It briefly opens the schematic and returns to the original document.
"""
import argparse
import json
import sys

from eda_exec import execute, open_pcb_js, open_sch_js

DUMP_JS = """
const sch = JSON.parse(await eda.sch_Netlist.getNetlist("JLCEDA") || "{}");
__OPEN_PCB__
const pcbInfo = __pcb;
const pcb = [];
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId()) || [];
  pcb.push({ des: c.getState_Designator(),
    uid: c.getState_UniqueId ? c.getState_UniqueId() : null,
    pins: pins.map(p => [String(p.getState_PadNumber()), p.getState_Net() || ""]) });
}
if (before && before.uuid && before.uuid !== pcbInfo.uuid) { try { await eda.dmt_EditorControl.openDocument(before.uuid); } catch (e) {} }
return { sch, pcb };
"""


def sch_pins(netlist):
    """Schematic: {(des, pin number): net}, {des: unique id}"""
    pins, uids = {}, {}
    for comp in (netlist.get("components") or {}).values():
        p = comp.get("props") or {}
        des = p.get("Designator")
        if not des:
            continue
        uids[des] = p.get("Unique ID") or p.get("UniqueId") or ""
        for pin in (comp.get("pinInfoMap") or {}).values():
            pins[(des, str(pin.get("number")))] = pin.get("net") or ""
    return pins, uids


def pcb_pins(pcb):
    pins, uids = {}, {}
    for c in pcb:
        des = c.get("des")
        if not des:
            continue
        uids[des] = c.get("uid") or ""
        for num, net in c.get("pins", []):
            pins[(des, str(num))] = net
    return pins, uids


def groups(pins):
    """Net name → pin group. Pins without a name (unconnected) are left out."""
    g = {}
    for k, net in pins.items():
        if net:
            g.setdefault(net, set()).add(k)
    return g


def compare(sch, pcb):
    sp, su = sch_pins(sch)
    pp, pu = pcb_pins(pcb)
    sdes, pdes = set(su), set(pu)
    out = {
        "missing_on_pcb": sorted(sdes - pdes),
        "only_on_pcb": sorted(pdes - sdes),
        "uid_mismatch": sorted(d for d in sdes & pdes if su[d] and pu[d] and su[d] != pu[d]),
        "pin_diff": [],
        "renamed_nets": [],
        "connection_diff": [],
    }
    common = sdes & pdes
    for k in sorted(set(sp) | set(pp)):
        if k[0] not in common:
            continue
        if (k in sp) != (k in pp):
            out["pin_diff"].append({"pin": f"{k[0]}.{k[1]}", "sch": sp.get(k), "pcb": pp.get(k)})

    # connection comparison: look only at pins of common parts, and compare by pin groups instead of net names
    sg = {n: {k for k in s if k[0] in common} for n, s in groups(sp).items()}
    pg = {n: {k for k in s if k[0] in common} for n, s in groups(pp).items()}
    sg = {n: frozenset(s) for n, s in sg.items() if s}
    pg = {n: frozenset(s) for n, s in pg.items() if s}
    by_set_p = {s: n for n, s in pg.items()}
    matched_p = set()
    for n, s in sorted(sg.items()):
        if s in by_set_p:
            matched_p.add(by_set_p[s])
            if by_set_p[s] != n:
                out["renamed_nets"].append({"sch": n, "pcb": by_set_p[s]})
        else:
            pcb_nets = sorted({pp.get(k, "") or "(unconnected)" for k in s})
            out["connection_diff"].append({"sch_net": n, "pins": sorted(f"{d}.{p}" for d, p in s), "pcb_nets": pcb_nets})
    for n, s in sorted(pg.items()):
        if n not in matched_p and not any(s == t for t in sg.values()):
            sch_nets = sorted({sp.get(k, "") or "(unconnected)" for k in s})
            out["connection_diff"].append({"pcb_net": n, "pins": sorted(f"{d}.{p}" for d, p in s), "sch_nets": sch_nets})
    return out


def report(out):
    both = sorted(set(out["missing_on_pcb"]) & set(out["only_on_pcb"]))
    lines = []
    if out["missing_on_pcb"]:
        lines.append(f"Not on PCB (schematic only): {', '.join(out['missing_on_pcb'])}")
    if out["only_on_pcb"]:
        lines.append(f"Only on PCB: {', '.join(out['only_on_pcb'])}")
    if both:
        lines.append(f"  → suspected Unique ID mismatch (skipped by importChanges): {', '.join(both)}")
    if out["uid_mismatch"]:
        lines.append(f"Unique ID differs: {', '.join(out['uid_mismatch'])}")
    for d in out["pin_diff"]:
        lines.append(f"Pin differs {d['pin']}: schematic {d['sch']!r} / PCB {d['pcb']!r}")
    for d in out["connection_diff"]:
        if "sch_net" in d:
            lines.append(f"Connection differs: schematic net {d['sch_net']} {d['pins']} → PCB nets {d['pcb_nets']}")
        else:
            lines.append(f"Connection differs: PCB net {d['pcb_net']} {d['pins']} → schematic nets {d['sch_nets']}")
    for d in out["renamed_nets"]:
        lines.append(f"Name only differs: schematic {d['sch']} = PCB {d['pcb']}")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--page", help="schematic sheet number (from 1) or name. Uses the netlist of the schematic that sheet belongs to")
    ap.add_argument("--pcb", help="PCB number (from 1) or name")
    a = ap.parse_args()
    js = ("const before = await eda.dmt_SelectControl.getCurrentDocumentInfo();" + open_sch_js(a.page)
          + DUMP_JS.replace("__OPEN_PCB__", open_pcb_js(a.pcb)))
    res = execute(js)
    if not res.get("success"):
        sys.exit(f"Query failed: {str(res)[:500]}")
    data = res["result"]
    if not data.get("sch"):
        sys.exit("Could not read the schematic netlist (empty result).")
    out = compare(data["sch"], data["pcb"])
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        lines = report(out)
        for l in lines:
            print(l)
        n = sum(len(out[k]) for k in ("missing_on_pcb", "only_on_pcb", "uid_mismatch", "pin_diff", "connection_diff"))
        print(f"{n} difference(s) ({len(out['renamed_nets'])} nets that differ only in name are not counted)")
    bad = any(out[k] for k in ("missing_on_pcb", "only_on_pcb", "uid_mismatch", "pin_diff", "connection_diff"))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
