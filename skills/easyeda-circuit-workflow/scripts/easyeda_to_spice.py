#!/usr/bin/env python3
"""Convert an EasyEDA Pro (JLCEDA format) netlist JSON → ngspice netlist.

EasyEDA Pro does not export SPICE netlists directly, so this
takes the result of eda.sch_Netlist.getNetlist("JLCEDA") and converts it.

Usage:
  # fetch the current schematic netlist from the bridge, convert + run
  python3 scripts/easyeda_to_spice.py --fetch --vsrc +5V=5 -o sim/out.cir --run
  # convert from a saved netlist file
  python3 scripts/easyeda_to_spice.py netlist.json --vsrc +5V=5 -o sim/out.cir

Supported parts (by Designator prefix):
  R  : resistor (uses Value, e.g. 330Ω, 4.7k)
  D, LED : diode/LED (pin names A/K, see MODELS for models)
  C, L : capacitor/inductor (uses Value)
  others (J, H, U ...) : excluded from simulation and marked as comments
Power: --vsrc NET=voltage puts a DC source between NET and GND. The GND net is node 0.
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Approximate red LED model: Vf ≈ 1.97 V at 9 mA (typical red chip LED Vf range 1.8–2.4 V @20 mA)
MODELS = {
    "LED": ".model LED_RED D(IS=1e-20 N=1.8 RS=5 BV=5 IBV=10u)",
    "D": ".model D_GEN D(IS=1e-14 N=1 RS=0.1)",
}
GROUND_NETS = {"GND", "AGND", "PGND"}
SI = {"p": "p", "n": "n", "u": "u", "µ": "u", "m": "m", "k": "k", "K": "k", "M": "meg", "G": "g"}


RKM = re.compile(r"\s*(\d+)([RpnuµmkKMG])(\d+)\s*(?:[ΩFH]|ohm)?\s*$", re.I)


def spice_value(v):
    """'330Ω', '4.7kΩ', '100nF', '10uH', RKM notation '4K7', '1R5', '2M2' → SPICE value string."""
    m = RKM.match(v or "")
    if m:  # 4K7 = 4.7k, 1R5 = 1.5, 2M2 = 2.2meg (R is only a decimal point)
        unit = m.group(2)
        unit = "" if unit in "Rr" else unit
        return f"{m.group(1)}.{m.group(3)}" + SI.get(unit, SI.get(unit.lower(), ""))
    m = re.match(r"\s*([0-9.]+)\s*([pnuµmkKMG]?)", v or "")
    if not m:
        raise ValueError(f"Cannot parse value: {v!r}")
    return m.group(1) + SI.get(m.group(2), "")


def diode_name(des):
    """SPICE diodes must start with D, so prefix D only when needed (D1 → D1, LED1 → DLED1)."""
    return des if des.upper().startswith("D") else "D" + des


def node(net):
    return "0" if net in GROUND_NETS else re.sub(r"[^A-Za-z0-9_]", "_", net).lstrip("_") or "N"


def convert(netlist, vsrcs, title="EasyEDA export"):
    lines = [f"* {title}"]
    models = set()
    for comp in netlist["components"].values():
        p = comp["props"]
        des = p.get("Designator", "?")
        pins = comp["pinInfoMap"].values()
        by_name = {pin["name"]: node(pin["net"]) for pin in pins}
        by_num = {pin["number"]: node(pin["net"]) for pin in pins}
        prefix = re.match(r"[A-Za-z]+", des).group(0).upper()
        part = p.get("Manufacturer Part", "")
        if prefix in ("R", "C", "L"):
            lines.append(f"{des} {by_num['1']} {by_num['2']} {spice_value(p.get('Value'))} ; {part}")
        elif prefix in ("D", "LED"):
            kind = "LED" if prefix == "LED" or "LED" in p.get("Description", "") else "D"
            models.add(kind)
            model = "LED_RED" if kind == "LED" else "D_GEN"
            # if pin names are not A/K, go by number: pin 2 anode, pin 1 cathode (SOD-123 convention)
            a, k = by_name.get("A", by_num.get("2")), by_name.get("K", by_num.get("1"))
            lines.append(f"{diode_name(des)} {a} {k} {model} ; {part}")
        else:
            nets = ", ".join(f"{k}={v}" for k, v in sorted(by_num.items()))
            lines.append(f"* {des} ({part}) excluded: {nets}")
    for i, (net, volts) in enumerate(vsrcs, 1):
        lines.append(f"VSRC{i} {node(net)} 0 DC {volts}")
    lines += [MODELS[k] for k in sorted(models)]
    return "\n".join(lines) + "\n"


def control_block(netlist, vsrcs):
    """After operating-point analysis, print each part's current and power and the source currents."""
    out = [".control", "op", "print all"]
    for comp in netlist["components"].values():
        des = comp["props"].get("Designator", "")
        prefix = re.match(r"[A-Za-z]+", des).group(0).upper()
        if prefix == "R":
            out.append(f"let i_{des} = @{des}[i]")
            out.append(f"let p_{des} = @{des}[p]")
            out.append(f"print i_{des} p_{des}")
        elif prefix in ("D", "LED"):
            name = diode_name(des)
            out.append(f"let i_{name} = @{name}[id]")
            out.append(f"print i_{name}")
    for i in range(1, len(vsrcs) + 1):
        out.append(f"print -i(VSRC{i})")
    out += [".endc", ".end"]
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("netlist", nargs="?", help="JLCEDA netlist JSON file")
    ap.add_argument("--fetch", action="store_true", help="fetch the current schematic netlist from the bridge")
    ap.add_argument("--page", help="schematic sheet number (from 1) or name to open with --fetch. Fetches that schematic's netlist")
    ap.add_argument("--save-netlist", help="path to save the fetched netlist JSON")
    ap.add_argument("--vsrc", action="append", default=[], help="NET=voltage (e.g. +5V=5)")
    ap.add_argument("-o", "--output", required=True, help="output .cir path")
    ap.add_argument("--run", action="store_true", help="run ngspice -b after converting")
    a = ap.parse_args()

    if a.fetch:
        from eda_exec import execute, open_sch_js
        # the netlist comes back only when a schematic page is active (empty string with a PCB open)
        res = execute(open_sch_js(a.page) + 'return await eda.sch_Netlist.getNetlist("JLCEDA");')
        if not res.get("success"):
            sys.exit(f"Failed to fetch netlist: {res}")
        raw = res["result"]
        if not raw:
            sys.exit("Received an empty netlist. Check that a schematic is open.")
        if a.save_netlist:
            with open(a.save_netlist, "w") as f:
                f.write(raw)
    elif a.netlist:
        raw = open(a.netlist).read()
    else:
        sys.exit("A netlist file or --fetch is required.")

    netlist = json.loads(raw)
    vsrcs = [tuple(s.split("=", 1)) for s in a.vsrc]
    text = convert(netlist, vsrcs, title=f"EasyEDA project {netlist.get('projectId', '')}")
    text += control_block(netlist, vsrcs)
    with open(a.output, "w") as f:
        f.write(text)
    print(f"Wrote: {a.output}")
    if a.run:
        subprocess.run(["ngspice", "-b", a.output], check=True)


if __name__ == "__main__":
    main()
