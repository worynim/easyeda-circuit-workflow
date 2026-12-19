#!/usr/bin/env python3
"""Compare the schematic netlist before and after an edit, and flag connection changes nobody asked for.

Usage:
  python3 scripts/sch_netlist_diff.py snap review/net_before.json          # before the edit: save the netlist
  ... edit the schematic ...
  python3 scripts/sch_netlist_diff.py diff review/net_before.json --expect U1.5,U1.6,Q2
  python3 scripts/sch_netlist_diff.py diff before.json after.json --expect J1.2   # two saved files

- Compares connections (which pins share a net), not net names: an auto name like `$1N...` that changed by itself is
  shown as a rename, not as a change.
- A pin that joined, left or moved between nets is a change (printed as `U1.5: old net -> new net`).
  `--expect` lists what the edit was meant to touch: `U1.5` (one pin) or
  `Q2` (every pin of the part). Changes outside it are UNEXPECTED and the exit code is 1.
- Joining two nets moves every pin of the smaller one; list those pins (or the parts) in --expect when that was meant.
- Files are raw JLCEDA netlists, the same as `easyeda_to_spice.py --save-netlist` writes, so either can be compared.

Read-only (it opens the schematic sheet to read the netlist).
"""
import argparse
import json
import sys

import outcap
from eda_exec import execute, open_sch_js
from sync_check import sch_pins


def fetch(page=None):
    r = execute(open_sch_js(page) + 'return await eda.sch_Netlist.getNetlist("JLCEDA");')
    if not r.get("success") or not r.get("result"):
        sys.exit(f"Could not read the schematic netlist: {r.get('error') or 'empty result'}")
    return r["result"]


def pin_nets(netlist):
    """{'DES.PIN': net} ("" = no net)."""
    return {f"{d}.{n}": net for (d, n), net in sch_pins(netlist)[0].items()}


def groups(nets):
    """{net name: frozenset of pins} for every named net."""
    out = {}
    for pin, net in nets.items():
        if net:
            out.setdefault(net, set()).add(pin)
    return {n: frozenset(p) for n, p in out.items()}


def _peers(pin, nets, members, skip):
    net = nets.get(pin, "")
    return (members.get(net, frozenset()) - {pin} - skip) if net else frozenset()


def diff(before, after):
    """Changes between two netlists: pins that joined, left or moved between nets, renamed nets, added/removed parts.

    A pin is changed when the pins it shares a net with differ. The smallest such set is found greedily: the pin
    whose peers changed most is taken out first, until every other pin has the same peers before and after. So when
    one pin moves, its old and new neighbours are not reported; when two nets join, the smaller net's pins are.
    changed: [(pin, net before, net after)]; "" means no net (or the part did not exist).
    """
    pb, pa = pin_nets(before), pin_nets(after)
    gb, ga = groups(pb), groups(pa)
    moved = set(pb) ^ set(pa)                        # pins of added or removed parts
    while True:
        delta = {p: len(_peers(p, pb, gb, moved) ^ _peers(p, pa, ga, moved)) for p in pb if p not in moved}
        worst = max(delta, key=lambda p: (delta[p], p), default=None)
        if worst is None or not delta[worst]:
            break
        moved.add(worst)
    renamed = sorted((o, n) for o, op in gb.items() for n, np_ in ga.items() if o != n and op == np_)
    db, da = {p.split(".")[0] for p in pb}, {p.split(".")[0] for p in pa}
    return {"changed": [(p, pb.get(p, ""), pa.get(p, "")) for p in sorted(moved)], "renamed": renamed,
            "parts_added": sorted(da - db), "parts_removed": sorted(db - da)}


def is_expected(pin, expect):
    return pin in expect or pin.split(".")[0] in expect


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snap", help="save the current schematic netlist")
    s.add_argument("out")
    s.add_argument("--page", help="schematic sheet number (from 1) or name")
    d = sub.add_parser("diff", help="compare a saved netlist with the current one (or with a second file)")
    d.add_argument("before")
    d.add_argument("after", nargs="?", help="saved netlist; omitted = read the current schematic")
    d.add_argument("--page", help="schematic sheet number (from 1) or name")
    d.add_argument("--expect", default="", help="pins or parts meant to change, comma separated: U1.5,Q2")
    d.add_argument("--json", action="store_true")
    outcap.add_args(d)
    a = ap.parse_args()

    if a.cmd == "snap":
        raw = fetch(a.page)
        with open(a.out, "w") as f:
            f.write(raw)
        print(f"Saved: {a.out} ({len(groups(pin_nets(json.loads(raw))))} nets)")
        return

    with open(a.before) as f:
        before = json.load(f)
    if a.after:
        with open(a.after) as f:
            after = json.load(f)
    else:
        after = json.loads(fetch(a.page))
    res = diff(before, after)
    expect = {x.strip() for x in a.expect.split(",") if x.strip()}
    unexpected = sorted({p for p, _, _ in res["changed"] if not is_expected(p, expect)}
                        | {d for d in res["parts_added"] + res["parts_removed"] if d not in expect})
    res["unexpected"] = unexpected
    if a.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        lim = outcap.limit_of(a)
        if res["changed"]:
            print(f"Pins whose connection changed: {len(res['changed'])}")
            outcap.print_items([f"{'' if is_expected(p, expect) else 'UNEXPECTED '}{p}: {b or 'no net'} -> {n or 'no net'}"
                                for p, b, n in res["changed"]], lim)
        for key in ("parts_added", "parts_removed"):
            if res[key]:
                print(f"{key.replace('_', ' ').capitalize()}: {', '.join(res[key])}")
        if res["renamed"]:
            print(f"Renamed only (same pins): {len(res['renamed'])}")
            outcap.print_items([f"{o} -> {n}" for o, n in res["renamed"]], lim)
        print(f"{len(res['changed'])} pin change(s), {len(unexpected)} unexpected"
              + (f": {', '.join(unexpected)}" if unexpected else ""))
    sys.exit(1 if unexpected else 0)


if __name__ == "__main__":
    main()
