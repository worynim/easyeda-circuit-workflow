#!/usr/bin/env python3
"""AI_ChatBot_Board 계획 배선: 사람이 정한 경로(꺾는 점 목록)를 검사해 route_out.json 으로 낸다.

자동 라우터(route.py) 대신 쓴다. 규칙 (review/PCB_artwork_research.md):
- 핀에서는 0°/90°로 곧게 나온 뒤 45°로 꺾는다. 모든 선분은 0°/45°/90°
- 신호는 윗면 위주, 아랫면은 U1(아랫면 모듈)·아랫면 SMD 주변 짧은 선 + GND 면
- 같은 방향 선은 나란히(I2S 3선은 100 mil 간격 평행)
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
ROUTES = [
    # --- 배터리: BAT- 는 왼쪽 가장자리(윗면), BAT+ 는 아랫면으로 SW2 오른쪽을 올라와 비아 2개로 윗면 ---
    ("BAT-", T, MAIN, [(147, 591), (80, 591), (36, 635), (36, 1709), (130, 1803), (344, 1803)]),
    ("BAT+", B, MAIN, [(247, 591), (247, 969), (156, 1060), (156, 1100)]),
    ("BAT+", T, MAIN, [(156, 1060), (156, 1500), (183, 1527), (344, 1527)]),
    # BAT_OUT: U3.1 → 왼쪽 비아 2개 → 아랫면 왼쪽 가장자리 → SW1.2 (서쪽에서 진입)
    ("BAT_OUT", T, MAIN, [(344, 1427), (205, 1427), (205, 1467)]),
    ("BAT_OUT", B, MAIN, [(205, 1467), (205, 1427), (80, 1427), (36, 1383), (36, 1215), (76, 1175), (90, 1175)]),
    # --- VSYS: SW1.3 → 아랫면 y=1140 줄기 → D1.2, C1.1 → 비아 2개 → 윗면 줄기 y=1226 → M1.7, R1(비아) ---
    ("VSYS", B, MAIN, [(90, 1273), (160, 1273), (160, 1170), (190, 1140), (325, 1140), (325, 1226), (395, 1226), (395, 1186)]),
    ("VSYS", B, PWR, [(236, 1140), (236, 1193)]),
    ("VSYS", T, AMP, [(395, 1186), (395, 1226), (1040, 1226), (1087, 1179), (1087, 1102)]),
    ("VSYS", T, PWR, [(600, 1226), (600, 1320)]),
    ("VSYS", B, PWR, [(600, 1320), (600, 1375)]),
    ("VSYS", B, AMP, [(1080, 1102), (1080, 1260)]),
    # --- 5V, VBAT_ADC: 아랫면 수직 직선 ---
    ("5V", B, PWR, [(241, 1327), (241, 1629)]),
    ("VBAT_ADC", B, SIG, [(541, 1629), (541, 1375)]),
    # --- I2S·AMP_DIN: U1 아래 줄에서 수직으로 내려와 45° 평행 다발로 M1 (아랫면) ---
    ("I2S_WS", B, SIG, [(641, 1629), (641, 1316), (487, 1162), (487, 1102)]),
    ("I2S_BCLK", B, SIG, [(741, 1629), (741, 1316), (587, 1162), (587, 1102)]),
    ("AMP_DIN", B, SIG, [(841, 1629), (841, 1316), (687, 1162), (687, 1102)]),
    # M1 → 마이크 (윗면). WS는 서쪽, BCLK는 마이크 두 열 사이에서 동쪽으로 진입
    ("I2S_WS", T, SIG, [(487, 1102), (487, 850), (550, 787), (638, 787)]),
    ("I2S_BCLK", T, SIG, [(587, 1102), (587, 1040), (740, 887), (740, 727), (700, 687), (638, 687)]),
    # --- BTN_TALK: U1.9 아래로 → 비아 → 윗면 y=1355 서쪽 → SW2.1 (북쪽에서 진입) ---
    ("BTN_TALK", B, SIG, [(941, 1629), (941, 1355)]),
    ("BTN_TALK", T, SIG, [(941, 1355), (360, 1355), (330, 1325), (330, 1050), (271, 991), (271, 945)]),
    # --- I2C: U1 위 줄 → OLED 수직 직선 (윗면) ---
    ("I2C_SCL", T, SIG, [(641, 2229), (641, 2340)]),
    ("I2C_SDA", T, SIG, [(741, 2229), (741, 2340)]),
    # --- MIC_SD: U1.4 아래로 → 윗면 U3 위쪽 통로 동쪽 → 오른쪽 가장자리 → MIC1.6 (동쪽에서 진입) ---
    ("MIC_SD", T, SIG, [(541, 2229), (541, 2140), (591, 2090), (1080, 2090), (1135, 2035), (1135, 760), (1062, 687), (938, 687)]),
    # --- 3V3 (아랫면): U1.14 → OLED1.2 (U1 왼쪽으로 돌아 U1 위 줄과 OLED 줄 사이 통로) ---
    ("3V3", B, PWR, [(441, 1629), (441, 1700), (411, 1730), (220, 1730), (190, 1760), (190, 2250), (221, 2281), (510, 2281), (540, 2311), (540, 2340)]),
    # 3V3 → MIC1.5 (아랫면, 동쪽에서 진입)
    ("3V3", B, PWR, [(441, 1629), (441, 1160), (421, 1140), (421, 990), (451, 960), (1020, 960), (1050, 930), (1050, 817), (1020, 787), (938, 787)]),
    # --- GND: 아랫면 SMD GND를 비아로 GND 면에, 앰프 GND는 C3.2–M1.6 직결 ---
    ("GND", B, PWR, [(325, 1304), (380, 1304)]),
    ("GND", B, PWR, [(600, 1445), (600, 1580)]),
    ("GND", B, AMP, [(992, 1102), (992, 1260)]),
]
VIAS = [
    ("BAT+", 156, 1060), ("BAT+", 156, 1100),
    ("BAT_OUT", 205, 1427), ("BAT_OUT", 205, 1467),
    ("VSYS", 395, 1226), ("VSYS", 395, 1186), ("VSYS", 600, 1320),
    ("BTN_TALK", 941, 1355),
    ("GND", 380, 1304), ("GND", 600, 1580),
]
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
    for net, x, y in vias:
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
