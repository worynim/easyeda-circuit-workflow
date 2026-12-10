#!/usr/bin/env python3
"""EasyEDA Pro(JLCEDA 형식) 넷리스트 JSON → ngspice 넷리스트 변환.

EasyEDA Pro는 SPICE 넷리스트를 직접 내보내지 않으므로
eda.sch_Netlist.getNetlist("JLCEDA") 결과를 받아 변환한다.

사용법:
  # 브릿지에서 현재 회로도 넷리스트를 받아 변환 + 실행
  python3 scripts/easyeda_to_spice.py --fetch --vsrc +5V=5 -o sim/out.cir --run
  # 저장된 넷리스트 파일로 변환
  python3 scripts/easyeda_to_spice.py netlist.json --vsrc +5V=5 -o sim/out.cir

지원 소자 (Designator 접두어 기준):
  R  : 저항 (Value 사용, 예 330Ω, 4.7k)
  D, LED : 다이오드/LED (핀 이름 A/K, 모델은 MODELS 참고)
  C, L : 커패시터/인덕터 (Value 사용)
  그 외(J, H, U ...) : 시뮬레이션에서 제외하고 주석으로 표시
전원: --vsrc NET=전압 으로 NET과 GND 사이에 DC 전원을 넣는다. GND 넷은 노드 0.
"""
import argparse
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 적색 LED 근사 모델: 9 mA에서 Vf ≈ 1.97 V (일반 적색 칩 LED Vf 1.8~2.4 V @20 mA 범위)
MODELS = {
    "LED": ".model LED_RED D(IS=1e-20 N=1.8 RS=5 BV=5 IBV=10u)",
    "D": ".model D_GEN D(IS=1e-14 N=1 RS=0.1)",
}
GROUND_NETS = {"GND", "AGND", "PGND"}
SI = {"p": "p", "n": "n", "u": "u", "µ": "u", "m": "m", "k": "k", "K": "k", "M": "meg", "G": "g"}


RKM = re.compile(r"\s*(\d+)([RpnuµmkKMG])(\d+)\s*(?:[ΩFH]|ohm)?\s*$", re.I)


def spice_value(v):
    """'330Ω', '4.7kΩ', '100nF', '10uH', RKM 표기 '4K7', '1R5', '2M2' → SPICE 값 문자열."""
    m = RKM.match(v or "")
    if m:  # 4K7 = 4.7k, 1R5 = 1.5, 2M2 = 2.2meg (R은 소수점만)
        unit = m.group(2)
        unit = "" if unit in "Rr" else unit
        return f"{m.group(1)}.{m.group(3)}" + SI.get(unit, SI.get(unit.lower(), ""))
    m = re.match(r"\s*([0-9.]+)\s*([pnuµmkKMG]?)", v or "")
    if not m:
        raise ValueError(f"값을 해석할 수 없음: {v!r}")
    return m.group(1) + SI.get(m.group(2), "")


def diode_name(des):
    """SPICE 다이오드는 D로 시작해야 하므로 필요할 때만 D를 붙인다 (D1 → D1, LED1 → DLED1)."""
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
            # 핀 이름이 A/K가 아니면 번호로: 2번 애노드, 1번 캐소드 (SOD-123 관례)
            a, k = by_name.get("A", by_num.get("2")), by_name.get("K", by_num.get("1"))
            lines.append(f"{diode_name(des)} {a} {k} {model} ; {part}")
        else:
            nets = ", ".join(f"{k}={v}" for k, v in sorted(by_num.items()))
            lines.append(f"* {des} ({part}) 제외: {nets}")
    for i, (net, volts) in enumerate(vsrcs, 1):
        lines.append(f"VSRC{i} {node(net)} 0 DC {volts}")
    lines += [MODELS[k] for k in sorted(models)]
    return "\n".join(lines) + "\n"


def control_block(netlist, vsrcs):
    """동작점 해석 후 각 소자 전류·전력과 전원 전류를 출력한다."""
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
    ap.add_argument("netlist", nargs="?", help="JLCEDA 넷리스트 JSON 파일")
    ap.add_argument("--fetch", action="store_true", help="브릿지에서 현재 회로도 넷리스트를 받아온다")
    ap.add_argument("--save-netlist", help="받아온 넷리스트 JSON 저장 경로")
    ap.add_argument("--vsrc", action="append", default=[], help="NET=전압 (예: +5V=5)")
    ap.add_argument("-o", "--output", required=True, help="출력 .cir 경로")
    ap.add_argument("--run", action="store_true", help="변환 후 ngspice -b 실행")
    a = ap.parse_args()

    if a.fetch:
        from eda_exec import execute
        # 회로도 페이지가 활성 상태여야 넷리스트가 나온다 (PCB가 열려 있으면 빈 문자열)
        res = execute(
            "const pg = (await eda.dmt_Schematic.getAllSchematicPagesInfo())[0];"
            "await eda.dmt_EditorControl.openDocument(pg.uuid);"
            'return await eda.sch_Netlist.getNetlist("JLCEDA");'
        )
        if not res.get("success"):
            sys.exit(f"넷리스트 가져오기 실패: {res}")
        raw = res["result"]
        if not raw:
            sys.exit("빈 넷리스트를 받았습니다. 회로도가 열려 있는지 확인하세요.")
        if a.save_netlist:
            with open(a.save_netlist, "w") as f:
                f.write(raw)
    elif a.netlist:
        raw = open(a.netlist).read()
    else:
        sys.exit("netlist 파일 또는 --fetch 가 필요합니다.")

    netlist = json.loads(raw)
    vsrcs = [tuple(s.split("=", 1)) for s in a.vsrc]
    text = convert(netlist, vsrcs, title=f"EasyEDA project {netlist.get('projectId', '')}")
    text += control_block(netlist, vsrcs)
    with open(a.output, "w") as f:
        f.write(text)
    print(f"작성: {a.output}")
    if a.run:
        subprocess.run(["ngspice", "-b", a.output], check=True)


if __name__ == "__main__":
    main()
