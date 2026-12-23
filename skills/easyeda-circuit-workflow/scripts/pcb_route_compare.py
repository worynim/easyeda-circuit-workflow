#!/usr/bin/env python3
"""Compare a saved routing baseline with a later version (e.g. the user's hand edit) to learn what changed and why.

Usage:
  python3 scripts/pcb_route_check.py --save review/route_v1/pcb_dump.json   # 1) before handing the board over: save a baseline
  python3 scripts/pcb_route_compare.py review/route_v1/pcb_dump.json        # 2) after the edit: baseline vs. the open PCB
  python3 scripts/pcb_route_compare.py base.json --new other.json           #    baseline vs. another saved dump (offline)
  python3 scripts/pcb_route_compare.py base.json --out review/route_compare --base-images review/route_v1

Reading the open PCB saves new_dump.json, runs pcb_route_check.py and pcb_drc.py (DRC saves the document, nothing else
changes), and takes top/bottom snapshots (new_top.png, new_bottom.png). If --base-images holds top.png / bottom.png
taken the same way, it also writes side_top.png / side_bottom.png (needs Pillow).
Report: <out>/compare.md with the layout quality numbers of both versions (pcb_layout_review.py), totals, W16 numbers (non-GND copper per side, GND fill pieces per side, signal vias),
copper fills, keepout regions, and the nets whose length, vias or widths changed.
Units: dumps are mil, the report is mm.
"""
import argparse
import json
import math
import os
import subprocess
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pcb_route_check as rc  # noqa: E402
import pcb_layout_review as quality  # noqa: E402
import pcb_return_path as rpath  # noqa: E402
from pcb_geom import MM  # noqa: E402


def load(p):
    with open(p) as f:
        d = json.load(f)
    return d.get("result", d)


def net_stats(d):
    """Per net: length per layer (mm), widths (mm), vias, bends (direction changes where exactly two traces meet)."""
    s = defaultdict(lambda: {"L": defaultdict(float), "w": set(), "vias": 0, "bends": 0})
    ends = defaultdict(list)
    for l in d["lines"]:
        t = s[l["net"] or "(none)"]
        t["L"][l["layer"]] += math.dist(l["a"], l["b"]) / MM
        t["w"].add(round(l["w"] / MM, 2))
        for e, o in (("a", "b"), ("b", "a")):
            ends[(l["net"], l["layer"], round(l[e][0], 1), round(l[e][1], 1))].append((l[e], l[o]))
    for (net, *_), segs in ends.items():
        if len(segs) == 2:
            (p, a), (_, b) = segs
            u, v = math.atan2(a[1] - p[1], a[0] - p[0]), math.atan2(b[1] - p[1], b[0] - p[0])
            if abs(abs(math.degrees(u - v)) % 360 - 180) > 1:
                s[net or "(none)"]["bends"] += 1
    for v in d["vias"]:
        s[v["net"] or "(none)"]["vias"] += 1
    return s


def geometry_keys(d):
    k = set()
    for l in d["lines"]:
        a, b = sorted([tuple(round(c) for c in l["a"]), tuple(round(c) for c in l["b"])])
        k.add(("T", l["net"], l["layer"], a, b, round(l["w"])))
    for v in d["vias"]:
        k.add(("V", v["net"], round(v["x"]), round(v["y"])))
    return k


def gnd_pieces(d):
    """Fill pieces per layer of pours on a stitch net (GND). Fewer pieces = a more continuous plane (W16)."""
    pours = {p["id"]: p for p in d.get("pours") or []}
    c = defaultdict(int)
    for f in d.get("fills") or []:
        if pours.get(f.get("pour"), {}).get("net") in rc.STITCH_NETS:
            c[f.get("layer")] += 1
    return dict(sorted(c.items()))


def fills_text(d):
    out = []
    for f in d.get("copperFills") or []:
        b = f.get("bbox")
        size = f" {(b[2] - b[0]) / MM:.1f}×{(b[3] - b[1]) / MM:.1f} mm" if b else ""
        out.append(f"{f['net'] or '-'} L{f['layer']}{size}")
    return ", ".join(out) or "-"


def regions_text(d):
    return ", ".join(f"{r.get('name') or r['id']} L{r['layer']} {r.get('rules')}" for r in d.get("regions") or []) or "-"


def fmt(t):
    if not t:
        return "-"
    L = " / ".join(f"L{k} {v:.1f}" for k, v in sorted(t["L"].items()))
    return f"{sum(t['L'].values()):.1f} ({L}) v{t['vias']} b{t['bends']} w{','.join(map(str, sorted(t['w'])))}"


def jobs_text(q):
    return " / ".join(str(v) for v in [*q["jobs"].values(), len(q["findings"]["H"])])


def return_rows(A, B):
    """W39: extra return length net by net. The total can improve while single signals get worse."""
    old, new = rpath.detours(A), rpath.detours(B)
    if old is None or new is None:
        return ["Return path per net: not evaluated (needs a 2-layer board with GND fills in both dumps)", ""]
    c = rpath.compare(old, new)
    rows = [f"| {n} | {x} | {y} | {k} |" for k in ("worse", "better") for n, x, y in c[k]]
    return ["## Return path per net (extra mm around GND cuts, W39)", "",
            f"Signals {c['signals'][0]} → {c['signals'][1]} mm, supplies {c['supplies'][0]} → {c['supplies'][1]} mm. A worse net needs another candidate or a written reason.", "",
            "| net | baseline | new | |", "|---|---|---|---|", *(rows or ["| (no difference) | | | |"]), ""]


def changed(x, y):
    if not x or not y:
        return True
    return abs(sum(x["L"].values()) - sum(y["L"].values())) > 0.5 or x["vias"] != y["vias"] or x["w"] != y["w"]


def run(args):
    r = subprocess.run([sys.executable, *args], cwd=HERE, capture_output=True, text=True)
    return r.stdout + r.stderr


def side_by_side(a, b, out):
    from PIL import Image, ImageDraw
    ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
    im = Image.new("RGB", (ia.width + ib.width + 20, max(ia.height, ib.height) + 40), "white")
    im.paste(ia, (0, 40))
    im.paste(ib, (ia.width + 20, 40))
    dr = ImageDraw.Draw(im)
    dr.text((10, 10), "baseline", fill="black")
    dr.text((ia.width + 30, 10), "new", fill="black")
    im.save(out)


def report(A, B, base_name, new_name, checks=""):
    sa, sb = net_stats(A), net_stats(B)
    ka, kb = geometry_keys(A), geometry_keys(B)
    wa, wb = rc.layer_summary(A), rc.layer_summary(B)
    rows = [f"| {n} | {fmt(sa.get(n))} | {fmt(sb.get(n))} |" for n in sorted(set(sa) | set(sb)) if changed(sa.get(n), sb.get(n))]
    qa, qb = quality.review(A), quality.review(B)
    md = ["# Routing comparison: baseline vs. new", "", f"baseline `{base_name}` / new `{new_name}`", "",
          "## Layout quality", "", "Judge by this table. Counts under Totals (traces, vias) are facts, not scores.", "",
          "| Item | baseline | new |", "|---|---|---|",
          *(f"| {' | '.join(r)} |" for r in quality.metric_rows(qa["metrics"], qb["metrics"])),
          f"| GND vias: beside pad / return / crossing / plane / no job | {jobs_text(qa)} | {jobs_text(qb)} |", "",
          "Baseline behind new: " + ("; ".join(quality.behind(qa["metrics"], qb["metrics"])) or "nothing").replace("reference", "new"), "",
          *return_rows(A, B),
          "## Totals", "", "| Item | baseline | new |", "|---|---|---|",
          f"| traces | {len(A['lines'])} | {len(B['lines'])} |",
          f"| non-GND copper top / bottom mm | {wa['top_mm']} / {wa['bottom_mm']} | {wb['top_mm']} / {wb['bottom_mm']} |",
          f"| GND-plane side, its non-GND copper mm (W16) | {wa['gnd_side']} {wa['opposite_side_copper_mm']} | {wb['gnd_side']} {wb['opposite_side_copper_mm']} |",
          f"| GND fill pieces per layer (W16) | {gnd_pieces(A) or '-'} | {gnd_pieces(B) or '-'} |",
          f"| signal vias (W16) / all vias | {wa['signal_vias']} / {len(A['vias'])} | {wb['signal_vias']} / {len(B['vias'])} |",
          f"| bends (non-GND) | {sum(v['bends'] for n, v in sa.items() if n not in rc.STITCH_NETS)} | {sum(v['bends'] for n, v in sb.items() if n not in rc.STITCH_NETS)} |",
          f"| copper fills | {fills_text(A)} | {fills_text(B)} |",
          f"| keepout regions | {regions_text(A)} | {regions_text(B)} |",
          f"| traces/vias only in this version | {len(ka - kb)} | {len(kb - ka)} |", "",
          "## Nets that changed", "", "length mm (per layer), v = vias, b = bends, w = widths mm", "",
          "| net | baseline | new |", "|---|---|---|", *(rows or ["| (no difference) | | |"]), ""]
    if checks:
        md += ["## Checks on the new version", "", "```", checks.strip()[-3000:], "```", ""]
    return "\n".join(md)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base", help="baseline dump (pcb_route_check.py --save)")
    ap.add_argument("--new", help="saved dump to compare; omit to read the open PCB")
    ap.add_argument("--out", default="review/route_compare")
    ap.add_argument("--base-images", help="folder with top.png / bottom.png of the baseline")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    out = os.path.abspath(a.out)
    checks, new_path = "", a.new
    if not new_path:
        new_path = os.path.join(out, "new_dump.json")
        checks = run(["pcb_route_check.py", "--save", new_path]) + "\n" + run(["pcb_drc.py"])
        for side, layers in (("top", "1,3,11,12"), ("bottom", "2,4,11,12")):
            img = os.path.join(out, f"new_{side}.png")
            run(["pcb_snap.py", img, layers])
            base_img = os.path.join(a.base_images or "", f"{side}.png")
            if a.base_images and os.path.exists(img) and os.path.exists(base_img):
                side_by_side(base_img, img, os.path.join(out, f"side_{side}.png"))
    md = report(load(a.base), load(new_path), a.base, new_path, checks)
    with open(os.path.join(out, "compare.md"), "w") as f:
        f.write(md)
    print(md.split("## Nets")[0] + f"→ {os.path.join(out, 'compare.md')}")


if __name__ == "__main__":
    main()
