#!/usr/bin/env python3
"""Small design calculators (D7 resistors and dividers, D14 LDO heat, D16 derating, P13 crystal load caps). Each prints its inputs, formula and result so the
numbers can be quoted in a report or a schematic comment.

Values are starting points; datasheet limits take precedence. Trace width has
its own script (trace_width.py).

Usage:
  python3 scripts/design_calc.py crystal --cl 12 --cs 3          # load caps, pF
  python3 scripts/design_calc.py ldo --vin 5 --vout 3.3 --iout 0.3 --theta-ja 90 --ta 40
  python3 scripts/design_calc.py divider --vin 4.2 --r1 100k --r2 100k
  python3 scripts/design_calc.py led --vs 3.3 --vf 2.0 --i 0.005
  python3 scripts/design_calc.py buck --vin 12 --vout 5 --iout 1 --fsw 500k
  python3 scripts/design_calc.py derate --kind cap-voltage --actual 5 --rated 10
"""
import argparse
import re
import sys

SUFFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3,
          "k": 1e3, "K": 1e3, "M": 1e6, "meg": 1e6}

# Default derating limits (fraction of rating). Conservative starting points,
# derived from NASA PD-ED-1201 / common practice; a product's own rules win.
DERATE = {
    "cap-voltage": 0.6,     # ceramic/electrolytic applied voltage vs rating
    "res-power": 0.6,       # resistor dissipation vs rating
    "semi-power": 0.5,      # transistor/diode/IC dissipation vs rating
    "semi-voltage": 0.75,   # transistor/diode voltage vs rating
    "current": 0.8,         # connector/fuse/inductor/regulator current vs rating
}


def num(text):
    """Parse 10k, 4.7u, 500k, 2M2, 1.5 into a float."""
    s = str(text).strip().replace("Ω", "").replace("ohm", "")
    m = re.fullmatch(r"(\d+)([pnuµmkKM])(\d+)", s)
    if m:  # RKM style: 4k7, 2M2
        return float(f"{m.group(1)}.{m.group(3)}") * SUFFIX[m.group(2)]
    m = re.fullmatch(r"([0-9.]+(?:[eE][-+]?\d+)?)(meg|[pnuµmkKM])?", s)
    if not m:
        raise ValueError(f"cannot parse number: {text}")
    return float(m.group(1)) * (SUFFIX[m.group(2)] if m.group(2) else 1.0)


def crystal_caps(cl_pf, cs_pf):
    return 2.0 * (cl_pf - cs_pf)


def ldo_power(vin, vout, iout, iq=0.0):
    return (vin - vout) * iout + vin * iq


def junction_temp(ta, p, theta_ja):
    return ta + p * theta_ja


def divider(vin, r1, r2):
    vout = vin * r2 / (r1 + r2)
    i = vin / (r1 + r2)
    return vout, i, i * i * r1, i * i * r2


def led_resistor(vs, vf, i):
    r = (vs - vf) / i
    return r, i * i * r


def buck_inductor(vin, vout, iout, fsw, ripple_ratio=0.3):
    duty = vout / vin
    di = ripple_ratio * iout
    l = (vin - vout) * duty / (fsw * di)
    return duty, di, l, iout + di / 2


def derate_ratio(actual, rated):
    return actual / rated


def _eng(v, unit):
    for f, p in ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p")):
        if abs(v) >= f:
            return f"{v / f:.3g} {p}{unit}"
    return f"{v:.3g} {unit}"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("crystal", help="crystal load capacitors (ST AN2867)")
    s.add_argument("--cl", type=float, required=True, help="crystal CL from datasheet, pF")
    s.add_argument("--cs", type=float, default=3.0, help="stray capacitance, pF (usually 2-5)")

    s = sub.add_parser("ldo", help="linear regulator dissipation and junction temperature")
    s.add_argument("--vin", type=num, required=True)
    s.add_argument("--vout", type=num, required=True)
    s.add_argument("--iout", type=num, required=True, help="A")
    s.add_argument("--iq", type=num, default=0.0, help="quiescent current, A")
    s.add_argument("--theta-ja", type=float, help="°C/W (datasheet, worse on small boards)")
    s.add_argument("--ta", type=float, default=40.0, help="ambient °C")
    s.add_argument("--tj-max", type=float, default=125.0)

    s = sub.add_parser("divider", help="resistive divider")
    s.add_argument("--vin", type=num, required=True)
    s.add_argument("--r1", type=num, required=True, help="top resistor")
    s.add_argument("--r2", type=num, required=True, help="bottom resistor")

    s = sub.add_parser("led", help="LED current-limit resistor")
    s.add_argument("--vs", type=num, required=True)
    s.add_argument("--vf", type=num, required=True)
    s.add_argument("--i", type=num, required=True, help="A")

    s = sub.add_parser("buck", help="buck inductor starting value")
    s.add_argument("--vin", type=num, required=True, help="use max Vin")
    s.add_argument("--vout", type=num, required=True)
    s.add_argument("--iout", type=num, required=True)
    s.add_argument("--fsw", type=num, required=True, help="Hz, e.g. 500k")
    s.add_argument("--ripple-ratio", type=float, default=0.3)

    s = sub.add_parser("derate", help="usage vs rating")
    s.add_argument("--kind", choices=sorted(DERATE), required=True)
    s.add_argument("--actual", type=num, required=True)
    s.add_argument("--rated", type=num, required=True)
    s.add_argument("--limit", type=float, help="override limit, fraction (e.g. 0.5)")

    a = p.parse_args(argv)
    ok = True

    if a.cmd == "crystal":
        c = crystal_caps(a.cl, a.cs)
        print(f"C1 = C2 = 2 × (CL − Cs) = 2 × ({a.cl} − {a.cs}) = {c:.1f} pF")
        print("Pick the nearest E12 C0G/NP0 value. Check the MCU's gain margin note if the datasheet gives one.")
        ok = c > 0
        if not ok:
            print("WARNING: result ≤ 0, recheck CL and Cs")
    elif a.cmd == "ldo":
        pw = ldo_power(a.vin, a.vout, a.iout, a.iq)
        print(f"P = (Vin − Vout) × Iout + Vin × Iq = ({a.vin} − {a.vout}) × {a.iout} + {a.vin} × {a.iq} = {pw:.3f} W")
        if a.theta_ja is not None:
            tj = junction_temp(a.ta, pw, a.theta_ja)
            ok = tj <= a.tj_max
            print(f"TJ = TA + P × θJA = {a.ta} + {pw:.3f} × {a.theta_ja} = {tj:.1f} °C (max {a.tj_max}) -> {'OK' if ok else 'OVER'}")
        print("Also check dropout at min Vin, output-C type/ESR range for stability, and PSRR at the noise frequency.")
    elif a.cmd == "divider":
        vout, i, p1, p2 = divider(a.vin, a.r1, a.r2)
        print(f"Vout = Vin × R2 / (R1 + R2) = {vout:.4g} V, divider current {_eng(i, 'A')}")
        print(f"P_R1 = {_eng(p1, 'W')}, P_R2 = {_eng(p2, 'W')}")
        print("If Vout feeds an ADC, compare the divider impedance with the ADC's source-impedance limit (add a C at the pin if needed).")
    elif a.cmd == "led":
        r, pr = led_resistor(a.vs, a.vf, a.i)
        print(f"R = (Vs − Vf) / I = ({a.vs} − {a.vf}) / {a.i} = {_eng(r, 'Ω')}, P_R = {_eng(pr, 'W')}")
        print("Round up to the next E24 value; check P_R against the derating limit (res-power 60%).")
    elif a.cmd == "buck":
        duty, di, l, ipk = buck_inductor(a.vin, a.vout, a.iout, a.fsw, a.ripple_ratio)
        print(f"D = Vout / Vin = {duty:.3f}, ΔI = {a.ripple_ratio} × Iout = {di:.3f} A")
        print(f"L = (Vin − Vout) × D / (fsw × ΔI) = {_eng(l, 'H')}")
        print(f"I_peak = Iout + ΔI/2 = {ipk:.3f} A; choose Isat ≥ {ipk * 1.3:.2f}–{ipk * 1.4:.2f} A (30–40% margin)")
        print("The regulator datasheet's recommended L range takes precedence.")
    elif a.cmd == "derate":
        lim = a.limit if a.limit is not None else DERATE[a.kind]
        r = derate_ratio(a.actual, a.rated)
        ok = r <= lim
        print(f"{a.kind}: {a.actual} / {a.rated} = {r * 100:.0f}% of rating, limit {lim * 100:.0f}% -> {'OK' if ok else 'OVER'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
