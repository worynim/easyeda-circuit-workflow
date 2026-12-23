#!/usr/bin/env python3
"""How far does each net's return current have to walk around cuts in the GND, and which nets did an edit make worse? (W39)

Every trace drawn, moved or deleted changes the shape of the GND. A total can improve while single nets get worse, so
compare net by net after each edit, supplies included: LEDs, motors, amplifiers and radios draw pulsed current.

Usage:
  python3 scripts/pcb_return_path.py                               # current PCB: extra return length per net
  python3 scripts/pcb_return_path.py --from dump.json              # saved dump (pcb_route_check.py --save, fills rebuilt)
  python3 scripts/pcb_return_path.py --from after.json --base before.json   # net by net: worse, better, new
  python3 scripts/pcb_return_path.py --from b.json --base a.json --strict   # exit code 1 when a net got worse

Method: walk along each trace and look at the GND of the other outer side, where its return current runs. Where that
GND stops and starts again, find the shortest way through the GND of both sides (GND vias and GND through-hole pads join
them, each change of side counts as 1 mm extra) and subtract the straight distance: the rest is the detour (W38).

- 2-layer boards with GND pours. On boards with inner layers use pcb_hs_check.py instead.
- It is a geometric estimate on a 0.25 mm grid for comparing versions of one board, not a field simulation. Differences under
  0.5 mm are noise.
- Signals and supplies are totalled separately. The GND missing at a trace's end pads is not counted as a cut.
"""
import argparse
import heapq
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outcap  # noqa: E402
import pcb_layout_review as quality  # noqa: E402
import pcb_route_check as rc  # noqa: E402
from pcb_geom import MM, Pad, dist, point_seg_dist  # noqa: E402
from pcb_ratsnest import is_ground, is_power  # noqa: E402

GRID = 0.25 * MM
VIA_COST = 1.0 * MM      # one change of side
LIMIT = 40.0 * MM        # stop looking for a way around after this
NOISE = 0.5              # mm


class Ground:
    """GND copper of both outer sides on a grid, joined at the GND vias and through-hole pads."""

    def __init__(self, d):
        self.cells = {1: set(), 2: set()}
        k, pours = rc.fill_scale(d), {p["id"]: p for p in d.get("pours") or []}
        for f in d.get("fills") or []:
            p = pours.get(f.get("pour"), {})
            layer = f.get("layer", p.get("layer"))
            if layer in self.cells and is_ground(p.get("net") or ""):
                self._fill(layer, [[(x * k, y * k) for x, y in r] for r in rc.rings(f.get("path") or [])], (p.get("lw") or 0) / 2)
        for l in d["lines"]:
            if is_ground(l["net"]) and l["layer"] in self.cells:
                self._line(layer=l["layer"], a=l["a"], b=l["b"], r=l["w"] / 2)
        ties = [((v["x"], v["y"]), rc.via_r(v)) for v in d["vias"] if is_ground(v["net"])]
        ties += [((q["x"], q["y"]), Pad.from_dump(q).radius()) for q in d["pads"] if is_ground(q.get("net") or "") and q.get("layer") == 12]
        self.links, self.tie_cells = {}, []
        for i, (c, r) in enumerate(ties):
            near = [(layer, cell, dist(c, self.xy(cell))) for layer in self.cells for cell in self._around(c, r + 0.4 * MM)
                    if cell in self.cells[layer]]
            self.tie_cells.append(near)
            for layer, cell, w in near:
                self.links.setdefault((layer, cell), []).append((i, w))

    @staticmethod
    def xy(cell):
        return cell[0] * GRID, cell[1] * GRID

    @staticmethod
    def _around(c, r):
        for i in range(math.ceil((c[0] - r) / GRID), math.floor((c[0] + r) / GRID) + 1):
            for j in range(math.ceil((c[1] - r) / GRID), math.floor((c[1] + r) / GRID) + 1):
                if math.hypot(i * GRID - c[0], j * GRID - c[1]) <= r:
                    yield i, j

    def _fill(self, layer, rs, edge):
        ys = [q[1] for r in rs for q in r]
        for j in range(math.ceil(min(ys, default=0) / GRID), math.floor(max(ys, default=-1) / GRID) + 1):
            xs = quality.row_crossings(rs, j * GRID)
            for lo, hi in zip(xs[::2], xs[1::2]):
                self.cells[layer].update((i, j) for i in range(math.ceil(lo / GRID), math.floor(hi / GRID) + 1))
        if edge:   # the pour outline is copper too
            for r in rs:
                for i in range(len(r)):
                    self._line(layer, r[i - 1], r[i], edge)

    def _line(self, layer, a, b, r):
        n = max(1, int(dist(a, b) / GRID))
        for i in range(n + 1):
            c = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
            self.cells[layer].update(q for q in self._around(c, r + GRID) if point_seg_dist(self.xy(q), a, b) <= r)

    def at(self, layer, p):
        """GND cell at a point, or None."""
        i, j = round(p[0] / GRID), round(p[1] / GRID)
        return (i, j) if (i, j) in self.cells[layer] else None

    def way(self, layer, p, q):
        """Shortest way through the GND of both sides from cell p to cell q on one side (mil), LIMIT if there is none."""
        goal, best, heap = (layer, q), {(layer, p): 0.0}, [(0.0, (layer, p))]
        while heap:
            w, node = heapq.heappop(heap)
            if node == goal:
                return w
            if w > best[node] or w > LIMIT:
                continue
            if node[0] == "tie":
                steps = [((la, c), VIA_COST / 2 + r) for la, c, r in self.tie_cells[node[1]]]
            else:
                la, (i, j) = node
                steps = [((la, (i + di, j + dj)), GRID * math.hypot(di, dj)) for di in (-1, 0, 1) for dj in (-1, 0, 1)
                         if (di or dj) and (i + di, j + dj) in self.cells[la]]
                steps += [(("tie", t), VIA_COST / 2 + r) for t, r in self.links.get(node, [])]
            for nxt, s in steps:
                if w + s < best.get(nxt, LIMIT):
                    best[nxt] = w + s
                    heapq.heappush(heap, (w + s, nxt))
        return LIMIT


def chains(lines):
    """Join the traces of one net and layer end to end: [[point, ...]]. A branch starts a new chain."""
    ends = {}
    for i, l in enumerate(lines):
        for e in ("a", "b"):
            ends.setdefault((round(l[e][0]), round(l[e][1])), []).append(i)
    used, out = set(), []

    def follow(i, start):
        pts, key = [start], None
        while i is not None:
            used.add(i)
            l = lines[i]
            far = l["b"] if (round(l["a"][0]), round(l["a"][1])) == (round(pts[-1][0]), round(pts[-1][1])) else l["a"]
            pts.append(far)
            key = (round(far[0]), round(far[1]))
            nxt = [j for j in ends[key] if j not in used]
            i = nxt[0] if len(ends[key]) == 2 and nxt else None
        return pts
    for first in (True, False):   # open ends and branches first, then closed loops
        for i, l in enumerate(lines):
            for e in ("a", "b"):
                if i not in used and (not first or len(ends[(round(l[e][0]), round(l[e][1]))]) != 2):
                    out.append(follow(i, l[e]))
    return out


def detours(d):
    """{net: {"mm": extra return length, "spots": [(mm, (x, y))]}} for every net but GND. None if the board can't be judged."""
    if not quality.two_sided(d):
        return None
    g = Ground(d)
    if not g.cells[1] and not g.cells[2]:
        return None
    out = {}
    by = {}
    for l in d["lines"]:
        if l["net"] and l["layer"] in (1, 2) and not is_ground(l["net"]):
            by.setdefault((l["net"], l["layer"]), []).append(l)
    for (net, layer), ls in sorted(by.items()):
        other, spots = 3 - layer, out.setdefault(net, {"mm": 0.0, "spots": []})["spots"]
        if not g.cells[other]:
            continue
        for pts in chains(ls):
            last, gap = None, False
            for a, b in zip(pts, pts[1:]):
                n = max(1, int(dist(a, b) / GRID))
                for i in range(n + 1):
                    p = (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
                    c = g.at(other, p)
                    if c is None:
                        gap = last is not None
                        continue
                    if gap:
                        extra = (g.way(other, last, c) - dist(g.xy(last), g.xy(c))) / MM
                        if extra > NOISE:
                            spots.append((round(extra, 1), (round(p[0] / MM, 1), round(p[1] / MM, 1))))
                    last, gap = c, False
    for v in out.values():
        v["spots"].sort(reverse=True)
        v["mm"] = round(sum(s for s, _ in v["spots"]), 1)
    return out


def compare(old, new):
    """{"worse": [(net, before, after)], "better": [...], "signals": (before, after), "supplies": (before, after)}.
    Nets on one side only count from or to 0."""
    rows = [(n, old.get(n, {"mm": 0.0})["mm"], new.get(n, {"mm": 0.0})["mm"]) for n in sorted(set(old) | set(new))]
    worse = sorted((r for r in rows if r[2] - r[1] > NOISE), key=lambda r: r[1] - r[2])
    better = sorted((r for r in rows if r[1] - r[2] > NOISE), key=lambda r: r[2] - r[1])
    out = {"worse": worse, "better": better}
    for key, power in (("signals", False), ("supplies", True)):
        out[key] = tuple(round(sum(r[k] for r in rows if is_power(r[0]) == power), 1) for k in (1, 2))
    return out


def spot_text(v):
    return ", ".join(f"{m} mm at ({x}, {y})" for m, (x, y) in v["spots"][:3])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="src", help="saved dump JSON (pcb_route_check.py --save)")
    ap.add_argument("--base", help="dump from before the edit: list what got worse and better")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit code 1 when a net got worse than --base")
    outcap.add_args(ap)
    a = ap.parse_args()

    def load(p):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d.get("result", d)
    if a.src:
        d = load(a.src)
    else:
        from eda_exec import execute
        res = execute(rc.DUMP_JS)
        if not res.get("success"):
            sys.exit(f"Query failed: {str(res)[:500]}")
        d = res["result"]
    new, old = detours(d), detours(load(a.base)) if a.base else None
    if new is None or (a.base and old is None):
        sys.exit("Not evaluated: needs a 2-layer board with GND fills in the dump (rebuild the fills, then --save)")
    cmp = compare(old, new) if a.base else None
    lim, cut = outcap.limit_of(a), False
    if a.json:
        print(json.dumps({"nets": new, "compare": cmp}, ensure_ascii=False, indent=2))
    elif cmp:
        print("Extra return length: " + ", ".join(f"{k} {cmp[k][0]} → {cmp[k][1]} mm" for k in ("signals", "supplies")))
        for k, title in (("worse", "WORSE: reconsider the edit, or write down why it is still the best choice"), ("better", "Better")):
            print(f"{title} ({len(cmp[k])})")
            cut |= outcap.print_items([f"{n}: {x} → {y} mm" + (f"  ({spot_text(new[n])})" if new.get(n, {}).get("spots") else "")
                                       for n, x, y in cmp[k]], lim)
    else:
        rows = sorted(((v["mm"], n) for n, v in new.items() if v["spots"]), reverse=True)
        sums = [round(sum(m for m, n in rows if is_power(n) == p), 1) for p in (False, True)]
        print(f"Extra return length: signals {sums[0]} mm, supplies {sums[1]} mm, in {len(rows)} of {len(new)} nets")
        cut |= outcap.print_items([f"{n}: {m} mm  ({spot_text(new[n])})" for m, n in rows], lim)
    if cut:
        outcap.note_saved(outcap.save_full({"nets": new, "compare": cmp}, "pcb_return_path"))
    raise SystemExit(1 if a.strict and cmp and cmp["worse"] else 0)


if __name__ == "__main__":
    main()
