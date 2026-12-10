#!/usr/bin/env python3
"""실크 글자 자리 찾기: 부품 외곽선 실크·패드·비아·다른 글자와 겹치지 않고 읽을 수 있는 곳.

입력
- silk_prep.json : 41_silk_prep.js 결과 (부품 층·bbox, 글자 크기)
- 실크만 찍은 그림 2장 (윗면 3+11층, 아랫면 4+11층). 보라색 외곽선으로 mil 좌표를 맞춘다
- pads.json, route_out.json (선·비아)
출력: silk_out.json → 42_silk_apply.js 가 EasyEDA에 적용
규칙 (review/PCB_artwork_research.md): 높이 1 mm, 읽는 방향은 0°로 통일,
작은 부품 이름은 오른쪽 → 오른쪽 아래 → 아래 → 위 → 왼쪽 순, 모듈 이름은 외곽선 안 빈 곳.
사용법: python3 pcb_build/silk_place.py <윗면.png> <아랫면.png>
"""
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = (0.0, 433.07, 1181.1, 2401.57)
EDGE, SILK_GAP, PAD_GAP, TEXT_GAP = 14, 6, 8, 12
SMALL = {"C1", "C2", "C3", "D1", "R1", "R2", "SW1", "SW2"}

# (글자, 층 3/4, 시작 위치, 회전 후보) — 모듈·보드 표시. 시작 위치 근처에서 빈 곳을 찾는다
FIXED = [
    ("U3 TP4056 USB-C", 3, (690, 1690), (0,)),
    ("OLED1 0.96\" OLED", 3, (585, 2120), (0,)),
    ("MIC1", 3, (700, 800), (0,)),
    ("INMP441", 3, (760, 720), (0,)),   # 풋프린트 안 글자가 M1.8·9 패드와 겹쳐 풋프린트에서 지우고 보드 글자로 옮김
    ("J1 BAT", 3, (740, 560), (0,)),
    ("+", 3, (1034, 505), (0,)),
    ("-", 3, (934, 505), (0,)),
    ("U1 ESP32-C3 SuperMini", 4, (720, 1930), (0,)),
    ("M1 MAX98357A", 4, (900, 790), (0,)),
    ("AI ChatBot v1", 4, (900, 1000), (0,)),
]


class Silk:
    """실크 그림 → mil 좌표 마스크."""

    def __init__(self, path, top):
        im = Image.open(path).convert("RGB")
        self.w, self.h = im.size
        self.px = im.load()
        self.top = top
        self._fit()

    def is_silk(self, c):
        r, g, b = c
        return (r > 180 and g > 140 and b < 90) if self.top else (g > 70 and g > r + 25 and g > b + 25)

    def _fit(self):
        purple = lambda c: c[0] > 90 and c[2] > 90 and c[1] < 60
        ym = self.h // 2
        xs = [x for x in range(self.w) if purple(self.px[x, ym])]
        xm = (min(xs) + max(xs)) // 2
        ys = [y for y in range(self.h) if purple(self.px[xm, y])]
        # 외곽선 선의 가운데를 보드 경계로 본다 (선 두께의 절반만큼 안쪽)
        lx = [x for x in xs if x < xm]; rx = [x for x in xs if x > xm]
        ty = [y for y in ys if y < ym]; by = [y for y in ys if y > ym]
        x0, x1 = (min(lx) + max(lx)) / 2, (min(rx) + max(rx)) / 2
        y0, y1 = (min(ty) + max(ty)) / 2, (min(by) + max(by)) / 2
        self.sx = (x1 - x0) / (BOARD[2] - BOARD[0]); self.ox = x0 - BOARD[0] * self.sx
        self.sy = (y1 - y0) / (BOARD[3] - BOARD[1]); self.oy = y0 + BOARD[3] * self.sy

    def hit(self, box):
        x0, y0, x1, y1 = box
        px0, px1 = int(self.ox + (x0 - SILK_GAP) * self.sx), int(self.ox + (x1 + SILK_GAP) * self.sx) + 1
        py0, py1 = int(self.oy - (y1 + SILK_GAP) * self.sy), int(self.oy - (y0 - SILK_GAP) * self.sy) + 1
        for X in range(max(px0, 0), min(px1, self.w)):
            for Y in range(max(py0, 0), min(py1, self.h)):
                if self.is_silk(self.px[X, Y]):
                    return True
        return False


def overlap(a, b, g):
    return a[0] < b[2] + g and b[0] < a[2] + g and a[1] < b[3] + g and b[1] < a[3] + g


def main():
    prep = json.load(open(os.path.join(HERE, "silk_prep.json")))["result"]
    comps, size = prep["comps"], prep["size"]
    silk = {3: Silk(sys.argv[1], True), 4: Silk(sys.argv[2], False)}
    pads = json.load(open(os.path.join(HERE, "pads.json")))["result"]
    vias = json.load(open(os.path.join(HERE, "route_out.json")))["vias"]
    obst = {3: [], 4: []}
    for p in pads:
        w, h = p["pad"][1], p["pad"][2]
        if p["pad"][0] != "RECT":
            w = h = max(p["pad"][1:3])
        elif round(p["r"]) % 180:
            w, h = h, w
        box = (p["x"] - w / 2, p["y"] - h / 2, p["x"] + w / 2, p["y"] + h / 2)
        if p["layer"] in (1, 12): obst[3].append(box)
        if p["layer"] in (2, 12): obst[4].append(box)
    # 선(구리) 위 글자는 읽기 어렵다: 선도 장애물로 (층 1→3, 2→4)
    for t in json.load(open(os.path.join(HERE, "route_out.json")))["tracks"]:
        (ax, ay), (bx, by), hw = t["a"], t["b"], t["w"] / 2
        n = max(1, int(max(abs(bx - ax), abs(by - ay)) / 10))
        for i in range(n + 1):
            x, y = ax + (bx - ax) * i / n, ay + (by - ay) * i / n
            obst[2 + t["layer"]].append((x - hw, y - hw, x + hw, y + hw))
    for v in vias:
        for L in (3, 4):
            obst[L].append((v["x"] - 12, v["y"] - 12, v["x"] + 12, v["y"] + 12))
    small_boxes = {3: [], 4: []}
    for d, c in comps.items():
        if d in SMALL:
            small_boxes[4 if c["layer"] == 2 else 3].append(c["bbox"])
    placed = {3: [], 4: []}

    def free(L, box):
        if box[0] < BOARD[0] + EDGE or box[2] > BOARD[2] - EDGE or box[1] < BOARD[1] + EDGE or box[3] > BOARD[3] - EDGE:
            return False
        if any(overlap(box, o, PAD_GAP) for o in obst[L]): return False
        if any(overlap(box, o, TEXT_GAP) for o in placed[L]): return False
        if any(overlap(box, o, 4) for o in small_boxes[L]): return False
        return not silk[L].hit(box)

    def box_of(t, x, y, rot):
        w, h = size[t]
        if rot == 90: w, h = h, w
        return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)

    out = []
    # 1) 모듈·보드 표시: 시작 위치에서 나선형으로 넓혀 가며 찾기
    for t, L, (sx, sy), rots in FIXED:
        best = None
        for r in range(0, 160, 10):   # 너무 멀면 엉뚱한 부품 이름처럼 보이므로 160 mil 안에서만
            for rot in rots:
                for dx, dy in ([(0, 0)] if r == 0 else [(0, -r), (0, r), (r, 0), (-r, 0), (r, -r), (-r, -r), (r, r), (-r, r)]):
                    b = box_of(t, sx + dx, sy + dy, rot)
                    if free(L, b):
                        best = (sx + dx, sy + dy, rot, b); break
                if best: break
            if best: break
        if not best:
            out.append(dict(text=t, layer=L, fail=True)); continue
        placed[L].append(best[3]); out.append(dict(text=t, layer=L, x=best[0], y=best[1], rot=best[2]))
    # 2) 작은 부품 Designator: 부품 bbox 바깥, 오른쪽 → 오른쪽 아래 → 아래 → 위 → 왼쪽
    for d in sorted(SMALL):
        c = comps[d]; L = 4 if c["layer"] == 2 else 3
        x0, y0, x1, y1 = c["bbox"]; cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        found = None
        for gap in range(10, 200, 10):
            for rot in (0,):   # 읽는 방향 통일: 모든 글자 0°
                w, h = size[d] if rot == 0 else size[d][::-1]
                for x, y in [(x1 + gap + w / 2, cy), (x1 + gap + w / 2, y0 - gap - h / 2), (cx, y0 - gap - h / 2),
                             (cx, y1 + gap + h / 2), (x0 - gap - w / 2, cy)]:
                    b = box_of(d, x, y, rot)
                    if free(L, b):
                        found = (x, y, rot, b); break
                if found: break
            if found: break
        if not found:
            out.append(dict(text=d, layer=L, fail=True)); continue
        placed[L].append(found[3]); out.append(dict(text=d, layer=L, x=found[0], y=found[1], rot=found[2], attr=c["attr"]))
    json.dump(out, open(os.path.join(HERE, "silk_out.json"), "w"), indent=1)
    for o in out:
        print(o)


if __name__ == "__main__":
    main()
