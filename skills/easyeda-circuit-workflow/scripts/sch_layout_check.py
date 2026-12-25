#!/usr/bin/env python3
"""Check layout rules on the currently open schematic page (references/schematic-rules.md).

Usage:
  python3 scripts/sch_layout_check.py                 # whole page
  python3 scripts/sch_layout_check.py --parts J1,R1,D1 # given parts + connected wires/flags only
  python3 scripts/sch_layout_check.py --json          # stats and violation list as JSON
  python3 scripts/sch_layout_check.py --page 2        # 2nd sheet (number or sheet name)
  python3 scripts/sch_layout_check.py --all-pages     # every sheet in turn
  python3 scripts/sch_layout_check.py --title-block 458,15,1160,191   # give the title block position directly

Checks: title block/frame margin (L6), wire length and bends (L4), density (L7),
same-net port height alignment (L5), label position (L10), 5-unit grid (L8), power/GND port direction (R3), 4-way junctions (L9),
wires passing over part symbols (L12), mergeable straight segments and wires with floating ends (L15).
Coordinate unit 1 = 10 mil. y is + upward.
The title block is assumed to sit at the same size in the sheet's bottom-right corner regardless of sheet size, and is
computed from the sheet (frame) bbox (based on values measured on screen for A4). Sheets with the title block turned off are not checked. The position used appears in stats title_block.
"""
import argparse
import json
from collections import Counter

import outcap
from eda_exec import execute, open_sch_js

# The title block measured on an A4 sheet, (458, 15)-(1160, 191), converted relative to the sheet's bottom-right corner
TITLE_SIZE = (702, 176)          # width, height
TITLE_INSET = (10, 15)           # distance from the right and bottom edges of the sheet bbox
TITLE_MARGIN = 30
FRAME_MARGIN = 50
MAX_BENDS, MAX_SEG = 1, 100
MAX_AREA_PER_PART = 6000
LABEL_GAP = 10  # maximum distance between label and part bbox
ALIGN_DY, ALIGN_DX = 30, 150  # height difference within 3 grids and within 150 horizontally → should be aligned
GROUND_NAMES = {"VSS", "VEE", "0V", "COM"}  # nets drawn with a ground symbol even without GND in the name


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
    """Starting from the given parts' pins, collect the primitives connected through wires and net flags."""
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
    """Sheet bbox → title block (minX, minY, maxX, maxY)."""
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
        # look at each primitive that overlaps or is near the title block (checking only the overall bbox would also flag empty space beside the title block)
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
            issues.append(f"L6 {name}: gap to title block {g} < {TITLE_MARGIN}")
    frame_gap = min(bb[0] - sheet["minX"], bb[1] - sheet["minY"], sheet["maxX"] - bb[2], sheet["maxY"] - bb[3])
    stats["frame_gap"] = round(frame_gap, 1)
    if frame_gap < FRAME_MARGIN:
        issues.append(f"L6 frame margin {frame_gap:.0f} < {FRAME_MARGIN}")
    if stats["area_per_part"] > MAX_AREA_PER_PART:
        issues.append(f"L7 density: area per part {stats['area_per_part']} > {MAX_AREA_PER_PART}")

    total, nseg, vertex = 0, 0, Counter()
    for w in wires:
        segs = segments(w["line"])
        lens = [abs(a - c) + abs(b - d) for a, b, c, d in segs]
        total += sum(lens)
        nseg += len(segs)
        for a, b, c, d in segs:
            vertex[(a, b)] += 1
            vertex[(c, d)] += 1
        # bends = number of vertices where a horizontal segment meets a vertical segment
        touch = {}
        for a, b, c, d in segs:
            for pt in ((a, b), (c, d)):
                touch.setdefault(pt, set()).add("H" if b == d else "V")
        bends = sum(1 for dirs in touch.values() if dirs == {"H", "V"})
        if bends > MAX_BENDS:
            issues.append(f"L4 wire {w['id']} bends {bends} > {MAX_BENDS}")
        if max(lens) > MAX_SEG:
            issues.append(f"L4 wire {w['id']} segment {max(lens)} > {MAX_SEG}")
        if any(v % 5 for v in w["line"]):
            issues.append(f"L8 wire {w['id']} coordinates off the 5-unit grid")
    stats["wire_total"], stats["wire_segments"] = total, nseg
    for pt, n in vertex.items():
        if n >= 4:
            issues.append(f"L9 4-way junction {pt}")

    for c in comps + flags:
        if c["x"] % 5 or c["y"] % 5:
            issues.append(f"L8 {c.get('des') or c.get('net')} coordinates off the 5-unit grid")
    for f in flags:
        px, py = f["pins"][0]
        b = f["bbox"]
        is_gnd = is_ground(f.get("net"))
        if f["rot"] % 360 != 0 or (is_gnd and b["maxY"] > py + 1) or (not is_gnd and b["minY"] < py - 1):
            issues.append(f"R3 port direction: {f.get('net')} @({px},{py})")
    # L10: Designator/Value to the right or below-right of the part, within LABEL_GAP
    for c in comps:
        b = c["bbox"]
        for lab in c.get("labels", []):
            t = lab["bbox"]
            right = 0 <= t["minX"] - b["maxX"] <= LABEL_GAP and t["minY"] < b["maxY"] + LABEL_GAP and t["maxY"] > b["minY"] - LABEL_GAP
            below_right = 0 <= b["minY"] - t["maxY"] <= LABEL_GAP and t["minX"] >= (b["minX"] + b["maxX"]) / 2 - LABEL_GAP
            if not (right or below_right):
                issues.append(f"L10 {c.get('des')} {lab['key']} label not within {LABEL_GAP} to the right/below-right")

    # L5: nearby same-net ports should be at the same height
    for i, f in enumerate(flags):
        for g in flags[i + 1:]:
            dx, dy = abs(f["x"] - g["x"]), abs(f["y"] - g["y"])
            if f.get("net") == g.get("net") and 0 < dy <= ALIGN_DY and dx <= ALIGN_DX:
                issues.append(f"L5 {f.get('net')} port height difference {dy}: ({f['x']},{f['y']}) vs ({g['x']},{g['y']})")
    issues += wire_checks(comps, flags, wires)
    return issues, stats


def on_seg(pt, seg):
    """Whether pt lies on a horizontal/vertical segment (excluding endpoints)."""
    a, b, c, d = seg
    x, y = pt
    if b == d == y:
        return min(a, c) < x < max(a, c)
    if a == c == x:
        return min(b, d) < y < max(b, d)
    return False


def wire_checks(comps, flags, wires, shrink=2):
    """L12: wire passes over a part symbol. L15: mergeable straight segments, wires with floating ends."""
    issues = []
    segs = [(w["id"], sg) for w in wires for sg in segments(w["line"])]
    for c in comps:
        b = c["bbox"]
        x0, y0, x1, y1 = b["minX"] + shrink, b["minY"] + shrink, b["maxX"] - shrink, b["maxY"] - shrink
        if x0 >= x1 or y0 >= y1:
            continue
        for wid, (a, bb, cc, d) in segs:
            if min(a, cc) < x1 and max(a, cc) > x0 and min(bb, d) < y1 and max(bb, d) > y0:
                issues.append(f"L12 wire {wid} passes over the {c.get('des')} symbol")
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
            issues.append(f"L15 wire with floating end {orient[pt][0][0]} @{pt}")
        if n == 2 and pt not in pins and not through and orient[pt][0][1] == orient[pt][1][1]:
            issues.append(f"L15 straight segments can be merged @{pt} (wires {orient[pt][0][0]}, {orient[pt][1][0]})")
    return issues


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--parts", help="Designators of parts to check (comma-separated)")
    ap.add_argument("--json", action="store_true", help="stats and violation list as JSON")
    ap.add_argument("--page", help="sheet number (from 1) or sheet name. Default first sheet")
    ap.add_argument("--all-pages", action="store_true", help="check every sheet in turn")
    ap.add_argument("--title-block", help="title block minX,minY,maxX,maxY (computed from the sheet bbox if omitted)")
    outcap.add_args(ap)
    a = ap.parse_args()
    if a.all_pages:
        res = execute("return (await eda.dmt_Schematic.getAllSchematicPagesInfo()).length;")
        if not res.get("success"):
            raise SystemExit(f"Query failed: {res}")
        pages = [str(i) for i in range(1, res["result"] + 1)]
    else:
        pages = [a.page]
    results, total = [], 0
    for pg in pages:
        res = execute(open_sch_js(pg) + DUMP_JS)
        if not res.get("success"):
            raise SystemExit(f"Query failed: {res}")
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
        if not sheet:  # sheet without a frame: skip the margin check
            sheet = {"minX": -1e9, "minY": -1e9, "maxX": 1e9, "maxY": 1e9}
        issues, stats = check(comps, flags, wires, sheet, tb)
        total += len(issues)
        results.append({"page": data["page"]["name"], "stats": stats, "issues": issues})
    if a.json:
        print(json.dumps(results if a.all_pages else results[0], ensure_ascii=False, indent=2))
    else:
        lim, cut = outcap.limit_of(a), False
        for r in results:
            if len(results) > 1:
                print(f"[{r['page']}]")
            print(json.dumps(r["stats"], ensure_ascii=False))
            cut |= outcap.print_items(r["issues"], lim, "  - ")
            print(f"{len(r['issues'])} violation(s)")
        if cut:
            outcap.note_saved(outcap.save_full(results, "sch_layout_check"))
    raise SystemExit(1 if total else 0)


if __name__ == "__main__":
    main()
