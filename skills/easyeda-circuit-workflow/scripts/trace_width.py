#!/usr/bin/env python3
"""Minimum PCB track width per IPC-2221.

I = k · ΔT^0.44 · A^0.725  (I: A, ΔT: °C, A: mil², k = 0.048 outer / 0.024 inner)
width[mil] = A / (copper thickness[oz] × 1.378 mil/oz)

design width = max(IPC width(design current = expected max current × margin factor), practical floor)
practical floor: signal 0.25 mm, power/GND 0.4 mm (see references/pcb-rules.md)

Usage:
  python3 scripts/trace_width.py 0.0092 --kind power            # one current (A)
  python3 scripts/trace_width.py --table                          # reference table
"""
import argparse

MIL = 0.0254  # mm
FLOOR_MM = {"signal": 0.25, "power": 0.4}


def ipc2221_width_mm(current_a, dt_c=10.0, oz=1.0, external=True):
    k = 0.048 if external else 0.024
    area_mil2 = (current_a / (k * dt_c ** 0.44)) ** (1 / 0.725)
    return area_mil2 / (oz * 1.378) * MIL


def design_width_mm(i_max_a, kind="signal", margin=2.0, **kw):
    ipc = ipc2221_width_mm(i_max_a * margin, **kw)
    return ipc, max(ipc, FLOOR_MM[kind])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("current", nargs="?", type=float, help="expected max current (A)")
    ap.add_argument("--kind", choices=FLOOR_MM, default="signal")
    ap.add_argument("--margin", type=float, default=2.0)
    ap.add_argument("--dt", type=float, default=10.0, help="allowed temperature rise (°C)")
    ap.add_argument("--oz", type=float, default=1.0)
    ap.add_argument("--internal", action="store_true")
    ap.add_argument("--table", action="store_true")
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
    print(f"design current {a.current * a.margin * 1000:.1f} mA (×{a.margin}) → IPC {ipc:.4f} mm, "
          f"floor {FLOOR_MM[a.kind]} mm → design width {w:.2f} mm")


if __name__ == "__main__":
    main()
