#!/usr/bin/env python3
"""현재 열린 회로도 페이지의 배치 규칙을 검사한다 (references/schematic-rules.md).

사용법:
  python3 scripts/sch_layout_check.py                 # 페이지 전체
  python3 scripts/sch_layout_check.py --parts J1,R1,D1 # 지정 부품 + 연결된 와이어/플래그만
  python3 scripts/sch_layout_check.py --json          # 통계와 위반 목록을 JSON으로
  python3 scripts/sch_layout_check.py --page 2        # 2번째 시트 (번호 또는 시트 이름)
  python3 scripts/sch_layout_check.py --all-pages     # 모든 시트를 차례로
  python3 scripts/sch_layout_check.py --title-block 458,15,1160,191   # 타이틀 블록 위치를 직접 준다

검사 항목: 타이틀 블록/프레임 여백(L6), 와이어 길이·꺾임(L4), 밀도(L7),
같은 넷 포트 높이 정렬(L5), 라벨 위치(L10), 5단위 그리드(L8), 전원/GND 포트 방향(R3), 4방향 정션(R8),
와이어가 부품 심볼 위를 지나감(L12), 합칠 수 있는 일직선 세그먼트·끝이 떠 있는 와이어(L15).
좌표 단위 1 = 10 mil. y는 위쪽 +.
타이틀 블록은 시트 크기와 관계없이 시트 오른쪽 아래 모서리에 같은 크기로 붙는다고 보고, 시트(프레임) bbox에서
계산한다(A4 화면 실측값 기준). 시트에 타이틀 블록을 끈 경우는 검사하지 않는다. 쓴 위치는 통계 title_block에 나온다.
"""
import argparse
import json
from collections import Counter

from eda_exec import execute, open_sch_js

# A4 시트에서 실측한 타이틀 블록 (458, 15)-(1160, 191)을 시트 오른쪽 아래 모서리 기준으로 바꾼 값
TITLE_SIZE = (702, 176)          # 가로, 세로
TITLE_INSET = (10, 15)           # 시트 bbox 오른쪽·아래 가장자리에서 떨어진 거리
TITLE_MARGIN = 30
FRAME_MARGIN = 50
MAX_BENDS, MAX_SEG = 1, 100
MAX_AREA_PER_PART = 6000
LABEL_GAP = 10  # 라벨과 부품 bbox 사이 최대 거리
ALIGN_DY, ALIGN_DX = 30, 150  # 3그리드 이내 높이 차, 가로 150 이내면 같은 높이로 맞춘다
GROUND_NAMES = {"VSS", "VEE", "0V", "COM"}  # 이름에 GND가 없어도 접지 기호로 그리는 넷


def is_ground(net):
    n = (net or "").upper()
    return "GND" in n or n in GROUND_NAMES or n.startswith("VSS")

DUMP_JS = """
const out = { comps: [], wires: [] };
for (const c of await eda.sch_PrimitiveComponent.getAll()) {
  const id = c.getState_PrimitiveId();
  const pins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(id) || [];
  out.comps.push({ id, des: c.getState_Designator(), type: c.getState_ComponentType(),
    net: c.getState_Net(), x: c.getState_X(), y: c.getState_Y(), rot: c.getState_Rotation(),
    pins: pins.map(p => [p.getState_X(), p.getState_Y()]),
    bbox: await eda.sch_Primitive.getPrimitivesBBox([id]),
    labels: c.getState_ComponentType() !== "part" ? [] : await Promise.all(
      (await eda.sch_PrimitiveAttribute.getAll(id)).filter(a => a.getState_ValueVisible())
        .map(async a => ({ key: a.getState_Key(), bbox: await eda.sch_Primitive.getPrimitivesBBox([a.getState_PrimitiveId()]) }))) });
}
for (const w of await eda.sch_PrimitiveWire.getAll()) {
  const id = w.getState_PrimitiveId();
  out.wires.push({ id, line: w.getState_Line(), bbox: await eda.sch_Primitive.getPrimitivesBBox([id]) });
}
out.page = { name: __pg.name, showTitleBlock: __pg.showTitleBlock };
return out;
"""


def segments(line):
    return [tuple(line[i:i + 4]) for i in range(0, len(line), 4)]


def select(data, parts):
    """지정 부품의 핀에서 출발해 와이어와 넷 플래그를 따라 연결된 프리미티브를 모은다."""
    comps = [c for c in data["comps"] if c["type"] == "part" and c.get("des") in parts]
    points = {tuple(p) for c in comps for p in c["pins"]}
    wires, changed = [], True
    while changed:
        changed = False
        for w in data["wires"]:
            if w in wires:
                continue
            pts = {(s[i], s[i + 1]) for s in segments(w["line"]) for i in (0, 2)}
            if pts & points:
                wires.append(w)
                points |= pts
                changed = True
    flags = [c for c in data["comps"] if c["type"] == "netflag" and {tuple(p) for p in c["pins"]} & points]
    return comps, flags, wires


def union(boxes):
    return (min(b["minX"] for b in boxes), min(b["minY"] for b in boxes),
            max(b["maxX"] for b in boxes), max(b["maxY"] for b in boxes))


def title_block(sheet):
    """시트 bbox → 타이틀 블록 (minX, minY, maxX, maxY)."""
    x1 = sheet["maxX"] - TITLE_INSET[0]
    y0 = sheet["minY"] + TITLE_INSET[1]
    return (x1 - TITLE_SIZE[0], y0, x1, y0 + TITLE_SIZE[1])


def check(comps, flags, wires, sheet, tb=None):
    issues, stats = [], {}
    bb = union([c["bbox"] for c in comps + flags] + [w["bbox"] for w in wires])
    w_, h_ = bb[2] - bb[0], bb[3] - bb[1]
    stats["bbox"] = [round(v, 1) for v in bb]
    stats["size"] = [round(w_), round(h_)]
    stats["area_per_part"] = round(w_ * h_ / max(len(comps), 1))

    if tb:
        tx0, ty0, tx1, ty1 = tb
        stats["title_block"] = [round(v, 1) for v in tb]
        # 타이틀 블록과 겹치거나 가까운 프리미티브를 하나씩 본다 (전체 bbox만 보면 타이틀 블록 옆 빈칸도 걸린다)
        near = []
        for o in comps + flags + wires:
            b = o["bbox"]
            g = max(tx0 - b["maxX"], b["minX"] - tx1, ty0 - b["maxY"], b["minY"] - ty1, 0)
            if g < TITLE_MARGIN:
                near.append((round(g, 1), o.get("des") or o.get("net") or o.get("id")))
        gap_x = max(tx0 - bb[2], bb[0] - tx1, 0)
        gap_y = max(ty0 - bb[3], bb[1] - ty1, 0)
        stats["title_block_gap"] = round(max(gap_x, gap_y), 1)
        for g, name in sorted(near)[:10]:
            issues.append(f"L6 {name}: 타이틀 블록과 간격 {g} < {TITLE_MARGIN}")
    frame_gap = min(bb[0] - sheet["minX"], bb[1] - sheet["minY"], sheet["maxX"] - bb[2], sheet["maxY"] - bb[3])
    stats["frame_gap"] = round(frame_gap, 1)
    if frame_gap < FRAME_MARGIN:
        issues.append(f"L6 프레임 여백 {frame_gap:.0f} < {FRAME_MARGIN}")
    if stats["area_per_part"] > MAX_AREA_PER_PART:
        issues.append(f"L7 밀도: 부품당 면적 {stats['area_per_part']} > {MAX_AREA_PER_PART}")

    total, nseg, vertex = 0, 0, Counter()
    for w in wires:
        segs = segments(w["line"])
        lens = [abs(a - c) + abs(b - d) for a, b, c, d in segs]
        total += sum(lens)
        nseg += len(segs)
        for a, b, c, d in segs:
            vertex[(a, b)] += 1
            vertex[(c, d)] += 1
        # 꺾임 = 가로 세그먼트와 세로 세그먼트가 만나는 꼭짓점 수
        touch = {}
        for a, b, c, d in segs:
            for pt in ((a, b), (c, d)):
                touch.setdefault(pt, set()).add("H" if b == d else "V")
        bends = sum(1 for dirs in touch.values() if dirs == {"H", "V"})
        if bends > MAX_BENDS:
            issues.append(f"L4 와이어 {w['id']} 꺾임 {bends} > {MAX_BENDS}")
        if max(lens) > MAX_SEG:
            issues.append(f"L4 와이어 {w['id']} 세그먼트 {max(lens)} > {MAX_SEG}")
        if any(v % 5 for v in w["line"]):
            issues.append(f"L8 와이어 {w['id']} 좌표가 5단위 그리드 밖")
    stats["wire_total"], stats["wire_segments"] = total, nseg
    for pt, n in vertex.items():
        if n >= 4:
            issues.append(f"R8 4방향 정션 {pt}")

    for c in comps + flags:
        if c["x"] % 5 or c["y"] % 5:
            issues.append(f"L8 {c.get('des') or c.get('net')} 좌표가 5단위 그리드 밖")
    for f in flags:
        px, py = f["pins"][0]
        b = f["bbox"]
        is_gnd = is_ground(f.get("net"))
        if f["rot"] % 360 != 0 or (is_gnd and b["maxY"] > py + 1) or (not is_gnd and b["minY"] < py - 1):
            issues.append(f"R3 포트 방향: {f.get('net')} @({px},{py})")
    # L10: Designator/Value는 부품 오른쪽 또는 오른쪽 아래, LABEL_GAP 이내
    for c in comps:
        b = c["bbox"]
        for lab in c.get("labels", []):
            t = lab["bbox"]
            right = 0 <= t["minX"] - b["maxX"] <= LABEL_GAP and t["minY"] < b["maxY"] + LABEL_GAP and t["maxY"] > b["minY"] - LABEL_GAP
            below_right = 0 <= b["minY"] - t["maxY"] <= LABEL_GAP and t["minX"] >= (b["minX"] + b["maxX"]) / 2 - LABEL_GAP
            if not (right or below_right):
                issues.append(f"L10 {c.get('des')} {lab['key']} 라벨이 오른쪽/오른쪽 아래 {LABEL_GAP} 이내가 아님")

    # L5: 가까이 있는 같은 넷 포트는 높이를 맞춘다
    for i, f in enumerate(flags):
        for g in flags[i + 1:]:
            dx, dy = abs(f["x"] - g["x"]), abs(f["y"] - g["y"])
            if f.get("net") == g.get("net") and 0 < dy <= ALIGN_DY and dx <= ALIGN_DX:
                issues.append(f"L5 {f.get('net')} 포트 높이 차 {dy}: ({f['x']},{f['y']}) vs ({g['x']},{g['y']})")
    issues += wire_checks(comps, flags, wires)
    return issues, stats


def on_seg(pt, seg):
    """pt가 가로/세로 세그먼트 위(끝점 제외)에 있는가."""
    a, b, c, d = seg
    x, y = pt
    if b == d == y:
        return min(a, c) < x < max(a, c)
    if a == c == x:
        return min(b, d) < y < max(b, d)
    return False


def wire_checks(comps, flags, wires, shrink=2):
    """L12: 와이어가 부품 심볼 위를 지나감. L15: 합칠 수 있는 일직선 세그먼트, 끝이 떠 있는 와이어."""
    issues = []
    segs = [(w["id"], sg) for w in wires for sg in segments(w["line"])]
    for c in comps:
        b = c["bbox"]
        x0, y0, x1, y1 = b["minX"] + shrink, b["minY"] + shrink, b["maxX"] - shrink, b["maxY"] - shrink
        if x0 >= x1 or y0 >= y1:
            continue
        for wid, (a, bb, cc, d) in segs:
            if min(a, cc) < x1 and max(a, cc) > x0 and min(bb, d) < y1 and max(bb, d) > y0:
                issues.append(f"L12 와이어 {wid}가 {c.get('des')} 심볼 위를 지나감")
                break
    pins = {tuple(p) for c in comps + flags for p in c["pins"]}
    ends = Counter()
    orient = {}
    for wid, (a, b, c, d) in segs:
        o = "H" if b == d else "V"
        for pt in ((a, b), (c, d)):
            ends[pt] += 1
            orient.setdefault(pt, []).append((wid, o))
    for pt, n in ends.items():
        through = any(on_seg(pt, sg) for _, sg in segs)
        if n == 1 and pt not in pins and not through:
            issues.append(f"L15 끝이 떠 있는 와이어 {orient[pt][0][0]} @{pt}")
        if n == 2 and pt not in pins and not through and orient[pt][0][1] == orient[pt][1][1]:
            issues.append(f"L15 일직선 세그먼트를 합칠 수 있음 @{pt} (와이어 {orient[pt][0][0]}, {orient[pt][1][0]})")
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", help="검사할 부품 Designator (쉼표 구분)")
    ap.add_argument("--json", action="store_true", help="통계와 위반 목록을 JSON으로")
    ap.add_argument("--page", help="시트 번호(1부터) 또는 시트 이름. 기본 첫 시트")
    ap.add_argument("--all-pages", action="store_true", help="모든 시트를 차례로 검사")
    ap.add_argument("--title-block", help="타이틀 블록 minX,minY,maxX,maxY (주지 않으면 시트 bbox로 계산)")
    a = ap.parse_args()
    if a.all_pages:
        res = execute("return (await eda.dmt_Schematic.getAllSchematicPagesInfo()).length;")
        if not res.get("success"):
            raise SystemExit(f"조회 실패: {res}")
        pages = [str(i) for i in range(1, res["result"] + 1)]
    else:
        pages = [a.page]
    results, total = [], 0
    for pg in pages:
        res = execute(open_sch_js(pg) + DUMP_JS)
        if not res.get("success"):
            raise SystemExit(f"조회 실패: {res}")
        data = res["result"]
        sheet = next((c["bbox"] for c in data["comps"] if c["type"] == "sheet"), None)
        if a.parts:
            comps, flags, wires = select(data, set(a.parts.split(",")))
        else:
            comps = [c for c in data["comps"] if c["type"] == "part"]
            flags = [c for c in data["comps"] if c["type"] == "netflag"]
            wires = data["wires"]
        if not comps and not flags and not wires:
            results.append({"page": data["page"]["name"], "stats": {}, "issues": []})
            continue
        if a.title_block:
            tb = tuple(float(v) for v in a.title_block.split(","))
        elif sheet and data["page"].get("showTitleBlock") is not False:
            tb = title_block(sheet)
        else:
            tb = None
        if not sheet:  # 프레임이 없는 시트: 여백 검사는 건너뛴다
            sheet = {"minX": -1e9, "minY": -1e9, "maxX": 1e9, "maxY": 1e9}
        issues, stats = check(comps, flags, wires, sheet, tb)
        total += len(issues)
        results.append({"page": data["page"]["name"], "stats": stats, "issues": issues})
    if a.json:
        print(json.dumps(results if a.all_pages else results[0], ensure_ascii=False, indent=2))
    else:
        for r in results:
            if len(results) > 1:
                print(f"[{r['page']}]")
            print(json.dumps(r["stats"], ensure_ascii=False))
            for i in r["issues"]:
                print("  -", i)
            print(f"위반 {len(r['issues'])}건")
    raise SystemExit(1 if total else 0)


if __name__ == "__main__":
    main()
