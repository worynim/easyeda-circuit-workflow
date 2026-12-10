#!/usr/bin/env python3
"""AI_ChatBot_Board 계획 배선 v8: 사람이 정한 경로(꺾는 점 목록)를 검사해 route_out.json 으로 낸다.

자동 라우터(route.py) 대신 쓴다. v8 규칙 (사용자 리뷰 반영):
- 신호선은 부품이 많은 아랫면에만. 윗면은 GND 면을 넓게 유지하고, 엇갈림은 비아로 짧게 넘는다
- 신호선(I2S_WS·BCLK)은 왼쪽 가장자리, MIC_SD·BTN·AMP_DIN은 오른쪽 가장자리로 돌려 전원선과 엇갈리지 않게 한다
- SMD 사각 패드에는 45°로 들어가지 않는다(패드 축 방향으로 곧게). 스루홀 패드는 사각이어도 예외. 모든 선분은 0°/45°/90°
- 윗면 선: 배터리선(가장자리를 따라), U3 패드 출구, 비아로 넘는 짧은 구간(3V3, VSYS→M1.7, AMP_DIN, BTN 스위치 입구)
검사: 다른 넷 구리와 간격 CLR, 보드 외곽 EDGE, U3·SW2 몸체 아래 윗면 금지, 비아-패드 간격.
단위 mil, y는 위쪽 +. 층 1 윗면, 2 아랫면.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from route import Copper, load_pads, edge_ok, in_keepout, CLR, VIA_D, VIA_PAD_GAP, MM  # noqa: E402

T, B = 1, 2
MAIN, AMP, PWR, SIG = 0.6 * MM, 0.5 * MM, 0.4 * MM, 0.25 * MM

# (넷, 층, 폭, [점...])  첫 점·끝 점은 패드 중심 또는 비아
# U1 핀(회로도 v8): 1 WS(GPIO5), 2 BCLK(GPIO6), 9 MIC_SD(GPIO0), 10 BTN(GPIO1), 12 AMP_DIN(GPIO3), 13 ADC(GPIO4)
ROUTES = [
    # --- 배터리 (윗면, 왼쪽·아래 가장자리를 따라). 위쪽 패드(BAT-)가 바깥 줄 ---
    ("BAT-", T, MAIN, [(343.5, 1802.8), (68, 1802.8), (28, 1762.8), (28, 510), (68, 470), (894.3, 470), (934.3, 510), (934.3, 590.6)]),
    # BAT+는 M1.1 옆을 M1.1-M1.2 사이로 비켜 가고, J1.2 위로 돌아 J1.1에 위에서 곧게 들어간다
    ("BAT+", T, MAIN, [(343.5, 1527.2), (100, 1527.2), (60, 1487.2), (60, 1228), (143.7, 1144.3), (143.7, 1060.5),
                       (60, 976.8), (60, 550), (100, 510), (830, 510), (870, 550), (870, 640), (910, 680),
                       (994.3, 680), (1034.3, 640), (1034.3, 590.6)]),
    # --- BAT_OUT: U3.1 아래로 비아 2개 → 아랫면 y=1181 동쪽 → SW1.2 (서쪽에서) ---
    ("BAT_OUT", T, MAIN, [(300, 1427.2), (300, 1365)]),
    ("BAT_OUT", T, MAIN, [(338, 1427.2), (338, 1365)]),
    ("BAT_OUT", B, MAIN, [(300, 1365), (338, 1365), (338, 1221.1), (378, 1181.1), (1023.6, 1181.1)]),
    # --- VSYS (아랫면 y=1240 줄기): D1.2 → 줄기 → C3·C1 → SW1.3. R1은 가지 ---
    ("VSYS", B, MAIN, [(374.5, 1540), (374.5, 1270), (404.5, 1240), (984, 1240), (1023.6, 1279.6)]),
    ("VSYS", B, MAIN, [(880, 1240), (880, 1290)]),
    ("VSYS", B, MAIN, [(760, 1240), (760, 1290)]),
    ("VSYS", B, PWR, [(540.6, 1240), (540.6, 1340)]),
    # M1.7: BAT_OUT 줄을 윗면으로 짧게 넘는다 (비아 2개 병렬)
    ("VSYS", B, AMP, [(693.7, 1240), (693.7, 1290)]),
    ("VSYS", T, AMP, [(693.7, 1290), (693.7, 1102.4)]),
    # --- 5V: U1.16 → D1.1 (아랫면 직선) ---
    ("5V", B, MAIN, [(240.6, 1629.1), (240.6, 1540)]),
    # --- VBAT_ADC: U1.13 → R2.1 → C2.1 → R1.2 (아랫면 직선) ---
    ("VBAT_ADC", B, SIG, [(540.6, 1629.1), (540.6, 1399.4)]),
    # --- 3V3: U1.14 → 아래로, VSYS·BAT_OUT 줄을 윗면으로 넘어 M1.4-M1.5 사이 → MIC1.5 (서쪽에서) ---
    ("3V3", B, PWR, [(440.6, 1629.1), (440.6, 1290)]),
    ("3V3", T, PWR, [(440.6, 1290), (440.6, 1145)]),
    ("3V3", B, PWR, [(440.6, 1145), (440.6, 830.6), (483.8, 787.4), (544.2, 787.4)]),
    # 3V3 → OLED1.2: U1 아래(소켓 모듈 밑) 서쪽 줄을 따라 올라가 U1.3-U1.4 사이 → OLED1.2 서쪽 옆에서 들어간다
    # (U1 아래 동쪽은 비워 아랫면 이름 글자 자리로 쓴다)
    ("3V3", B, PWR, [(440.6, 1629.1), (440.6, 2140), (490.6, 2190), (490.6, 2340), (540, 2340)]),
    # --- I2C: U1 위 줄 → OLED 직선 (아랫면) ---
    ("I2C_SCL", B, SIG, [(640.6, 2229.1), (640.6, 2340)]),
    ("I2C_SDA", B, SIG, [(740.6, 2229.1), (740.6, 2340)]),
    # --- I2S_WS·BCLK: U1 위 줄 서쪽 끝 → 왼쪽 가장자리(WS 바깥) → M1 → MIC1 ---
    ("I2S_WS", B, SIG, [(240.6, 2229.1), (60, 2229.1), (20, 2189.1), (20, 1142.4), (60, 1102.4), (93.7, 1102.4)]),
    ("I2S_WS", B, SIG, [(93.7, 1102.4), (93.7, 830.7), (137, 787.4), (244.2, 787.4)]),
    ("I2S_BCLK", B, SIG, [(340.6, 2229.1), (340.6, 2210), (310.6, 2180), (80, 2180), (40, 2140), (40, 1200),
                          (80, 1160), (153.7, 1160), (193.7, 1120), (193.7, 1102.4)]),
    ("I2S_BCLK", B, SIG, [(193.7, 1102.4), (193.7, 1060), (309.7, 944), (309.7, 727.4), (269.7, 687.4), (244.2, 687.4)]),
    # --- U1 아래 줄 동쪽 3선: 아래로 → 동쪽 → 오른쪽 가장자리 남쪽 (MIC_SD 바깥, AMP_DIN 안쪽) ---
    ("MIC_SD", B, SIG, [(940.6, 1629.1), (940.6, 1590), (970.6, 1560), (1120, 1560), (1150, 1530), (1150, 727.4),
                        (1110, 687.4), (544.2, 687.4)]),
    ("BTN_TALK", B, SIG, [(840.6, 1629.1), (840.6, 1560), (870.6, 1530), (1090, 1530), (1120, 1500), (1120, 1015),
                          (1090, 985), (826.8, 985)]),
    ("BTN_TALK", T, SIG, [(826.8, 985), (826.8, 940)]),
    ("AMP_DIN", B, SIG, [(640.6, 1629.1), (640.6, 1530), (670.6, 1500), (1060, 1500), (1090, 1470), (1090, 1060),
                         (1060, 1030), (475, 1030)]),
    ("AMP_DIN", T, SIG, [(475, 1030), (406, 1030)]),
    ("AMP_DIN", B, SIG, [(406, 1030), (323.7, 1030), (293.7, 1060), (293.7, 1102.4)]),
    # --- GND: 아랫면 SMD GND 패드 → 비아 ---
    # (U3 모듈 몸체 아래에는 비아를 두지 않는다: 모듈 밑면과 닿을 수 있음)
    ("GND", B, PWR, [(600, 1560), (600, 1370)]),
    ("GND", B, AMP, [(760, 1368.7), (710, 1368.7)]),
    ("GND", B, AMP, [(880, 1368.8), (830, 1368.8)]),
]
VIAS = [
    ("BAT_OUT", 300, 1365), ("BAT_OUT", 338, 1365),
    ("VSYS", 693.7, 1240), ("VSYS", 693.7, 1290),
    ("3V3", 440.6, 1290), ("3V3", 440.6, 1145),
    ("BTN_TALK", 826.8, 985),
    ("AMP_DIN", 475, 1030), ("AMP_DIN", 406, 1030),
    ("GND", 600, 1370), ("GND", 710, 1368.7), ("GND", 830, 1368.8),
]
# ESP32-C3 안테나 (U1 오른쪽 끝, USB 반대쪽)와 그 앞: 양면 구리·비아 금지 (P7)
ANTENNA = (975, 1570, 1181.1, 2288)
# GND 스티칭 비아 (리턴 전류 경로). 자리는 add_stitching()이 계산한다
SILK_TOP = os.environ.get("SILK_TOP", os.path.join(os.path.dirname(os.path.abspath(__file__)), "silk_top.png"))
SILK_BOT = os.environ.get("SILK_BOT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "silk_bot.png"))


def add_stitching(cu, tracks, vias, pads):
    """리턴 전류를 위해 GND 비아를 넣는다. 우선순위:
    1) 층이 바뀌는 신호·전원 비아 옆 (리턴 전류도 그 자리에서 층을 바꿔야 한다)
    2) 긴 선(150 mil 이상)을 따라 150 mil(약 4 mm)마다 선 옆
    3) 남은 빈 곳에 150 mil 격자
    부품 실크·글자·패드·몸체 아래(U3, SW2 윗면 금지 구역)는 피한다."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from silk_place import Silk
    silk = [Silk(SILK_TOP, True), Silk(SILK_BOT, False)] if os.path.exists(SILK_TOP) else []
    here = os.path.dirname(os.path.abspath(__file__))
    texts = []
    try:
        size = json.load(open(os.path.join(here, "silk_prep.json")))["result"]["size"]
        for o in json.load(open(os.path.join(here, "silk_out.json"))):
            if not o.get("fail"):
                w, h = size[o["text"]] if o["rot"] == 0 else size[o["text"]][::-1]
                texts.append((o["x"] - w / 2, o["y"] - h / 2, o["x"] + w / 2, o["y"] + h / 2))
    except FileNotFoundError:
        pass
    r = VIA_D / 2
    added = []

    def ok(x, y, spacing):
        if not edge_ok(x, y, r) or in_keepout(1, x, y, r):
            return False
        if ANTENNA[0] - r <= x <= ANTENNA[2] and ANTENNA[1] - r <= y <= ANTENNA[3] + r:
            return False
        if cu.pad_dist(x, y) < r + VIA_PAD_GAP:
            return False
        if any(cu.dist(L, x, y, "GND") < CLR + r for L in (1, 2)):
            return False
        if any(math.hypot(x - v[1], y - v[2]) < spacing for v in vias + added):
            return False
        if any(t[0] - r - 6 < x < t[2] + r + 6 and t[1] - r - 6 < y < t[3] + r + 6 for t in texts):
            return False
        return not any(sk.hit((x - r, y - r, x + r, y + r)) for sk in silk)

    def put(x, y):
        added.append(("GND", round(x), round(y)))
        cu.add_via("GND", round(x), round(y))

    # 1) 신호·전원 비아 옆
    for net, vx, vy in list(vias):
        if net == "GND":
            continue
        for rad in (45, 55, 65, 80):
            done = False
            for k in range(16):
                a = k * math.pi / 8
                x, y = vx + rad * math.cos(a), vy + rad * math.sin(a)
                if ok(x, y, 45):
                    put(x, y); done = True; break
            if done:
                break
    # 2) 긴 선을 따라
    for t in tracks:
        if t["net"] == "GND":
            continue
        (ax, ay), (bx, by) = t["a"], t["b"]
        L = math.hypot(bx - ax, by - ay)
        if L < 150:
            continue
        ux, uy = (bx - ax) / L, (by - ay) / L
        off = t["w"] / 2 + CLR + r + 4
        for i in range(1, int(L // 150) + 1):
            cx, cy = ax + ux * 150 * i - ux * 75, ay + uy * 150 * i - uy * 75
            for side in (1, -1):
                x, y = cx - uy * off * side, cy + ux * off * side
                if ok(x, y, 110):
                    put(x, y); break
    # 3) 빈 곳 격자
    for gx in range(60, 1180, 150):
        for gy in range(480, 2400, 150):
            if ok(gx, gy, 140):
                put(gx, gy)
    return added


def octi(a, b):
    dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
    return dx < 0.01 or dy < 0.01 or abs(dx - dy) < 0.01


def main():
    pads = load_pads()
    cu = Copper()
    for p in pads.values():
        cu.add_pad(p)
    vias = list(VIAS)
    tracks = []
    for net, L, w, pts in ROUTES:
        for a, b in zip(pts, pts[1:]):
            tracks.append(dict(net=net, layer=L, a=list(a), b=list(b), w=round(w, 2)))
    for t in tracks:
        cu.add_seg(t["layer"], t["net"], t["a"], t["b"], t["w"])
    for net, x, y in vias:
        cu.add_via(net, x, y)
    stitch = add_stitching(cu, tracks, vias, pads)
    vias += stitch

    errs = []
    for t in tracks:
        a, b, hw, L = t["a"], t["b"], t["w"] / 2, t["layer"]
        if not octi(a, b):
            errs.append(f"각도 {t['net']} {a}->{b}")
        n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 2))
        for i in range(n + 1):
            x, y = a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n
            d = cu.dist(L, x, y, t["net"])
            if d < CLR + hw - 0.3:
                errs.append(f"간격 {t['net']} L{L} ({x:.0f},{y:.0f}) {d - hw:.1f} mil")
                break
            if not edge_ok(x, y, hw):
                errs.append(f"외곽 {t['net']} ({x:.0f},{y:.0f})")
                break
            # 몸체 아래 윗면 금지는 패드 진입 구간(패드 중심에서 60 mil 이내) 제외
            if in_keepout(L, x, y, hw) and min(math.hypot(x - p["x"], y - p["y"]) for p in pads.values()) > 60:
                errs.append(f"몸체 아래 {t['net']} ({x:.0f},{y:.0f})")
                break
    # SMD 사각 패드에는 축 방향으로만 들어간다 (45° 진입 금지). 스루홀 패드는 사각이어도 예외 (W20)
    for t in tracks:
        a, b = t["a"], t["b"]
        if abs(a[0] - b[0]) < 0.01 or abs(a[1] - b[1]) < 0.01:
            continue
        for p in pads.values():
            g = p["geom"]
            if g[0] == "rect" and not p.get("th") and t["layer"] in p["layers"] and any(
                    abs(q[0] - p["x"]) <= g[1] and abs(q[1] - p["y"]) <= g[2] for q in (a, b)):
                errs.append(f"SMD 사각 패드 45° 진입 {t['net']} {a}->{b}")
    for net, x, y in vias:
        if in_keepout(1, x, y, VIA_D / 2):
            errs.append(f"몸체 아래 비아 {net} ({x},{y})")
        if cu.pad_dist(x, y) < VIA_D / 2 + VIA_PAD_GAP:
            errs.append(f"비아-패드 {net} ({x},{y}) {cu.pad_dist(x, y) - VIA_D / 2:.1f}")
        for L in (1, 2):
            d = cu.dist(L, x, y, net)
            if d < CLR + VIA_D / 2 - 0.3:
                errs.append(f"비아 간격 {net} L{L} ({x},{y}) {d - VIA_D / 2:.1f}")
    print("\n".join(errs) if errs else "검사 통과")
    print("tracks", len(tracks), "vias", len(vias), "(GND 스티칭", len(stitch), ")")
    out = dict(tracks=tracks, vias=[dict(net=n, x=x, y=y) for n, x, y in vias], fails=errs)
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "route_out.json"), "w"), indent=0)


if __name__ == "__main__":
    main()
