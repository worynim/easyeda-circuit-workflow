#!/usr/bin/env python3
"""AI_ChatBot_Board 2층 격자 라우터 (부품 위치는 건드리지 않음).

pads.json(현재 PCB 패드)과 아래 CONNECTIONS 표로 A* 배선을 한다.
- 격자 5 mil, 8방향(45°), 층 이동은 비아(0.3/0.6 mm)
- 다른 넷 구리와 간격 CLR, 보드 외곽에서 EDGE 이상
- GND는 트리로 잇고 양면 폴리곤(붓기)을 더한다
- 비아는 패드 안·패드 가장자리 0.25 mm 이내 금지(땜납이 비아로 빨려 들어감, solder wicking)
- 패드 출구는 0°/45°/90°만 (패드 중심에서 직선 → 45°로 격자에 합류)
- 같은 부품의 이웃 핀 사이를 지나가는 칸에는 벌점(가능하면 피함)
결과: route_out.json (선, 비아) → route_apply.js 로 EasyEDA에 그린다.
단위 mil, y는 위쪽이 +.
"""
import heapq
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MM = 1 / 0.0254
G = 5                      # 격자 (mil)
CLR = 8                    # 구리 간격 (0.2 mm)
EDGE = 14                  # 보드 외곽 이격 (0.36 mm)
VIA_D, VIA_H = 24, 12      # 비아 지름/구멍 (0.6/0.3 mm)
VIA_COST = 60
TURN_COST = 3
VIA_PAD_GAP = 10           # 비아 가장자리 ~ 패드 가장자리 최소 (0.25 mm)
PIN_GAP_COST = 25          # 같은 부품 이웃 핀 사이 칸 벌점
BOARD = (0.0, 433.07, 1181.1, 2401.57)   # x0, y0, x1, y1
# U3 충전 모듈이 윗면에 납작하게 얹히므로 모듈 몸체 아래 윗면(TOP) 배선 금지 (패드 안쪽 끝 이후)
# SW2 택트 스위치 몸체 아래 윗면도 금지
KEEPOUT_TOP = [(400, 1385, 1070, 1945), (97, 727, 297, 927)]

W_SIG, W_PWR = 0.25 * MM, 0.4 * MM
# (넷, 패드 목록, 폭). 첫 패드부터 차례로 트리를 키운다. 폭 근거: review/AI_ChatBot_Board_trace_width.md
CONNECTIONS = [
    # 주 전원: 피크 합계 1.5 A(앰프 1 A + ESP32 0.35 A + 기타)는 이미 최악값이므로 ×1 → IPC 0.53 mm → 0.6 mm
    ("BAT+", ["J1.1", "U3.2"], 0.6 * MM),
    ("BAT-", ["J1.2", "U3.3"], 0.6 * MM),
    ("BAT_OUT", ["U3.1", "SW1.2"], 0.6 * MM),
    ("VSYS", ["SW1.3", "C1.1"], 0.6 * MM),
    # 앰프 가지: 피크 1 A → IPC 0.30 mm → 0.5 mm
    ("VSYS", ["C1.1", "M1.7"], 0.5 * MM),
    ("VSYS", ["M1.7", "C3.1"], 0.5 * MM),
    ("VSYS", ["C1.1", "D1.2"], W_PWR),
    ("VSYS", ["C1.1", "R1.1"], W_PWR),
    # GND: 양면 붓기만으로는 아랫면 SMD 패드가 섬이 되므로 트리로 직접 잇는다 (앰프 귀환 경로는 0.5 mm)
    ("GND", ["U3.4", "M1.6", "C3.2"], 0.5 * MM),
    # 막히기 쉬운 신호(I2S_BCLK 3분기, BTN_TALK 먼 거리)를 전원 가지보다 먼저
    ("I2S_BCLK", ["U1.11", "M1.2", "MIC1.3"], W_SIG),
    ("BTN_TALK", ["U1.9", "SW2.1"], W_SIG),
    ("5V", ["D1.1", "U1.16"], W_PWR),
    ("3V3", ["U1.14", "MIC1.5"], W_PWR),
    ("3V3", ["U1.14", "OLED1.2"], W_PWR),
    ("GND", ["U3.4", "U1.15", "R2.2", "C2.2"], W_PWR),   # 분압 GND를 VBAT_ADC보다 먼저 (안 그러면 갇힘)
    ("VBAT_ADC", ["U1.13", "R1.2", "R2.1", "C2.1"], W_SIG),
    ("I2C_SCL", ["U1.5", "OLED1.3"], W_SIG),
    ("I2C_SDA", ["U1.6", "OLED1.4"], W_SIG),
    ("MIC_SD", ["U1.4", "MIC1.6"], W_SIG),
    ("I2S_WS", ["U1.12", "M1.1", "MIC1.2"], W_SIG),
    ("AMP_DIN", ["U1.10", "M1.3"], W_SIG),
    # 나머지 GND 패드는 신호선 뒤에 잇는다 (붓기가 남은 틈을 메움)
    ("GND", ["U3.4", "C1.2", "U1.15", "R2.2", "C2.2", "OLED1.1", "MIC1.1", "MIC1.4", "SW2.3"], W_PWR),
]


def load_pads():
    raw = json.load(open(os.path.join(HERE, "pads.json")))["result"]
    pads = {}
    for p in raw:
        shape = p["pad"]
        if shape[0] in ("RECT",):
            w, h = shape[1], shape[2]
            if round(p["r"]) % 180 != 0:
                w, h = h, w
            geom = ("rect", w / 2, h / 2)
        else:
            geom = ("circle", max(shape[1:]) / 2)
        layers = (1, 2) if p["layer"] == 12 else (p["layer"],)
        pads[f'{p["d"]}.{p["n"]}'] = dict(x=p["x"], y=p["y"], net=p["net"], geom=geom, layers=layers, comp=p["d"],
                                         th=p["layer"] == 12)
    return pads


class Copper:
    """층별 구리 도형 목록 + 공간 버킷. 도형: (kind, net, params)."""

    B = 100

    def __init__(self):
        self.buckets = {1: {}, 2: {}}

    def add(self, layer, net, kind, params, bbox):
        x0, y0, x1, y1 = bbox
        for bx in range(int(x0 // self.B) - 1, int(x1 // self.B) + 2):
            for by in range(int(y0 // self.B) - 1, int(y1 // self.B) + 2):
                self.buckets[layer].setdefault((bx, by), []).append((kind, net, params))

    def add_pad(self, pad):
        g = pad["geom"]
        r = g[1] if g[0] == "circle" else max(g[1], g[2])
        for L in pad["layers"]:
            params = (pad["x"], pad["y"]) + g[1:] + (("pad",) if g[0] == "circle" else ())
            self.add(L, pad["net"], g[0], params, (pad["x"] - r, pad["y"] - r, pad["x"] + r, pad["y"] + r))

    def add_seg(self, layer, net, a, b, w):
        self.add(layer, net, "seg", (a[0], a[1], b[0], b[1], w / 2),
                 (min(a[0], b[0]) - w, min(a[1], b[1]) - w, max(a[0], b[0]) + w, max(a[1], b[1]) + w))

    def add_via(self, net, x, y):
        for L in (1, 2):
            self.add(L, net, "circle", (x, y, VIA_D / 2), (x - VIA_D, y - VIA_D, x + VIA_D, y + VIA_D))

    def pad_dist(self, x, y):
        """넷과 관계없이 가장 가까운 패드 가장자리까지 거리 (비아-패드 간격용)."""
        best = 1e9
        for L in (1, 2):
            for kind, n, p in self.buckets[L].get((int(x // self.B), int(y // self.B)), ()):
                if kind == "circle" and len(p) == 4:      # 패드 원 (비아는 len 3)
                    best = min(best, math.hypot(x - p[0], y - p[1]) - p[2])
                elif kind == "rect":
                    dx, dy = abs(x - p[0]) - p[2], abs(y - p[1]) - p[3]
                    best = min(best, math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0))
        return best

    def dist(self, layer, x, y, net):
        """(x,y)에서 다른 넷 구리까지 최소 거리."""
        best = 1e9
        for kind, n, p in self.buckets[layer].get((int(x // self.B), int(y // self.B)), ()):
            if n == net and net != "":
                continue
            if kind == "circle":
                d = math.hypot(x - p[0], y - p[1]) - p[2]
            elif kind == "rect":
                dx, dy = abs(x - p[0]) - p[2], abs(y - p[1]) - p[3]
                d = math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0)
            else:
                ax, ay, bx, by, hw = p
                vx, vy = bx - ax, by - ay
                L2 = vx * vx + vy * vy
                t = 0 if L2 == 0 else max(0, min(1, ((x - ax) * vx + (y - ay) * vy) / L2))
                d = math.hypot(x - ax - t * vx, y - ay - t * vy) - hw
            best = min(best, d)
        return best


def in_keepout(layer, x, y, hw):
    if layer == 1:
        for x0, y0, x1, y1 in KEEPOUT_TOP:
            if x0 - hw <= x <= x1 + hw and y0 - hw <= y <= y1 + hw:
                return True
    return False


def edge_ok(x, y, hw):
    x0, y0, x1, y1 = BOARD
    m = EDGE + hw
    return x0 + m <= x <= x1 - m and y0 + m <= y <= y1 - m


def inside_pad(pad, x, y):
    g = pad["geom"]
    if g[0] == "circle":
        return math.hypot(x - pad["x"], y - pad["y"]) <= g[1]
    return abs(x - pad["x"]) <= g[1] and abs(y - pad["y"]) <= g[2]


DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]


PIN_GAPS = []   # (ax, ay, bx, by, nets) 같은 부품 이웃 핀 중심을 잇는 선분


def build_pin_gaps(pads):
    by = {}
    for p in pads.values():
        by.setdefault(p["comp"], []).append(p)
    for ps in by.values():
        for i in range(len(ps)):
            for j in range(i + 1, len(ps)):
                a, b = ps[i], ps[j]
                if math.hypot(a["x"] - b["x"], a["y"] - b["y"]) <= 130:
                    PIN_GAPS.append((a["x"], a["y"], b["x"], b["y"], {a["net"], b["net"]}))


def pin_gap_penalty(x, y, net):
    for ax, ay, bx, by, nets in PIN_GAPS:
        if net in nets and net:
            continue
        vx, vy = bx - ax, by - ay
        t = ((x - ax) * vx + (y - ay) * vy) / (vx * vx + vy * vy)
        if 0.15 < t < 0.85 and math.hypot(x - ax - t * vx, y - ay - t * vy) < 15:
            return PIN_GAP_COST
    return 0


def astar(cu, net, hw, starts, goals, goal_pts, via_cost=VIA_COST):
    """starts/goals: set of (layer, ix, iy). 반환: [(layer, ix, iy), ...]"""
    cache = {}

    def free(L, ix, iy):
        k = (L, ix, iy)
        if k not in cache:
            x, y = ix * G, iy * G
            cache[k] = edge_ok(x, y, hw) and not in_keepout(L, x, y, hw) and cu.dist(L, x, y, net) >= CLR + hw
        return cache[k]

    def via_ok(ix, iy):
        x, y = ix * G, iy * G
        return cu.pad_dist(x, y) >= VIA_D / 2 + VIA_PAD_GAP and all(
            edge_ok(x, y, VIA_D / 2) and not in_keepout(L, x, y, VIA_D / 2)
            and cu.dist(L, x, y, net) >= CLR + VIA_D / 2 for L in (1, 2))

    gx = sum(p[0] for p in goal_pts) / len(goal_pts)
    gy = sum(p[1] for p in goal_pts) / len(goal_pts)

    def h(ix, iy):
        return min(math.hypot(ix * G - px, iy * G - py) for px, py in goal_pts) / G

    openq, came, cost = [], {}, {}
    for s in starts:
        cost[s] = 0
        came[s] = (None, None)
        heapq.heappush(openq, (h(s[1], s[2]), 0, s, None))
    n = 0
    while openq:
        f, c, s, d = heapq.heappop(openq)
        if c > cost.get(s, 1e18):
            continue
        if s in goals:
            path = [s]
            while came[path[-1]][0] is not None:
                path.append(came[path[-1]][0])
            return path[::-1]
        n += 1
        if n > 1500000:
            return None
        L, ix, iy = s
        for dx, dy in DIRS:
            t = (L, ix + dx, iy + dy)
            if t not in goals and not free(*t):
                continue
            nc = c + (1.4142 if dx and dy else 1) + (TURN_COST if d and d != (dx, dy) else 0) \
                + pin_gap_penalty(t[1] * G, t[2] * G, net)
            if nc < cost.get(t, 1e18):
                cost[t] = nc
                came[t] = (s, (dx, dy))
                heapq.heappush(openq, (nc + h(t[1], t[2]), nc, t, (dx, dy)))
        t = (3 - L, ix, iy)
        if (t in goals or free(*t)) and via_ok(ix, iy):
            nc = c + via_cost
            if nc < cost.get(t, 1e18):
                cost[t] = nc
                came[t] = (s, None)
                heapq.heappush(openq, (nc + h(ix, iy), nc, t, None))
    return None


def pad_cells(pad):
    g = pad["geom"]
    r = g[1] if g[0] == "circle" else max(g[1], g[2])
    out = set()
    for ix in range(int((pad["x"] - r) // G), int((pad["x"] + r) // G) + 2):
        for iy in range(int((pad["y"] - r) // G), int((pad["y"] + r) // G) + 2):
            if inside_pad(pad, ix * G, iy * G):
                for L in pad["layers"]:
                    out.add((L, ix, iy))
    return out


def seg_clear(cu, L, net, a, b, hw):
    """a→b 직선이 다른 넷 구리와 간격을 지키는지 (2 mil 간격으로 표본 검사)."""
    n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 2))
    return all(cu.dist(L, a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n, net) >= CLR + hw for i in range(n + 1))


def octi_join(cu, L, net, a, b, hw):
    """패드 중심 a → 격자점 b 를 0°/45°/90° 선분으로 잇는 중간점 목록. 간격을 못 지키면 None.
    패드 쪽은 직선(0/90°)으로 먼저 빠지고 45°로 합류하는 쪽을 우선한다."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    d = min(abs(dx), abs(dy))
    if d < 0.01 or abs(abs(dx) - abs(dy)) < 0.01:
        cands = [[a, b]]
    else:
        cands = [[a, (b[0] - sx * d, b[1] - sy * d), b], [a, (a[0] + sx * d, a[1] + sy * d), b]]
    for pts in cands:
        if all(seg_clear(cu, L, net, p, q, hw) for p, q in zip(pts, pts[1:])):
            return pts
    return None


def simplify(path):
    """격자 경로 → [(layer, [(x,y), ...]), ...] 꺾이는 점만 남김."""
    runs, cur = [], None
    for L, ix, iy in path:
        if cur is None or cur[0] != L:
            cur = (L, [])
            runs.append(cur)
        cur[1].append((ix * G, iy * G))
    out = []
    for L, pts in runs:
        keep = [pts[0]]
        for i in range(1, len(pts) - 1):
            a, b, c = keep[-1], pts[i], pts[i + 1]
            d1 = (b[0] - a[0], b[1] - a[1])
            d2 = (c[0] - b[0], c[1] - b[1])
            if d1[0] * d2[1] - d1[1] * d2[0] != 0:
                keep.append(b)
        keep.append(pts[-1])
        out.append((L, keep))
    return out


def main():
    """실패한 연결을 앞으로 옮겨 다시 배선한다 (최대 10회). 실패 0이면 저장."""
    order = list(CONNECTIONS)
    for it in range(10):
        fails = route_once(order)
        print(f"-- 시도 {it + 1}: 실패 {fails}")
        if not fails:
            return
        bad = [c for c in order if any(f.startswith(c[0] + ":") and f.split(":")[1] in c[1] for f in fails)]
        order = bad + [c for c in order if c not in bad]


def route_once(CONNECTIONS):
    pads = load_pads()
    cu = Copper()
    build_pin_gaps(pads)
    for p in pads.values():
        cu.add_pad(p)
    tracks, vias, fails = [], [], []
    tree = {}   # net -> set of cells (layer, ix, iy) 이미 연결된 구리
    pad_of = {}  # net -> 트리에 붙은 패드들
    for net, names, w in CONNECTIONS:
        hw = w / 2
        first = pads[names[0]]
        tree.setdefault(net, set())
        pad_of.setdefault(net, [])
        if first not in pad_of[net]:
            pad_of[net].append(first)
        if not tree[net]:
            tree[net] |= pad_cells(first)
        for name in names[1:]:
            pad = pads[name]
            starts = pad_cells(pad)
            if starts & tree[net]:
                continue
            goals = tree[net]
            goal_pts = [(c[1] * G, c[2] * G) for c in list(goals)[:: max(1, len(goals) // 200)]]
            # 0.6 mm 비아 하나로는 1 A급 전류가 버거우므로 굵은 전원선은 층 이동을 크게 억제
            path = astar(cu, net, hw, starts, goals, goal_pts, VIA_COST * (8 if w > 0.6 * MM else 1))
            if not path:
                fails.append(f"{net}:{name}")
                print("FAIL", net, name)
                continue
            runs = simplify(path)
            # 패드 중심에서 시작해 패드 안쪽으로 곧게 들어가게
            # 패드 중심에서 0/45/90°로 빠져 격자 경로에 합류 (간격을 못 지키면 생략, 첫 칸이 이미 패드 안)
            j = octi_join(cu, runs[0][0], net, (pad["x"], pad["y"]), runs[0][1][0], hw)
            if j:
                runs[0][1][:1] = j
            # 끝이 패드 안이면 그 패드 중심까지 이어 연결을 확실히 한다 (트랙 위 끝점은 이미 중심선 위)
            end = path[-1]
            for q in pad_of.get(net, ()):
                j = octi_join(cu, runs[-1][0], net, (q["x"], q["y"]), runs[-1][1][-1], hw) if end in pad_cells(q) else None
                if j:
                    runs[-1][1][-1:] = j[::-1]
                    break
            for i, (L, pts) in enumerate(runs):
                for a, b in zip(pts, pts[1:]):
                    if a == b:          # 비아 자리 등 길이 0 구간은 건너뜀
                        continue
                    tracks.append(dict(net=net, layer=L, a=a, b=b, w=round(w, 2)))
                    cu.add_seg(L, net, a, b, w)
                if i + 1 < len(runs):
                    v = pts[-1]
                    vias.append(dict(net=net, x=v[0], y=v[1]))
                    cu.add_via(net, *v)
            for L, ix, iy in path:
                tree[net].add((L, ix, iy))
            tree[net] |= starts
            pad_of[net].append(pad)
    if not fails:
        json.dump(dict(tracks=tracks, vias=vias, fails=fails), open(os.path.join(HERE, "route_out.json"), "w"), indent=0)
    print("tracks", len(tracks), "vias", len(vias), "fails", fails)
    return fails


if __name__ == "__main__":
    main()
