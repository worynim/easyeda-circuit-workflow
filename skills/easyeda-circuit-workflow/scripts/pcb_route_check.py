#!/usr/bin/env python3
"""배선 결과를 텍스트로 요약하고 PASS/FAIL 표를 만든다 (references/pcb-rules.md "검토 방법").

사용법:
  python3 scripts/pcb_route_check.py            # 현재 PCB
  python3 scripts/pcb_route_check.py --json     # 요약과 문제 목록을 JSON으로
  python3 scripts/pcb_route_check.py --save dump.json   # 덤프를 저장 (pcb_plan_route.py 입력으로도 쓴다)
  python3 scripts/pcb_route_check.py --from dump.json   # 저장해 둔 덤프로 (오프라인)
  python3 scripts/pcb_route_check.py --clearance-mm 0.2 --edge-mm 0.3 --via-pad-mm 0.25 --smd-exit-mm 1.0

검사:
  A 각도   선이 0°/45°/90°가 아닌 것 (W1)
  B 떠 있는 끝  선 끝이 같은 넷의 다른 선·비아·패드에 닿지 않는 것 (선 조각, 덜 이어진 선)
  C 나뉜 직선  같은 넷·층·폭의 두 선이 한 점에서 일직선으로 이어지는데 그 점에 다른 것이 없음 (하나로 합칠 수 있음)
  D 비아    비아가 같은 넷의 선이나 패드에 닿지 않는 것 (GND 스티칭 비아는 면에 붙으므로 GND는 제외, 넷 없는 비아도 제외)
  E 꺾임    같은 넷·층의 두 선이 패드·비아 없이 만나는 점에서 90° 이하로 꺾이는 것 (W1),
            T 분기에서 가지가 줄기와 90°보다 작은 각(예각)을 이루는 것.
            패드·비아에서 만나는 선은 꺾임으로 보지 않는다
  F 사각 패드 진입  SMD 사각 패드에 패드 축이 아닌 방향(45° 등)으로 선이 붙은 것 (W20). 패드 회전을 반영한다.
            스루홀 패드(둥근·사각 모두)는 예외
  G SMD 출구  SMD 패드에서 축 방향으로 나온 선이 패드 가장자리에서 --smd-exit-mm(기본 1 mm) 안에 꺾이는 것 (W12).
            곧게 다른 패드·비아·T 분기로 이어지면 예외
  H 간격    다른 넷 구리(선·비아·패드) 사이 가장자리 간격이 --clearance-mm(기본 0.2 mm) 미만 (W4). 패드끼리는 보지 않는다
  I 비아-패드  비아 가장자리와 SMD 패드 가장자리 간격이 --via-pad-mm(기본 0.25 mm) 미만, 또는 패드 안 비아 (W11)
  J 외곽    선·비아가 보드 외곽 bbox에서 --edge-mm(기본 0.3 mm) 안에 있는 것 (W9). 외곽을 못 읽으면 건너뛴다
  K 떠 있는 구리  채우기(pour) 조각 안에 같은 넷의 패드·비아·선 끝이 2개 미만인 것 (W28).
            0개면 어디에도 안 닿은 섬, 1개면 한 점에만 닿은 조각. 섬 유지(preserve islands)를 켠 pour도 알린다.
            채우기를 다시 만든 뒤(rebuildAllCopperRegions) 돌린다. 채우기가 없으면 건너뛴다

요약에는 넷별 선·비아 수와, 층별 GND 아닌 구리 길이(W16 "반대면 구리 길이")가 나온다.
끊긴 넷(연결 안 됨)은 이 스크립트가 아니라 pcb_drc.py의 DRC 위반 목록으로 판정한다.
단위는 mil (선·비아·패드 getter 기준). 레이어: 1 Top, 2 Bottom, 11 Board Outline, 12 Multi(스루홀),
15–44 내층 1–30 (4층 보드면 15 = 2층, 16 = 3층). 덤프에는 구리층 목록(copperLayers)과
EasyEDA에 등록한 차동 쌍(diffPairs)도 들어간다.
고속·차동 쌍 검사는 pcb_hs_check.py가 이 덤프로 한다.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcb_geom import MM, Pad, corner_angle, dist, octilinear, point_seg_dist, seg_seg_dist  # noqa: E402

TOL = 1.0          # 끝점이 같다고 볼 거리 (mil)
ANGLE_TOL = 0.5    # 각도 허용 오차 (도)
STITCH_NETS = {"GND"}
DEFAULTS = {"clearance_mm": 0.2, "edge_mm": 0.3, "via_pad_mm": 0.25, "smd_exit_mm": 1.0}

DUMP_JS = """
const out = { lines: [], vias: [], pads: [], outline: [] };
for (const l of await eda.pcb_PrimitiveLine.getAll()) {
  const layer = l.getState_Layer();
  const a = [l.getState_StartX(), l.getState_StartY()], b = [l.getState_EndX(), l.getState_EndY()];
  if (layer === 11) { out.outline.push(a, b); continue; }
  if (layer !== 1 && layer !== 2 && !(layer >= 15 && layer <= 44)) continue;  // 윗면·아랫면·내층 1–30
  out.lines.push({ id: l.getState_PrimitiveId(), net: l.getState_Net() || "", layer, a, b, w: l.getState_LineWidth() });
}
try {
  const ol = (await eda.pcb_PrimitivePolyline.getAll()).filter(p => p.getState_Layer() === 11);
  if (ol.length) { const bb = await eda.pcb_Primitive.getPrimitivesBBox(ol.map(p => p.getState_PrimitiveId()));
    if (bb) out.outline.push([bb.minX, bb.minY], [bb.maxX, bb.maxY]); }
} catch (e) {}
for (const v of await eda.pcb_PrimitiveVia.getAll())
  out.vias.push({ id: v.getState_PrimitiveId(), net: v.getState_Net() || "", x: v.getState_X(), y: v.getState_Y(),
    d: v.getState_Diameter(), h: v.getState_HoleDiameter ? v.getState_HoleDiameter() : null });
for (const c of await eda.pcb_PrimitiveComponent.getAll())
  for (const p of (await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId()) || []))
    out.pads.push({ des: c.getState_Designator(), n: p.getState_PadNumber(), net: p.getState_Net() || "",
      x: p.getState_X(), y: p.getState_Y(), layer: p.getState_Layer(), pad: p.getState_Pad(),
      rot: p.getState_Rotation ? p.getState_Rotation() : 0 });
out.pours = [];
for (const p of (await eda.pcb_PrimitivePour.getAll()) || [])
  out.pours.push({ id: p.getState_PrimitiveId(), net: p.getState_Net() || "", layer: p.getState_Layer(),
    name: p.getState_PourName ? p.getState_PourName() : "", keepIslands: !!(p.getState_PreserveSilos && p.getState_PreserveSilos()) });
out.fills = [];
for (const q of (await eda.pcb_PrimitivePoured.getAll()) || [])
  for (const f of (q.getState_PourFills() || []))
    if (f.fill && f.path) out.fills.push({ pour: q.getState_PourPrimitiveId(), layer: q.getState_Layer(), path: f.path.getSource() });
out.copperLayers = [];
try { for (const L of (await eda.pcb_Layer.getAllLayers()) || [])
  if (L.id === 1 || L.id === 2 || (L.id >= 15 && L.id <= 44))
    out.copperLayers.push({ id: L.id, name: L.name, type: L.type, status: L.layerStatus }); } catch (e) {}
out.diffPairs = [];
try { for (const p of (await eda.pcb_Drc.getAllDifferentialPairs()) || [])
  out.diffPairs.push({ name: p.name, p: p.positiveNet, n: p.negativeNet }); } catch (e) {}
return out;
"""


def board_bbox(d):
    """덤프의 외곽 점들 → (x0, y0, x1, y1). 없으면 d["board"], 그것도 없으면 None."""
    if d.get("board"):
        return tuple(d["board"])
    pts = d.get("outline") or []
    if len(pts) < 2:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def point_on_segment(p, a, b):
    """p가 선분 ab 위(끝점 제외)에 있는가 — T 분기."""
    ab = dist(a, b)
    if ab < TOL:
        return False
    cross = abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / ab
    dot = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / ab
    return cross <= TOL and TOL < dot < ab - TOL


def angle_ok(a, b):
    return octilinear(a, b, ANGLE_TOL)


def direction(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy) or 1
    return dx / n, dy / n


def collinear(l, m):
    u, v = direction(l["a"], l["b"]), direction(m["a"], m["b"])
    return abs(abs(u[0] * v[0] + u[1] * v[1]) - 1) < 1e-4


def bbox_gap(b1, b2):
    return max(b1[0] - b2[2], b2[0] - b1[2], b1[1] - b2[3], b2[1] - b1[3], 0)


def line_bbox(l):
    hw = l["w"] / 2
    return (min(l["a"][0], l["b"][0]) - hw, min(l["a"][1], l["b"][1]) - hw,
            max(l["a"][0], l["b"][0]) + hw, max(l["a"][1], l["b"][1]) + hw)


def via_r(v):
    return (v.get("d") or 24) / 2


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
    """K: 채우기 조각마다 같은 넷 연결점(패드·비아·선 끝) 수를 센다."""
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
        n += sum(1 for q in d["pads"] if q.get("net") == net and q.get("layer", 1) in (layer, 12)
                 and in_fill((q["x"], q["y"]), rs))
        n += sum(1 for l in d["lines"] if l["net"] == net and l["layer"] == layer
                 for e in ("a", "b") if in_fill(l[e], rs))
        if n < 2:
            xs, ys = [q[0] for q in rs[0]], [q[1] for q in rs[0]]
            what = "어디에도 안 닿은 섬" if n == 0 else "한 점에만 닿음"
            out.append(f"{net} L{layer} 조각 ({min(xs):.0f},{min(ys):.0f})-({max(xs):.0f},{max(ys):.0f}): {what}")
    return out


def check(d, opts=None):
    o = dict(DEFAULTS, **(opts or {}))
    clr, edge, vpg, smd_exit = (o["clearance_mm"] * MM, o["edge_mm"] * MM, o["via_pad_mm"] * MM, o["smd_exit_mm"] * MM)
    lines, vias = d["lines"], d["vias"]
    pads = [Pad.from_dump(p) for p in d["pads"]]
    issues = {k: [] for k in "ABCDEFGHIJ"}
    issues["K"] = check_pours(d)

    def tag_of(l):
        return f"{l['net'] or '(넷 없음)'} L{l['layer']} ({l['a'][0]:.0f},{l['a'][1]:.0f})-({l['b'][0]:.0f},{l['b'][1]:.0f})"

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
            if v["net"] == net and dist(pt, (v["x"], v["y"])) <= via_r(v) + TOL:
                hits.append(("via", v))
        for p in pads:
            if p.net == net and p.on_layer(layer) and p.contains(pt, TOL):
                hits.append(("pad", p))
        return hits

    def far_end(l, pt):
        return l["b"] if dist(pt, l["a"]) <= TOL else l["a"]

    def smd_exit_issue(l, end, p):
        """패드에서 곧게 나온 거리가 smd_exit보다 짧은데 꺾이면 설명 문자열."""
        start = l[end]
        u = direction(start, far_end(l, start))
        lx, ly = p.local((p.x + u[0], p.y + u[1]))
        to_edge = (p.w / 2 if abs(lx) >= abs(ly) else p.h / 2) if p.kind != "circle" else p.w / 2
        cur, far, total, seen = l, far_end(l, start), dist(start, far_end(l, start)), {l["id"]}
        while True:
            hits = touching(far, cur["layer"], cur["net"], cur["id"])
            if any(h[0] in ("via", "pad", "mid") for h in hits):
                return None
            ends = [h[1] for h in hits if h[0] == "end" and h[1]["id"] not in seen]
            if len(ends) == 1 and collinear(cur, ends[0]):
                cur = ends[0]
                seen.add(cur["id"])
                nxt = far_end(cur, far)
                total += dist(far, nxt)
                far = nxt
                continue
            if not ends:
                return None
            straight = total - to_edge
            return f"꺾기 전 직진 {straight / MM:.2f} mm < {smd_exit / MM:.2f} mm" if straight < smd_exit - TOL else None

    for l in lines:
        tag = tag_of(l)
        if not angle_ok(l["a"], l["b"]):
            issues["A"].append(tag)
        for end in ("a", "b"):
            hits = touching(l[end], l["layer"], l["net"], l["id"])
            if not hits:
                issues["B"].append(f"{tag} 끝 {end.upper()}")
            ends = [h[1] for h in hits if h[0] == "end"]
            others = [h for h in hits if h[0] != "end"]
            far_l = l["b"] if end == "a" else l["a"]
            if len(ends) == 1 and not others:
                m = ends[0]
                if m["w"] == l["w"] and l["id"] < m["id"] and collinear(l, m):
                    issues["C"].append(f"{tag} + 다음 선")
                if l["id"] < m["id"]:
                    inner = corner_angle(l[end], far_l, far_end(m, l[end]))
                    if inner <= 90 + ANGLE_TOL:
                        issues["E"].append(f"{tag} 끝 {end.upper()} 꺾임 {inner:.0f}°")
            for kind, m in hits:  # T 분기: 가지(l)와 줄기(m)가 이루는 작은 쪽 각
                if kind == "mid" and not [h for h in hits if h[0] in ("via", "pad")]:
                    ang = min(corner_angle(l[end], far_l, m["a"]), corner_angle(l[end], far_l, m["b"]))
                    if ang < 90 - ANGLE_TOL:
                        issues["E"].append(f"{tag} 끝 {end.upper()} T 분기 예각 {ang:.0f}°")
            for kind, p in others:
                if kind != "pad" or not p.smd:
                    continue
                if p.kind == "rect" and not p.axis_aligned(l["a"], l["b"]):
                    issues["F"].append(f"{tag} → {p.des}.{p.num}")
                elif p.axis_aligned(l["a"], l["b"]):
                    g = smd_exit_issue(l, end, p)
                    if g:
                        issues["G"].append(f"{tag} {p.des}.{p.num} {g}")

    # D: 떠 있는 비아
    for v in vias:
        if v["net"] in STITCH_NETS or not v["net"]:  # 넷 없는 비아는 고정 구멍 등으로 본다
            continue
        pt = (v["x"], v["y"])
        r = via_r(v) + TOL
        touched = any(l["net"] == v["net"] and (dist(pt, l["a"]) <= r or dist(pt, l["b"]) <= r) for l in lines)
        touched = touched or any(p.net == v["net"] and p.contains(pt, via_r(v)) for p in pads)
        if not touched:
            issues["D"].append(f"{v['net'] or '(넷 없음)'} 비아 ({v['x']:.0f},{v['y']:.0f})")

    # H: 다른 넷 구리 간격
    lb = [(l, line_bbox(l)) for l in lines]
    pb = [(p, p.bbox()) for p in pads]
    vb = [(v, (v["x"] - via_r(v), v["y"] - via_r(v), v["x"] + via_r(v), v["y"] + via_r(v))) for v in vias]

    def differ(n1, n2):
        return n1 != n2 or not n1

    def short(gap):
        return gap < clr - 0.1

    for i, (l, b) in enumerate(lb):
        hw = l["w"] / 2
        for m, mb in lb[i + 1:]:
            if m["layer"] == l["layer"] and differ(l["net"], m["net"]) and bbox_gap(b, mb) < clr:
                gap = seg_seg_dist(l["a"], l["b"], m["a"], m["b"]) - hw - m["w"] / 2
                if short(gap):
                    issues["H"].append(f"{tag_of(l)} ↔ {tag_of(m)} {gap / MM:.2f} mm")
        for v, vbb in vb:
            if differ(l["net"], v["net"]) and bbox_gap(b, vbb) < clr:
                gap = point_seg_dist((v["x"], v["y"]), l["a"], l["b"]) - hw - via_r(v)
                if short(gap):
                    issues["H"].append(f"{tag_of(l)} ↔ 비아 {v['net'] or '(넷 없음)'} ({v['x']:.0f},{v['y']:.0f}) {gap / MM:.2f} mm")
        for p, ppb in pb:
            if p.on_layer(l["layer"]) and differ(l["net"], p.net) and bbox_gap(b, ppb) < clr:
                gap = p.seg_dist(l["a"], l["b"]) - hw
                if short(gap):
                    issues["H"].append(f"{tag_of(l)} ↔ {p.des}.{p.num} {gap / MM:.2f} mm")
    for i, (v, b) in enumerate(vb):
        for w, wb in vb[i + 1:]:
            if differ(v["net"], w["net"]) and bbox_gap(b, wb) < clr:
                gap = dist((v["x"], v["y"]), (w["x"], w["y"])) - via_r(v) - via_r(w)
                if short(gap):
                    issues["H"].append(f"비아 {v['net']} ({v['x']:.0f},{v['y']:.0f}) ↔ 비아 {w['net']} {gap / MM:.2f} mm")
        for p, ppb in pb:
            if not p.smd and differ(v["net"], p.net) and bbox_gap(b, ppb) < clr:
                gap = p.edge_dist((v["x"], v["y"])) - via_r(v)
                if short(gap):
                    issues["H"].append(f"비아 {v['net']} ({v['x']:.0f},{v['y']:.0f}) ↔ {p.des}.{p.num} {gap / MM:.2f} mm")
            # I: 비아-SMD 패드 (넷과 관계없이)
            if p.smd and bbox_gap(b, ppb) < vpg:
                gap = p.edge_dist((v["x"], v["y"])) - via_r(v)
                if gap < vpg - 0.1:
                    what = "패드 안 비아" if p.edge_dist((v["x"], v["y"])) < 0 else f"간격 {gap / MM:.2f} mm"
                    issues["I"].append(f"비아 {v['net'] or '(넷 없음)'} ({v['x']:.0f},{v['y']:.0f}) ↔ {p.des}.{p.num} {what}")

    # J: 보드 외곽
    bb = board_bbox(d)
    if bb:
        x0, y0, x1, y1 = bb

        def edge_gap(pt, r):
            return min(pt[0] - x0, x1 - pt[0], pt[1] - y0, y1 - pt[1]) - r

        for l in lines:
            g = min(edge_gap(l["a"], l["w"] / 2), edge_gap(l["b"], l["w"] / 2))
            if g < edge - 0.1:
                issues["J"].append(f"{tag_of(l)} 외곽까지 {g / MM:.2f} mm")
        for v in vias:
            g = edge_gap((v["x"], v["y"]), via_r(v))
            if g < edge - 0.1:
                issues["J"].append(f"비아 {v['net']} ({v['x']:.0f},{v['y']:.0f}) 외곽까지 {g / MM:.2f} mm")
    return issues


def summary(d):
    nets = {}
    for l in d["lines"]:
        s = nets.setdefault(l["net"] or "(넷 없음)", {"lines": 0, "len_mm": 0.0, "vias": 0, "layers": set(), "widths": set()})
        s["lines"] += 1
        s["len_mm"] += dist(l["a"], l["b"]) / MM
        s["layers"].add(l["layer"])
        s["widths"].add(round(l["w"] / MM, 2))
    for v in d["vias"]:
        s = nets.setdefault(v["net"] or "(넷 없음)", {"lines": 0, "len_mm": 0.0, "vias": 0, "layers": set(), "widths": set()})
        s["vias"] += 1
    return {n: {"lines": s["lines"], "len_mm": round(s["len_mm"], 1), "vias": s["vias"],
                "layers": sorted(s["layers"]), "widths_mm": sorted(s["widths"])} for n, s in sorted(nets.items())}


def layer_summary(d):
    """W16: 층별 GND 아닌 구리 길이. 짧은 쪽이 'GND 면 쪽(반대면)'이고 그 길이가 반대면 구리 길이다."""
    by, inner = {1: 0.0, 2: 0.0}, {}
    for l in d["lines"]:
        if l["net"] not in STITCH_NETS:
            tgt = by if l["layer"] in (1, 2) else inner
            tgt[l["layer"]] = tgt.get(l["layer"], 0.0) + dist(l["a"], l["b"]) / MM
    signal_vias = sum(1 for v in d["vias"] if v["net"] not in STITCH_NETS)
    minor = min(by, key=by.get)
    out = {"top_mm": round(by[1], 1), "bottom_mm": round(by[2], 1), "gnd_side": "top" if minor == 1 else "bottom",
           "opposite_side_copper_mm": round(by[minor], 1), "signal_vias": signal_vias}
    if inner:  # 4층 이상: 내층 구리 길이 (GND 면 층에 선이 있으면 M3 위반 후보)
        out["inner_mm"] = {f"L{k}": round(v, 1) for k, v in sorted(inner.items())}
    return out


NAMES = {"A": "각도 0/45/90°", "B": "떠 있는 선 끝", "C": "나뉜 직선", "D": "떠 있는 비아",
         "E": "90° 이하 꺾임", "F": "SMD 사각 패드 축 밖 진입", "G": "SMD 출구 직진 부족",
         "H": "구리 간격", "I": "비아-패드 간격", "J": "외곽 여백", "K": "떠 있는 구리"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--from", dest="src", help="저장해 둔 덤프 JSON")
    ap.add_argument("--save", help="덤프를 파일로 저장")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k.replace("_", "-"), type=float, default=v)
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
    opts = {k: getattr(a, k) for k in DEFAULTS}
    issues, summ, lay = check(d, opts), summary(d), layer_summary(d)
    skipped = [] if board_bbox(d) else ["J"]
    if a.json:
        print(json.dumps({"summary": summ, "layers": lay, "issues": issues, "skipped": skipped}, ensure_ascii=False, indent=2))
    else:
        print(f"{'넷':<16} {'선':>4} {'길이mm':>7} {'비아':>4}  층    폭mm")
        for n, s in summ.items():
            print(f"{n:<16} {s['lines']:>4} {s['len_mm']:>7} {s['vias']:>4}  {s['layers']!s:<5} {s['widths_mm']}")
        print(f"\n층별 GND 아닌 구리: 윗면 {lay['top_mm']} mm / 아랫면 {lay['bottom_mm']} mm, "
              f"GND 면 쪽({lay['gnd_side']}) 구리 {lay['opposite_side_copper_mm']} mm, 신호 비아 {lay['signal_vias']}개 (W16)")
        if lay.get("inner_mm"):
            print(f"내층 GND 아닌 구리: {lay['inner_mm']} — 4층 이상은 W16 대신 high-speed-rules.md M 규칙 (GND 면 층에는 선 없음)")
        print()
        for k, name in NAMES.items():
            state = "SKIP" if k in skipped else ("PASS" if not issues[k] else "FAIL")
            print(f"{k} {name:<14} {state} ({len(issues[k])})")
            for i in issues[k][:20]:
                print(f"    - {i}")
            if len(issues[k]) > 20:
                print(f"    ... 외 {len(issues[k]) - 20}건")
        print("\n끊긴 넷은 pcb_drc.py의 위반 목록으로 확인한다.")
    raise SystemExit(1 if any(issues.values()) else 0)


if __name__ == "__main__":
    main()
