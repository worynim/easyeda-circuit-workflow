#!/usr/bin/env python3
"""실크 글자 자리 찾기와 적용 (pcb-rules.md 실크 규칙 S, api-pitfalls.md "실크 겹침").

부품 외곽선 실크는 API로 좌표를 얻을 수 없으므로, Designator를 잠시 치운 상태에서 실크층만 찍은 그림을
장애물로 쓴다. 패드·선·비아·다른 글자·작은 부품 몸체도 장애물이다.

사용법:
  python3 scripts/pcb_silk_place.py                       # 모든 부품 Designator를 자동 배치하고 적용
  python3 scripts/pcb_silk_place.py silk.json             # 설정 파일로 (모듈 이름 글자, 보드 글자 등)
  python3 scripts/pcb_silk_place.py silk.json --dry-run   # 자리만 계산해 보여 주고 원래대로 되돌린다
  결과는 silk_out.json(기본, -o로 변경)에 남는다. Pillow(PIL)가 필요하다.

설정 JSON (단위 mil, 층 3 윗면 실크 / 4 아랫면 실크):
{
  "font_mm": 1.0, "line_mil": 6,
  "modules": ["U1"],          # 이 부품은 Designator를 숨기고 texts의 보드 글자로 이름을 적는다
  "skip": ["H1"],             # 건드리지 않을 부품
  "texts": [{"text": "U1 MCU", "layer": 3, "near": [700, 1900], "search_mil": 160}],
  "order": ["right", "below_right", "below", "above", "left"]   # 작은 부품 글자 후보 순서
}
규칙: 글자 높이 1 mm, 읽는 방향 0° 통일, 패드에서 띄우고, 보드 외곽 안쪽. 자리를 못 찾은 글자는 원래 자리로 돌려놓고 보고한다.
화면 색은 EasyEDA 기본 테마 기준이다(윗면 실크 노랑, 아랫면 실크 초록, 외곽선 보라). 테마를 바꿨으면 SILK_COLORS를 고친다.
"""
import argparse
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_route_check as rc  # noqa: E402
from pcb_geom import MM, Pad  # noqa: E402

EDGE, SILK_GAP, PAD_GAP, TEXT_GAP, BODY_GAP = 14, 6, 8, 12, 4
OFF_BOARD = -3000  # 치워 둘 x 좌표 (보드 왼쪽 바깥)
ORDER = ["right", "below_right", "below", "above", "left"]
SILK_COLORS = {
    3: lambda c: c[0] > 180 and c[1] > 140 and c[2] < 90,                 # 윗면 실크 (노랑)
    4: lambda c: c[1] > 70 and c[1] > c[0] + 25 and c[1] > c[2] + 25,     # 아랫면 실크 (초록)
    "outline": lambda c: c[0] > 90 and c[2] > 90 and c[1] < 60,           # 보드 외곽선 (보라)
}

PREP_JS = """
const cfg = __CFG__, out = { comps: {}, size: {} };
for (const s of await eda.pcb_PrimitiveString.getAll())
  if (cfg.texts.includes(s.getState_Text())) await eda.pcb_PrimitiveString.delete([s.getState_PrimitiveId()]);
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const d = c.getState_Designator(); if (!d || cfg.skip.includes(d)) continue;
  const ids = await eda.pcb_PrimitiveAttribute.getAllPrimitiveId(c.getState_PrimitiveId());
  const a = (await eda.pcb_PrimitiveAttribute.get(ids)).find(x => x.getState_Key() === 'Designator');
  if (!a) continue;
  const orig = { x: a.getState_X(), y: a.getState_Y(), rotation: a.getState_Rotation(), valueVisible: a.getState_ValueVisible() };
  if (cfg.modules.includes(d)) await eda.pcb_PrimitiveAttribute.modify(a.getState_PrimitiveId(), { valueVisible: false });
  else await eda.pcb_PrimitiveAttribute.modify(a.getState_PrimitiveId(), { x: cfg.off, y: 0, rotation: 0, fontSize: cfg.fs, lineWidth: cfg.lw, alignMode: 5, valueVisible: true });
  const bb = await eda.pcb_Primitive.getPrimitivesBBox([c.getState_PrimitiveId()]);
  out.comps[d] = { layer: c.getState_Layer(), bbox: [bb.minX, bb.minY, bb.maxX, bb.maxY], attr: a.getState_PrimitiveId(), orig,
                   module: cfg.modules.includes(d) };
}
for (const t of [...cfg.texts, ...Object.keys(out.comps)]) {
  const s = await eda.pcb_PrimitiveString.create(3, cfg.off, cfg.off, t, 'default', cfg.fs, cfg.lw, 5, 0, false, 0, false, false);
  const b = await eda.pcb_Primitive.getPrimitivesBBox([s.getState_PrimitiveId()]);
  out.size[t] = [b.maxX - b.minX, b.maxY - b.minY]; await eda.pcb_PrimitiveString.delete([s.getState_PrimitiveId()]);
}
return out;
"""

APPLY_JS = """
const items = __ITEMS__, restore = __RESTORE__, fs = __FS__, lw = __LW__; let n = 0;
for (const o of items) {
  if (o.attr) await eda.pcb_PrimitiveAttribute.modify(o.attr, { x: o.x, y: o.y, rotation: o.rot, fontSize: fs, lineWidth: lw, alignMode: 5, valueVisible: true });
  else await eda.pcb_PrimitiveString.create(o.layer, o.x, o.y, o.text, 'default', fs, lw, 5, o.rot, false, 0, false, false);
  n++;
}
for (const r of restore) await eda.pcb_PrimitiveAttribute.modify(r.attr, r.orig);
await eda.pcb_Document.save(); return n;
"""


class SilkMask:
    """실크층 그림 → mil 좌표 마스크. 보드 외곽선(보라)으로 픽셀과 mil을 맞춘다."""

    def __init__(self, path, layer, board):
        from PIL import Image
        im = Image.open(path).convert("RGB")
        self.w, self.h = im.size
        self.px = im.load()
        self.is_silk = SILK_COLORS[layer]
        self._fit(board)

    def _fit(self, board):
        purple = SILK_COLORS["outline"]
        ym = self.h // 2
        xs = [x for x in range(self.w) if purple(self.px[x, ym])]
        if not xs:
            raise SystemExit("실크 그림에서 보드 외곽선(보라)을 찾지 못했습니다. 11층을 함께 찍었는지, 색 테마를 확인하세요.")
        xm = (min(xs) + max(xs)) // 2
        ys = [y for y in range(self.h) if purple(self.px[xm, y])]
        lx, rx = [x for x in xs if x < xm], [x for x in xs if x > xm]
        ty, by = [y for y in ys if y < ym], [y for y in ys if y > ym]
        x0, x1 = (min(lx) + max(lx)) / 2, (min(rx) + max(rx)) / 2
        y0, y1 = (min(ty) + max(ty)) / 2, (min(by) + max(by)) / 2
        self.sx = (x1 - x0) / (board[2] - board[0])
        self.ox = x0 - board[0] * self.sx
        self.sy = (y1 - y0) / (board[3] - board[1])
        self.oy = y0 + board[3] * self.sy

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


def obstacles(dump):
    obst = {3: [], 4: []}
    for p in (Pad.from_dump(p) for p in dump.get("pads", [])):
        if p.layer in (1, 12):
            obst[3].append(p.bbox())
        if p.layer in (2, 12):
            obst[4].append(p.bbox())
    for t in dump.get("lines", []):  # 선 위 글자는 읽기 어렵다
        (ax, ay), (bx, by), hw = t["a"], t["b"], t["w"] / 2
        n = max(1, int(max(abs(bx - ax), abs(by - ay)) / 10))
        for i in range(n + 1):
            x, y = ax + (bx - ax) * i / n, ay + (by - ay) * i / n
            obst[2 + t["layer"]].append((x - hw, y - hw, x + hw, y + hw))
    for v in dump.get("vias", []):
        r = (v.get("d") or 24) / 2
        for L in (3, 4):
            obst[L].append((v["x"] - r, v["y"] - r, v["x"] + r, v["y"] + r))
    return obst


def place(prep, cfg, board, obst, silk):
    """글자 자리 계산. silk: {3: mask, 4: mask} (hit(box) 메서드만 있으면 된다). 반환: (배치 목록, 실패 목록)."""
    comps, size = prep["comps"], prep["size"]
    order = cfg.get("order", ORDER)
    small = {d: c for d, c in comps.items() if not c.get("module")}
    bodies = {3: [], 4: []}
    for c in small.values():
        bodies[4 if c["layer"] == 2 else 3].append(c["bbox"])
    placed = {3: [], 4: []}

    def box_of(t, x, y):
        w, h = size[t]
        return (x - w / 2, y - h / 2, x + w / 2, y + h / 2)

    def free(L, b):
        if b[0] < board[0] + EDGE or b[2] > board[2] - EDGE or b[1] < board[1] + EDGE or b[3] > board[3] - EDGE:
            return False
        if any(overlap(b, o, PAD_GAP) for o in obst[L]) or any(overlap(b, o, TEXT_GAP) for o in placed[L]):
            return False
        if any(overlap(b, o, BODY_GAP) for o in bodies[L]):
            return False
        return not (L in silk and silk[L].hit(b))

    out, fails = [], []
    for t in cfg.get("texts", []):  # 모듈·보드 글자: 시작 위치에서 나선형으로 넓혀 찾는다
        L, (sx, sy), lim = t["layer"], t["near"], t.get("search_mil", 160)
        found = None
        for r in range(0, int(lim), 10):
            cands = [(0, 0)] if r == 0 else [(0, -r), (0, r), (r, 0), (-r, 0), (r, -r), (-r, -r), (r, r), (-r, r)]
            for dx, dy in cands:
                b = box_of(t["text"], sx + dx, sy + dy)
                if free(L, b):
                    found = (sx + dx, sy + dy, b)
                    break
            if found:
                break
        if not found:
            fails.append(t["text"])
            continue
        placed[L].append(found[2])
        out.append({"text": t["text"], "layer": L, "x": round(found[0], 1), "y": round(found[1], 1), "rot": 0})
    for d in sorted(small):  # 작은 부품 Designator: 부품 bbox 바깥, order 순서
        c = small[d]
        L = 4 if c["layer"] == 2 else 3
        x0, y0, x1, y1 = c["bbox"]
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        w, h = size[d]
        found = None
        for gap in range(10, 200, 10):
            pos = {"right": (x1 + gap + w / 2, cy), "below_right": (x1 + gap + w / 2, y0 - gap - h / 2),
                   "below": (cx, y0 - gap - h / 2), "above": (cx, y1 + gap + h / 2), "left": (x0 - gap - w / 2, cy)}
            for k in order:
                b = box_of(d, *pos[k])
                if free(L, b):
                    found = (*pos[k], b)
                    break
            if found:
                break
        if not found:
            fails.append(d)
            continue
        placed[L].append(found[2])
        out.append({"text": d, "layer": L, "x": round(found[0], 1), "y": round(found[1], 1), "rot": 0, "attr": c["attr"]})
    return out, fails


def run_js(code):
    from eda_exec import execute
    r = execute(code)
    if not r.get("success"):
        sys.exit(str(r)[:500])
    return r["result"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", nargs="?")
    ap.add_argument("-o", "--output", default="silk_out.json")
    ap.add_argument("--dry-run", action="store_true", help="계산만 하고 Designator를 원래대로 되돌린다")
    a = ap.parse_args()
    cfg = json.load(open(a.config)) if a.config else {}
    cfg.setdefault("modules", [])
    cfg.setdefault("skip", [])
    fs, lw = round(cfg.get("font_mm", 1.0) * MM, 2), cfg.get("line_mil", 6)

    dump = run_js(rc.DUMP_JS)
    board = rc.board_bbox(dump)
    if not board:
        sys.exit("보드 외곽선을 읽지 못했습니다.")
    js_cfg = {"texts": [t["text"] for t in cfg.get("texts", [])], "skip": cfg["skip"], "modules": cfg["modules"],
              "fs": fs, "lw": lw, "off": board[0] + OFF_BOARD}
    prep = run_js(PREP_JS.replace("__CFG__", json.dumps(js_cfg)))
    import base64
    import pcb_snap
    from eda_exec import execute
    silk = {}
    tmp = tempfile.mkdtemp()
    for L, layers in ((3, [3, 11]), (4, [4, 11])):
        r = execute(pcb_snap.build_js(layers))
        if not r.get("success") or "err" in (r.get("result") or {}):
            sys.exit(f"실크 그림 실패: {str(r)[:300]}")
        path = os.path.join(tmp, f"silk_{L}.png")
        open(path, "wb").write(base64.b64decode(r["result"]["data"]))
        silk[L] = SilkMask(path, L, board)
    items, fails = place(prep, cfg, board, obstacles(dump), silk)
    restore = [{"attr": c["attr"], "orig": c["orig"]} for d, c in prep["comps"].items() if d in fails]
    if a.dry_run:
        restore = [{"attr": c["attr"], "orig": c["orig"]} for c in prep["comps"].values()]
        run_js(APPLY_JS.replace("__ITEMS__", "[]").replace("__RESTORE__", json.dumps(restore))
               .replace("__FS__", str(fs)).replace("__LW__", str(lw)))
    else:
        n = run_js(APPLY_JS.replace("__ITEMS__", json.dumps(items)).replace("__RESTORE__", json.dumps(restore))
                   .replace("__FS__", str(fs)).replace("__LW__", str(lw)))
        print(f"{n}개 적용")
    json.dump({"items": items, "fails": fails, "silk_png": tmp}, open(a.output, "w"), ensure_ascii=False, indent=1)
    for o in items:
        print(o)
    if fails:
        print(f"자리를 못 찾음 (원래 자리로 되돌림): {', '.join(fails)}")
    print("적용 뒤 pcb_snap.py로 3,11 / 4,11 층을 찍어 글자를 하나씩 읽어 확인한다." if not a.dry_run else "dry-run: 되돌렸습니다.")
    raise SystemExit(1 if fails else 0)


if __name__ == "__main__":
    main()
