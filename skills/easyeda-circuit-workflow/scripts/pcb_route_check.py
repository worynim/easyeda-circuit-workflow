#!/usr/bin/env python3
"""배선 결과를 텍스트로 요약하고 PASS/FAIL 표를 만든다 (references/pcb-rules.md "검토 방법").

사용법:
  python3 scripts/pcb_route_check.py            # 현재 PCB
  python3 scripts/pcb_route_check.py --json     # 요약과 문제 목록을 JSON으로
  python3 scripts/pcb_route_check.py --from dump.json   # 저장해 둔 덤프로 (오프라인)

검사:
  A 각도   선이 0°/45°/90°가 아닌 것 (W1)
  B 떠 있는 끝  선 끝이 같은 넷의 다른 선·비아·패드에 닿지 않는 것 (선 조각, 덜 이어진 선)
  C 나뉜 직선  같은 넷·층·폭의 두 선이 한 점에서 일직선으로 이어지는데 그 점에 다른 것이 없음 (하나로 합칠 수 있음)
  D 비아    비아가 같은 넷의 선이나 패드에 닿지 않는 것 (GND 스티칭 비아는 면에 붙으므로 GND는 제외)
  E 꺾임    같은 넷·층의 두 선이 패드·비아 없이 만나는 점에서 90° 이하로 꺾이는 것 (W1).
            A는 선분 하나의 각도만 보므로 0°+90° 두 선이 만드는 직각은 A로 잡히지 않는다
  F 사각 패드 진입  SMD 사각 패드에 45° 선이 붙은 것 (W20). 스루홀 패드(둥근·사각 모두)는 예외
  G 떠 있는 구리  채우기(pour) 조각 안에 같은 넷의 패드·비아·선 끝이 2개 미만인 것 (W28).
            0개면 어디에도 안 닿은 섬, 1개면 한 점에만 닿은 조각. 섬 유지(preserve islands)를 켠 pour도 알린다.
            채우기를 다시 만든 뒤(rebuildAllCopperRegions) 돌린다

끊긴 넷(연결 안 됨)은 이 스크립트가 아니라 pcb_drc.py의 DRC 위반 목록으로 판정한다.
단위는 mil (선·비아·패드 getter 기준). 레이어: 1 Top, 2 Bottom, 12 Multi(스루홀).
"""
import argparse
import json
import math
import sys

TOL = 1.0          # 끝점이 같다고 볼 거리 (mil)
ANGLE_TOL = 0.5    # 각도 허용 오차 (도)
STITCH_NETS = {"GND"}

DUMP_JS = """
const out = { lines: [], vias: [], pads: [] };
for (const l of await eda.pcb_PrimitiveLine.getAll()) {
  const layer = l.getState_Layer();
  if (layer !== 1 && layer !== 2) continue;
  out.lines.push({ id: l.getState_PrimitiveId(), net: l.getState_Net() || "", layer,
    a: [l.getState_StartX(), l.getState_StartY()], b: [l.getState_EndX(), l.getState_EndY()], w: l.getState_LineWidth() });
}
for (const v of await eda.pcb_PrimitiveVia.getAll())
  out.vias.push({ id: v.getState_PrimitiveId(), net: v.getState_Net() || "", x: v.getState_X(), y: v.getState_Y(), d: v.getState_Diameter() });
for (const c of await eda.pcb_PrimitiveComponent.getAll())
  for (const p of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId()) || []))
    out.pads.push({ des: c.getState_Designator(), n: p.getState_PadNumber(), net: p.getState_Net() || "",
      x: p.getState_X(), y: p.getState_Y(), layer: p.getState_Layer(), pad: p.getState_Pad() });
out.pours = [];
for (const p of (await eda.pcb_PrimitivePour.getAll()) || [])
  out.pours.push({ id: p.getState_PrimitiveId(), net: p.getState_Net() || "", layer: p.getState_Layer(),
    name: p.getState_PourName ? p.getState_PourName() : "", keepIslands: !!(p.getState_PreserveSilos && p.getState_PreserveSilos()) });
out.fills = [];
for (const q of (await eda.pcb_PrimitivePoured.getAll()) || [])
  for (const f of (q.getState_PourFills() || []))
    if (f.fill && f.path) out.fills.push({ pour: q.getState_PourPrimitiveId(), layer: q.getState_Layer(), path: f.path.getSource() });
return out;
"""


def dist(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def pad_radius(pad):
    shape = pad.get("pad") or []
    nums = [v for v in shape[1:3] if isinstance(v, (int, float))]
    return (max(nums) / 2 if nums else 10) + TOL


def on_layer(obj_layer, layer):
    return obj_layer == layer or obj_layer == 12


def point_on_segment(p, a, b):
    """p가 선분 ab 위(끝점 제외)에 있는가 — T 분기."""
    ab = dist(a, b)
    if ab < TOL:
        return False
    cross = abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / ab
    dot = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / ab
    return cross <= TOL and TOL < dot < ab - TOL


def angle_ok(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    if abs(dx) < TOL and abs(dy) < TOL:
        return True
    ang = math.degrees(math.atan2(dy, dx)) % 45
    return min(ang, 45 - ang) <= ANGLE_TOL


def axis_aligned(a, b):
    return abs(a[0] - b[0]) < TOL or abs(a[1] - b[1]) < TOL


def direction(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy) or 1
    return dx / n, dy / n


def ring_points(src):
    """EasyEDA 단일 다각형 소스 배열을 꼭짓점 목록으로 바꾼다. 원호·곡선은 끝점만 쓴다(근사)."""
    if src and src[0] == "R":
        x, y, w, h = src[1:5]
        return [(x, y), (x + w, y), (x + w, y - h), (x, y - h)]
    if src and src[0] == "CIRCLE":
        cx, cy, r = src[1:4]
        return [(cx + r * math.cos(k * math.pi / 8), cy + r * math.sin(k * math.pi / 8)) for k in range(16)]
    pts, nums, skip = [], [], 0
    for t in src:
        if isinstance(t, str):
            nums = []
            skip = {"ARC": 1, "CARC": 1}.get(t, 0)  # 원호 각도는 건너뛴다
            continue
        if skip:
            skip -= 1
            continue
        nums.append(t)
        if len(nums) == 2:
            pts.append(tuple(nums))
            nums = []
    return pts


def rings(src):
    """getSource() 결과: 단일 다각형이면 [..], 복합이면 [[..], [..]]. 첫째가 바깥, 나머지는 구멍."""
    if src and isinstance(src[0], list):
        return [ring_points(r) for r in src]
    return [ring_points(src)]


def inside(pt, poly):
    x, y = pt
    c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def in_fill(pt, rs):
    return bool(rs) and inside(pt, rs[0]) and not any(inside(pt, h) for h in rs[1:])


def check_pours(d):
    """G: 채우기 조각마다 같은 넷 연결점(패드·비아·선 끝) 수를 센다."""
    out = []
    pours = {p["id"]: p for p in d.get("pours") or []}
    for p in pours.values():
        if p.get("keepIslands"):
            out.append(f"{p['net']} L{p['layer']} pour {p.get('name') or p['id']}: 섬 유지가 켜져 있음")
    for f in d.get("fills") or []:
        p = pours.get(f.get("pour"), {})
        net, layer = p.get("net", f.get("net", "")), f.get("layer", p.get("layer"))
        rs = rings(f.get("path") or [])
        if not rs or len(rs[0]) < 3:
            continue
        n = sum(1 for v in d["vias"] if v["net"] == net and in_fill((v["x"], v["y"]), rs))
        n += sum(1 for q in d["pads"] if q["net"] == net and on_layer(q["layer"], layer) and in_fill((q["x"], q["y"]), rs))
        n += sum(1 for l in d["lines"] if l["net"] == net and l["layer"] == layer
                 for e in ("a", "b") if in_fill(l[e], rs))
        if n < 2:
            xs, ys = [q[0] for q in rs[0]], [q[1] for q in rs[0]]
            what = "어디에도 안 닿은 섬" if n == 0 else "한 점에만 닿음"
            out.append(f"{net} L{layer} 조각 ({min(xs):.0f},{min(ys):.0f})-({max(xs):.0f},{max(ys):.0f}): {what}")
    return out


def check(d):
    lines, vias, pads = d["lines"], d["vias"], d["pads"]
    issues = {"A": [], "B": [], "C": [], "D": [], "E": [], "F": [], "G": check_pours(d)}

    def touching(pt, layer, net, skip_id):
        """pt에 닿는 같은 넷의 물체 목록 (선 끝, 선 중간, 비아, 패드)."""
        hits = []
        for l in lines:
            if l["id"] == skip_id or l["net"] != net or l["layer"] != layer:
                continue
            if dist(pt, l["a"]) <= TOL or dist(pt, l["b"]) <= TOL:
                hits.append(("end", l))
            elif point_on_segment(pt, l["a"], l["b"]):
                hits.append(("mid", l))
        for v in vias:
            if v["net"] == net and dist(pt, (v["x"], v["y"])) <= (v.get("d") or 20) / 2 + TOL:
                hits.append(("via", v))
        for p in pads:
            if p["net"] == net and on_layer(p["layer"], layer) and dist(pt, (p["x"], p["y"])) <= pad_radius(p):
                hits.append(("pad", p))
        return hits

    for l in lines:
        tag = f"{l['net'] or '(넷 없음)'} L{l['layer']} ({l['a'][0]:.0f},{l['a'][1]:.0f})-({l['b'][0]:.0f},{l['b'][1]:.0f})"
        if not angle_ok(l["a"], l["b"]):
            issues["A"].append(tag)
        for end in ("a", "b"):
            hits = touching(l[end], l["layer"], l["net"], l["id"])
            if not hits:
                issues["B"].append(f"{tag} 끝 {end.upper()}")
            ends = [h[1] for h in hits if h[0] == "end"]
            others = [h for h in hits if h[0] != "end"]
            if len(ends) == 1 and not others:
                m = ends[0]
                if m["w"] == l["w"] and l["id"] < m["id"]:
                    u = direction(l["a"], l["b"])
                    v = direction(m["a"], m["b"])
                    if abs(abs(u[0] * v[0] + u[1] * v[1]) - 1) < 1e-4:
                        issues["C"].append(f"{tag} + 다음 선")
                if l["id"] < m["id"]:
                    corner = l[end]
                    far_l = l["b"] if end == "a" else l["a"]
                    far_m = m["b"] if dist(corner, m["a"]) <= TOL else m["a"]
                    u, v = direction(corner, far_l), direction(corner, far_m)
                    inner = math.degrees(math.acos(max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))))
                    if inner <= 90 + ANGLE_TOL:
                        issues["E"].append(f"{tag} 끝 {end.upper()} 꺾임 {inner:.0f}°")
            for h in others:
                if h[0] != "pad":
                    continue
                p = h[1]
                shape = (p.get("pad") or [""])[0]
                if p["layer"] in (1, 2) and str(shape).upper() == "RECT" and not axis_aligned(l["a"], l["b"]):
                    issues["F"].append(f"{tag} → {p['des']}.{p['n']}")

    for v in vias:
        if v["net"] in STITCH_NETS:
            continue
        pt = (v["x"], v["y"])
        r = (v.get("d") or 20) / 2 + TOL
        touched = any(l["net"] == v["net"] and (dist(pt, l["a"]) <= r or dist(pt, l["b"]) <= r) for l in lines)
        touched = touched or any(p["net"] == v["net"] and dist(pt, (p["x"], p["y"])) <= pad_radius(p) for p in pads)
        if not touched:
            issues["D"].append(f"{v['net'] or '(넷 없음)'} 비아 ({v['x']:.0f},{v['y']:.0f})")
    return issues


def summary(d):
    nets = {}
    for l in d["lines"]:
        s = nets.setdefault(l["net"] or "(넷 없음)", {"lines": 0, "len_mm": 0.0, "vias": 0, "layers": set(), "widths": set()})
        s["lines"] += 1
        s["len_mm"] += dist(l["a"], l["b"]) * 0.0254
        s["layers"].add(l["layer"])
        s["widths"].add(round(l["w"] * 0.0254, 2))
    for v in d["vias"]:
        s = nets.setdefault(v["net"] or "(넷 없음)", {"lines": 0, "len_mm": 0.0, "vias": 0, "layers": set(), "widths": set()})
        s["vias"] += 1
    return {n: {"lines": s["lines"], "len_mm": round(s["len_mm"], 1), "vias": s["vias"],
                "layers": sorted(s["layers"]), "widths_mm": sorted(s["widths"])} for n, s in sorted(nets.items())}


NAMES = {"A": "각도 0/45/90°", "B": "떠 있는 선 끝", "C": "나뉜 직선", "D": "떠 있는 비아",
         "E": "90° 이하 꺾임", "F": "SMD 사각 패드 45° 진입", "G": "떠 있는 구리"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--from", dest="src", help="저장해 둔 덤프 JSON")
    ap.add_argument("--save", help="덤프를 파일로 저장")
    a = ap.parse_args()
    if a.src:
        d = json.load(open(a.src))
        d = d.get("result", d)
    else:
        from eda_exec import execute
        res = execute(DUMP_JS)
        if not res.get("success"):
            sys.exit(f"조회 실패: {str(res)[:500]}")
        d = res["result"]
    if a.save:
        json.dump(d, open(a.save, "w"), ensure_ascii=False)
    issues, summ = check(d), summary(d)
    if a.json:
        print(json.dumps({"summary": summ, "issues": issues}, ensure_ascii=False, indent=2))
    else:
        print(f"{'넷':<16} {'선':>4} {'길이mm':>7} {'비아':>4}  층    폭mm")
        for n, s in summ.items():
            print(f"{n:<16} {s['lines']:>4} {s['len_mm']:>7} {s['vias']:>4}  {s['layers']!s:<5} {s['widths_mm']}")
        print()
        for k, name in NAMES.items():
            print(f"{k} {name:<12} {'PASS' if not issues[k] else 'FAIL'} ({len(issues[k])})")
            for i in issues[k][:20]:
                print(f"    - {i}")
            if len(issues[k]) > 20:
                print(f"    ... 외 {len(issues[k]) - 20}건")
        print("\n끊긴 넷은 pcb_drc.py의 위반 목록으로 확인한다.")
    raise SystemExit(1 if any(issues.values()) else 0)


if __name__ == "__main__":
    main()
