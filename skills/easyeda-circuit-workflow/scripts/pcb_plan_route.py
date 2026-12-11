#!/usr/bin/env python3
"""계획 배선 검사 (W15): 사람이 정한 경로(꺾는 점 목록)를 EasyEDA에 그리기 전에 검사하고 route_out.json을 만든다.

자동 라우터가 아니다. 경로는 계획 JSON에 적고, 이 스크립트는 규칙 검사·GND 스티칭 비아 계산만 한다.
적용은 pcb_route_apply.py가 한다.

사용법:
  python3 scripts/pcb_route_check.py --save pcb_dump.json           # 1) 현재 PCB의 패드·외곽을 덤프
  python3 scripts/pcb_plan_route.py plan.json --pads pcb_dump.json -o route_out.json   # 2) 계획 검사
  python3 scripts/pcb_route_apply.py route_out.json                 # 3) 통과하면 적용
  (--pads를 빼면 브리지에서 바로 읽는다. --with-existing: 이미 그려진 선·비아도 장애물로 넣는다)

계획 JSON (단위 mil, y는 위쪽 +, 층 1 윗면 / 2 아랫면):
{
  "board": [x0, y0, x1, y1],                 # 생략하면 덤프의 외곽선 bbox
  "rules": {"clearance_mm": 0.2, "edge_mm": 0.3, "via_pad_mm": 0.25, "smd_exit_mm": 1.0,
            "via_d_mm": 0.6, "via_hole_mm": 0.3, "pad_entry_mm": 1.5},
  "keepouts": [{"name": "모듈 몸체", "layers": [1], "box": [x0, y0, x1, y1], "vias": true}],
  "routes": [{"net": "VSYS", "layer": 2, "width_mm": 0.6, "points": [[x, y], [x, y], ...]}],
  "vias": [{"net": "3V3", "x": 440, "y": 1290}, {"net": "VSYS", "x": 0, "y": 0, "d_mm": 1.0, "hole_mm": 0.5}],
  "stitch": {"net": "GND", "near_vias": true, "along_mm": 4, "grid_mm": 4}   # 생략하면 스티칭 없음
}
- 경로의 첫 점·끝 점은 패드 중심이나 비아 위에 둔다. 층을 바꾸는 곳에는 vias에 비아를 적는다.
- keepouts: 몸체를 보드에 얹는 부품 아래 같은 면(W14), 안테나 앞 등. 패드 중심에서 pad_entry_mm 안의 패드 진입 구간은 허용.
  "vias": true면 그 구역에는 비아도 두지 않는다(W22).
- 선폭은 trace_width.py로 정한 값을 쓴다.

검사: pcb_route_check.py의 A–J 전부(각도·떠 있는 끝·꺾임·SMD 진입·출구·간격·비아-패드·외곽) + 금지 구역(K).
종료 코드: 문제가 없으면 0, 있으면 1. 결과 파일의 fails가 비어 있어야 pcb_route_apply.py가 적용한다.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_route_check as rc  # noqa: E402
from pcb_geom import MM, Pad, dist, point_seg_dist  # noqa: E402

RULES = dict(rc.DEFAULTS, via_d_mm=0.6, via_hole_mm=0.3, pad_entry_mm=1.5)


def build(plan, dump, with_existing=False):
    """계획 → route_check 덤프 형식 (lines, vias, pads, board)."""
    r = dict(RULES, **plan.get("rules", {}))
    vd, vh = r["via_d_mm"] * MM, r["via_hole_mm"] * MM
    lines, vias = [], []
    if with_existing:
        lines += [dict(l, existing=True) for l in dump.get("lines", [])]
        vias += [dict(v, existing=True) for v in dump.get("vias", [])]
    for i, rt in enumerate(plan.get("routes", [])):
        pts = rt["points"]
        w = round(rt["width_mm"] * MM, 2) if "width_mm" in rt else rt["width_mil"]
        for j, (a, b) in enumerate(zip(pts, pts[1:])):
            lines.append({"id": f"p{i:03d}_{j:02d}", "net": rt["net"], "layer": rt["layer"], "a": list(a), "b": list(b), "w": w})
    for i, v in enumerate(plan.get("vias", [])):
        vias.append({"id": f"pv{i:03d}", "net": v["net"], "x": v["x"], "y": v["y"],
                     "d": v["d_mm"] * MM if "d_mm" in v else vd, "h": v["hole_mm"] * MM if "hole_mm" in v else vh})
    d = {"lines": lines, "vias": vias, "pads": dump.get("pads", []), "outline": dump.get("outline", [])}
    if plan.get("board"):
        d["board"] = plan["board"]
    elif dump.get("board"):
        d["board"] = dump["board"]
    return d, r


def keepout_issues(d, plan, r):
    pads = [Pad.from_dump(p) for p in d["pads"]]
    entry = r["pad_entry_mm"] * MM
    out = []
    for k in plan.get("keepouts", []):
        x0, y0, x1, y1 = k["box"]
        layers = k.get("layers", [1, 2])
        name = k.get("name", str(k["box"]))
        for l in d["lines"]:
            if l.get("existing") or l["layer"] not in layers:
                continue
            hw = l["w"] / 2
            n = max(1, int(dist(l["a"], l["b"]) / 2))
            for i in range(n + 1):
                x = l["a"][0] + (l["b"][0] - l["a"][0]) * i / n
                y = l["a"][1] + (l["b"][1] - l["a"][1]) * i / n
                if x0 - hw <= x <= x1 + hw and y0 - hw <= y <= y1 + hw and \
                        min((dist((x, y), (p.x, p.y)) for p in pads), default=1e9) > entry:
                    out.append(f"{l['net']} L{l['layer']} ({x:.0f},{y:.0f}) 금지 구역 '{name}'")
                    break
        if k.get("vias"):
            for v in d["vias"]:
                rr = (v.get("d") or 24) / 2
                if not v.get("existing") and x0 - rr <= v["x"] <= x1 + rr and y0 - rr <= v["y"] <= y1 + rr:
                    out.append(f"비아 {v['net']} ({v['x']:.0f},{v['y']:.0f}) 금지 구역 '{name}'")
    return out


def add_stitching(d, plan, r):
    """GND 스티칭 비아 (W18): ① 층을 바꾸는 신호·전원 비아 옆 ② 긴 선을 따라 ③ 빈 곳 격자. 추가한 비아 목록을 돌려준다."""
    st = plan.get("stitch")
    if not st:
        return []
    net = st.get("net", "GND")
    vd, vh = r["via_d_mm"] * MM, r["via_hole_mm"] * MM
    rad = vd / 2
    clr, edge, vpg = r["clearance_mm"] * MM, r["edge_mm"] * MM, r["via_pad_mm"] * MM
    pads = [Pad.from_dump(p) for p in d["pads"]]
    board = rc.board_bbox(d)
    keep = [k for k in plan.get("keepouts", []) if k.get("vias")]
    added = []

    def ok(x, y, spacing):
        if board and not (board[0] + edge + rad <= x <= board[2] - edge - rad and board[1] + edge + rad <= y <= board[3] - edge - rad):
            return False
        if any(k["box"][0] - rad <= x <= k["box"][2] + rad and k["box"][1] - rad <= y <= k["box"][3] + rad for k in keep):
            return False
        for p in pads:
            g = p.edge_dist((x, y)) - rad
            if (p.smd and g < vpg) or (p.net != net and g < clr):
                return False
        for l in d["lines"]:
            if l["net"] != net and point_seg_dist((x, y), l["a"], l["b"]) - l["w"] / 2 - rad < clr:
                return False
        for v in d["vias"] + added:
            gap = dist((x, y), (v["x"], v["y"])) - rad - (v.get("d") or vd) / 2
            if gap < (clr if v["net"] != net else 0) or dist((x, y), (v["x"], v["y"])) < spacing:
                return False
        return True

    def put(x, y):
        added.append({"id": f"st{len(added):03d}", "net": net, "x": round(x, 1), "y": round(y, 1), "d": vd, "h": vh})

    if st.get("near_vias", True):  # ① 2 mm 안
        for v in [v for v in d["vias"] if v["net"] != net]:
            done = False
            for rr in (1.1, 1.4, 1.65, 2.0):
                for k in range(16):
                    a = k * math.pi / 8
                    x, y = v["x"] + rr * MM * math.cos(a), v["y"] + rr * MM * math.sin(a)
                    if ok(x, y, 1.1 * MM):
                        put(x, y)
                        done = True
                        break
                if done:
                    break
    step = st.get("along_mm", 4) * MM
    if step:  # ② 긴 선을 따라
        for l in d["lines"]:
            if l["net"] == net:
                continue
            L = dist(l["a"], l["b"])
            if L < step:
                continue
            ux, uy = (l["b"][0] - l["a"][0]) / L, (l["b"][1] - l["a"][1]) / L
            off = l["w"] / 2 + clr + rad + 4
            for i in range(1, int(L // step) + 1):
                cx, cy = l["a"][0] + ux * (step * i - step / 2), l["a"][1] + uy * (step * i - step / 2)
                for side in (1, -1):
                    x, y = cx - uy * off * side, cy + ux * off * side
                    if ok(x, y, step * 0.7):
                        put(x, y)
                        break
    grid = st.get("grid_mm", 4) * MM
    if grid and board:  # ③ 빈 곳 격자
        y = board[1] + grid / 2
        while y < board[3]:
            x = board[0] + grid / 2
            while x < board[2]:
                if ok(x, y, grid * 0.9):
                    put(x, y)
                x += grid
            y += grid
    return added


def plan_route(plan, dump, with_existing=False):
    d, r = build(plan, dump, with_existing)
    stitch = add_stitching(d, plan, r)
    d["vias"] += stitch
    opts = {k: r[k] for k in rc.DEFAULTS}
    issues = rc.check(d, opts)
    issues["K"] = keepout_issues(d, plan, r)
    fails = [f"{k} {msg}" for k, msgs in issues.items() for msg in msgs]
    out = {"tracks": [{"net": l["net"], "layer": l["layer"], "a": l["a"], "b": l["b"], "w": l["w"]}
                      for l in d["lines"] if not l.get("existing")],
           "vias": [{"net": v["net"], "x": v["x"], "y": v["y"], "d": round(v["d"], 2), "h": round(v.get("h") or v["d"] / 2, 2)}
                    for v in d["vias"] if not v.get("existing")],
           "stitch_count": len(stitch), "layers": rc.layer_summary(d), "fails": fails}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--pads", help="pcb_route_check.py --save 로 만든 덤프 (없으면 브리지에서 읽음)")
    ap.add_argument("-o", "--output", default="route_out.json")
    ap.add_argument("--with-existing", action="store_true", help="이미 그려진 선·비아도 장애물로 넣는다")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    if a.pads:
        dump = json.load(open(a.pads))
        dump = dump.get("result", dump)
    else:
        from eda_exec import execute
        res = execute(rc.DUMP_JS)
        if not res.get("success"):
            sys.exit(f"조회 실패: {str(res)[:500]}")
        dump = res["result"]
    out = plan_route(plan, dump, a.with_existing)
    json.dump(out, open(a.output, "w"), ensure_ascii=False, indent=1)
    print("\n".join(out["fails"]) if out["fails"] else "검사 통과")
    lay = out["layers"]
    print(f"선 {len(out['tracks'])}개, 비아 {len(out['vias'])}개 (GND 스티칭 {out['stitch_count']}), "
          f"GND 면 쪽 구리 {lay['opposite_side_copper_mm']} mm → {a.output}")
    raise SystemExit(1 if out["fails"] else 0)


if __name__ == "__main__":
    main()
