#!/usr/bin/env python3
"""Minimum PCB track width per IPC-2221 (W3), voltage drop, and vias per layer change (W7).

I = k · ΔT^0.44 · A^0.725  (I: A, ΔT: °C, A: mil², k = 0.048 outer / 0.024 inner)
width[mil] = A / (copper thickness[oz] × 1.378 mil/oz)

design width = max(IPC width(design current = expected max current × margin factor),
                   voltage-drop width (with --length-mm and --drop-mv or --drop-pct), practical floor)
practical floor: signal 0.25 mm, power/GND 0.4 mm (see references/pcb-rules.md)

Voltage drop: R = ρ(T) · L / (w · t), ρ = 1.72e-8 Ω·m at 20 °C, +0.393 %/°C; T = --ambient + --dt; t = oz × 35 µm.
  Only this trace is counted. If the return also runs on a trace (no GND plane), pass --return-trace to double the length.
Vias (--vias): plated barrel as a conductor, cross-section π · (hole + plating) · plating, IPC-2221 outer k, ΔT = --dt.
  Assumes --via-hole-mm (0.3), --via-plating-um (18, JLCPCB's typical hole wall), --board-mm (1.6). Gives current per via,
  resistance per via, and how many vias in parallel carry the design current.

Usage:
  python3 scripts/trace_width.py 0.0092 --kind power            # one current (A)
  python3 scripts/trace_width.py 2 --kind power --length-mm 80 --drop-pct 2 --rail 5   # also voltage-drop limit
  python3 scripts/trace_width.py 2 --kind power --vias           # also vias needed at a layer change
  python3 scripts/trace_width.py --table                          # reference table
"""
import argparse
import math

MIL = 0.0254  # mm
FLOOR_MM = {"signal": 0.25, "power": 0.4}


def ipc2221_width_mm(current_a, dt_c=10.0, oz=1.0, external=True):
    k = 0.048 if external else 0.024
    area_mil2 = (current_a / (k * dt_c ** 0.44)) ** (1 / 0.725)
    return area_mil2 / (oz * 1.378) * MIL


def design_width_mm(i_max_a, kind="signal", margin=2.0, **kw):
    ipc = ipc2221_width_mm(i_max_a * margin, **kw)
    return ipc, max(ipc, FLOOR_MM[kind])


RHO20 = 1.72e-8      # Ω·m, annealed copper at 20 °C
ALPHA = 0.00393      # 1/°C
OZ_UM = 35.0         # µm per oz


def rho(temp_c):
    return RHO20 * (1 + ALPHA * (temp_c - 20))


def trace_resistance_ohm(width_mm, length_mm, oz=1.0, temp_c=20.0):
    return rho(temp_c) * (length_mm * 1e-3) / (width_mm * 1e-3 * oz * OZ_UM * 1e-6)


def drop_width_mm(current_a, length_mm, max_drop_v, oz=1.0, temp_c=20.0):
    """Narrowest width whose drop at current_a over length_mm stays within max_drop_v."""
    return rho(temp_c) * (length_mm * 1e-3) * current_a / (max_drop_v * oz * OZ_UM * 1e-6) * 1e3


def via_capacity(hole_mm=0.3, plating_um=18.0, board_mm=1.6, dt_c=10.0, temp_c=20.0):
    """(current per via A, resistance per via Ω) for a plated through via."""
    t = plating_um * 1e-3
    area_mm2 = math.pi * (hole_mm + t) * t
    area_mil2 = area_mm2 / (MIL * MIL)
    i = 0.048 * dt_c ** 0.44 * area_mil2 ** 0.725
    r = rho(temp_c) * (board_mm * 1e-3) / (area_mm2 * 1e-6)
    return i, r


def vias_needed(current_a, **kw):
    i, _ = via_capacity(**kw)
    return max(1, math.ceil(current_a / i))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("current", nargs="?", type=float, help="expected max current (A)")
    ap.add_argument("--kind", choices=FLOOR_MM, default="signal")
    ap.add_argument("--margin", type=float, default=2.0)
    ap.add_argument("--dt", type=float, default=10.0, help="allowed temperature rise (°C)")
    ap.add_argument("--oz", type=float, default=1.0)
    ap.add_argument("--internal", action="store_true")
    ap.add_argument("--table", action="store_true")
    ap.add_argument("--length-mm", type=float, help="trace length for the voltage-drop check")
    ap.add_argument("--drop-mv", type=float, help="allowed drop on this trace (mV)")
    ap.add_argument("--drop-pct", type=float, help="allowed drop as %% of --rail")
    ap.add_argument("--rail", type=float, help="rail voltage (V), for --drop-pct")
    ap.add_argument("--return-trace", action="store_true", help="return current also runs on a trace: double the length")
    ap.add_argument("--ambient", type=float, default=25.0, help="board ambient (°C); copper runs at ambient + dt")
    ap.add_argument("--vias", action="store_true", help="also print vias needed for this current")
    ap.add_argument("--via-hole-mm", type=float, default=0.3)
    ap.add_argument("--via-plating-um", type=float, default=18.0)
    ap.add_argument("--board-mm", type=float, default=1.6)
    a = ap.parse_args()
    kw = dict(dt_c=a.dt, oz=a.oz, external=not a.internal)
    if a.table:
        print(f"IPC-2221 {'inner' if a.internal else 'outer'} {a.oz}oz ΔT={a.dt}°C")
        for i in (0.1, 0.25, 0.5, 1, 2, 3, 5):
            print(f"  {i:>5} A → {ipc2221_width_mm(i, **kw):.3f} mm")
        return
    if a.current is None:
        ap.error("a current or --table is required")
    ipc, w = design_width_mm(a.current, a.kind, a.margin, **kw)
    i_d = a.current * a.margin
    temp = a.ambient + a.dt
    print(f"design current {i_d * 1000:.1f} mA (×{a.margin}) → IPC {ipc:.4f} mm, floor {FLOOR_MM[a.kind]} mm")
    if a.length_mm:
        length = a.length_mm * (2 if a.return_trace else 1)
        max_v = a.drop_mv / 1000 if a.drop_mv else (a.rail * a.drop_pct / 100 if a.drop_pct and a.rail else None)
        if a.drop_pct and not a.rail:
            ap.error("--drop-pct needs --rail")
        if max_v:
            wd = drop_width_mm(i_d, length, max_v, a.oz, temp)
            print(f"voltage drop ≤ {max_v * 1000:.0f} mV over {length:.0f} mm{' (with return)' if a.return_trace else ''} "
                  f"at {temp:.0f} °C → width ≥ {wd:.3f} mm")
            if wd > w:
                print("  voltage drop sets the width, not heating")
            w = max(w, wd)
        r = trace_resistance_ohm(w, length, a.oz, temp)
        print(f"at {w:.2f} mm: R = {r * 1000:.1f} mΩ, drop = {r * i_d * 1000:.1f} mV at {i_d:.3f} A"
              + (f" ({r * i_d / a.rail * 100:.2f} % of {a.rail} V)" if a.rail else ""))
    print(f"→ design width {w:.2f} mm ({a.oz} oz {'inner' if a.internal else 'outer'}, ΔT {a.dt} °C)")
    if a.vias:
        iv, rv = via_capacity(a.via_hole_mm, a.via_plating_um, a.board_mm, a.dt, temp)
        n = vias_needed(i_d, hole_mm=a.via_hole_mm, plating_um=a.via_plating_um, board_mm=a.board_mm, dt_c=a.dt, temp_c=temp)
        print(f"via {a.via_hole_mm} mm hole, {a.via_plating_um:.0f} µm plating, {a.board_mm} mm board: "
              f"{iv:.2f} A and {rv * 1000:.2f} mΩ each → {n} via(s) for {i_d:.3f} A (W7: use at least 2 on power paths)")


if __name__ == "__main__":
    main()
