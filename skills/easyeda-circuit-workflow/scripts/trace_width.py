#!/usr/bin/env python3
"""IPC-2221 기준 PCB 트랙 최소 폭 계산.

I = k · ΔT^0.44 · A^0.725  (I: A, ΔT: °C, A: mil², k = 0.048 외층 / 0.024 내층)
폭[mil] = A / (구리 두께[oz] × 1.378 mil/oz)

설계 폭 = max(IPC 계산 폭(설계 전류 = 예상 최대 전류 × 여유배수), 실무 하한)
실무 하한: 신호 0.25 mm, 전원/GND 0.4 mm (references/pcb-rules.md 참고)

사용법:
  python3 scripts/trace_width.py 0.0092 --kind power            # 전류(A) 하나
  python3 scripts/trace_width.py --table                          # 참고표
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
    ap.add_argument("current", nargs="?", type=float, help="예상 최대 전류 (A)")
    ap.add_argument("--kind", choices=FLOOR_MM, default="signal")
    ap.add_argument("--margin", type=float, default=2.0)
    ap.add_argument("--dt", type=float, default=10.0, help="허용 온도 상승 (°C)")
    ap.add_argument("--oz", type=float, default=1.0)
    ap.add_argument("--internal", action="store_true")
    ap.add_argument("--table", action="store_true")
    a = ap.parse_args()
    kw = dict(dt_c=a.dt, oz=a.oz, external=not a.internal)
    if a.table:
        print(f"IPC-2221 {'내층' if a.internal else '외층'} {a.oz}oz ΔT={a.dt}°C")
        for i in (0.1, 0.25, 0.5, 1, 2, 3, 5):
            print(f"  {i:>5} A → {ipc2221_width_mm(i, **kw):.3f} mm")
        return
    if a.current is None:
        ap.error("전류 또는 --table 이 필요합니다")
    ipc, w = design_width_mm(a.current, a.kind, a.margin, **kw)
    print(f"설계 전류 {a.current * a.margin * 1000:.1f} mA (×{a.margin}) → IPC {ipc:.4f} mm, "
          f"하한 {FLOOR_MM[a.kind]} mm → 설계 폭 {w:.2f} mm")


if __name__ == "__main__":
    main()
