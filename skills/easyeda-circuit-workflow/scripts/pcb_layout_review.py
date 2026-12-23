#!/usr/bin/env python3
"""Layout quality review of a routed board: what DRC and pcb_route_check.py do not judge (W37 self-review).

DRC 0 and RC-A–K passing only mean the board can be made. This script looks at how good the layout is, by position and
purpose, and lists the places to improve. Findings are not errors: fix each one or write down why it stays.

Usage:
  python3 scripts/pcb_layout_review.py                       # current PCB
  python3 scripts/pcb_layout_review.py --from dump.json      # dump saved with pcb_route_check.py --save (offline)
  python3 scripts/pcb_layout_review.py --from dump.json --ref good_board.json   # next to a board the user finished by hand
  python3 scripts/pcb_layout_review.py --json | --strict     # JSON output | exit code 1 when anything is found

Checks (printed as LR-A … LR-I):
  A detour    routed length over 1.3 × the shortest tree between the net's pads, and over 5 mm longer (W23)
  B cap order    a capacitor on a supply net whose removal does not split supply and loads: a stub, not in the path (W24).
            For caps in the path it lists the parts on each side: every load must be on the other side from the supply.
            Supply nets with a pour or copper fill are not evaluated
  C under parts    a trace between the two pads of a small part, or across the inside of a small SMD IC (W36)
  D width    a trace wider than the pad it enters (W8)
  E return via    a signal or power via without a GND via or GND through-hole pad within 2 mm (W18)
  F GND pad    a GND SMD pad without a GND via within 2 mm of its edge (W35)
  G plane tie    area with GND on both outer layers, farther than 5 mm from the nearest GND via or through-hole pad (W35)
  H idle via    a GND via with no job: no layer change or GND pad within 2 mm, and another tie closer than 2.5 mm (W35)
  I bundle    two signal nets linking the same parts that run apart for over half of the shorter one (W15)

There is no target for the number of vias: E and F say where one is missing, G where the planes are loose, H where one does
nothing. The same numbers as ratios make boards of different size comparable (--ref).
Units: dumps are mil, the report is mm. Not evaluated is never a pass.
"""
import argparse
import itertools
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outcap  # noqa: E402
import pcb_route_check as rc  # noqa: E402
from pcb_geom import MM, Pad, dist, point_seg_dist, seg_seg_dist  # noqa: E402
from pcb_ratsnest import is_ground, is_power, tree  # noqa: E402

NEAR = 2.0 * MM          # a return via or pad via counts within this distance
TIE_GAP = 5.0 * MM       # farther than this from a tie: loose plane
TIE_MIN = 2.5 * MM       # a stitching via closer than this to another tie adds nothing
DETOUR, DETOUR_MM = 1.3, 5.0
SMALL_PAIR = 6.0 * MM    # 2-pad parts up to this pad distance
SMALL_IC = 8.0 * MM      # ICs up to this size (modules are judged by W14/W22)
INSIDE = 0.8 * MM        # trace length inside an IC's pad ring that counts
BUNDLE_LEN, BUNDLE_GAP = 15.0 * MM, 1.5 * MM
NAMES = {"A": "detour", "B": "supply cap as a stub", "C": "trace under a small part", "D": "trace wider than its pad",
         "E": "layer change without return via", "F": "GND pad without a via nearby", "G": "loose GND plane area",
         "H": "GND via with no job", "I": "related nets not bundled"}


def mm(v):
    return round(v / MM, 1)


def at(x, y):
    return f"({mm(x)}, {mm(y)}) mm"


def parts(d):
    out = {}
    for q in d["pads"]:
        out.setdefault(q["des"], []).append((q, Pad.from_dump(q)))
    return out


def poured_nets(d):
    return {p["net"] for p in d.get("pours") or []} | {f["net"] for f in d.get("copperFills") or []}


def gnd_ties(d):
    """GND vias and GND through-hole pads: every place where the GND of the layers is joined."""
    return ([(v["x"], v["y"]) for v in d["vias"] if is_ground(v["net"])],
            [(q["x"], q["y"]) for q in d["pads"] if is_ground(q.get("net") or "") and q.get("layer") == 12])


def nearest(p, pts):
    return min((dist(p, q) for q in pts), default=float("inf"))


# ---------------------------------------------------------------- A detour
def detours(d):
    skip, pads, length = poured_nets(d), {}, {}
    for q in d["pads"]:
        if q.get("net"):
            pads.setdefault(q["net"], []).append((q["x"], q["y"]))
    for l in d["lines"]:
        length[l["net"]] = length.get(l["net"], 0) + dist(l["a"], l["b"])
    out, routed, short = [], 0.0, 0.0
    for net, L in sorted(length.items()):
        if not net or net in skip or is_ground(net) or len(pads.get(net, [])) < 2:
            continue
        T = sum(dist(*s) for s in tree(pads[net]))
        routed, short = routed + L, short + T
        if L > DETOUR * T and L - T > DETOUR_MM * MM:
            out.append((L - T, f"{net}: routed {mm(L)} mm, shortest {mm(T)} mm"))
    return [t for _, t in sorted(out, reverse=True)], (routed / short if short else None)


# ---------------------------------------------------------------- B cap order
def cut(l, pad):
    """The parts of a trace outside a pad: [(a, b)]."""
    n = max(1, int(dist(l["a"], l["b"]) / 2))
    pts = [(l["a"][0] + (l["b"][0] - l["a"][0]) * i / n, l["a"][1] + (l["b"][1] - l["a"][1]) * i / n) for i in range(n + 1)]
    out, run = [], []
    for p in pts:
        if pad.edge_dist(p) > 0:
            run.append(p)
        else:
            if len(run) > 1:
                out.append((run[0], run[-1]))
            run = []
    if len(run) > 1:
        out.append((run[0], run[-1]))
    return out


def sides(net, cap, d):
    """Parts of the net left connected to each other when the cap's pad is taken away: [[des.pin, ...], ...]"""
    cq, cpad = cap
    nodes = []
    for l in d["lines"]:
        if l["net"] == net:
            pieces = cut(l, cpad) if cpad.on_layer(l["layer"]) else [(l["a"], l["b"])]
            nodes += [("line", l["layer"], a, b, l["w"] / 2) for a, b in pieces]
    nodes += [("via", None, (v["x"], v["y"]), None, rc.via_r(v)) for v in d["vias"] if v["net"] == net]
    pads = [("pad", q, p) for q, p in ((q, Pad.from_dump(q)) for q in d["pads"] if q.get("net") == net) if q is not cq]
    nodes += pads
    up = list(range(len(nodes)))

    def root(i):
        while up[i] != i:
            i = up[i]
        return i

    def joined(m, n):
        if m[0] == "pad" or n[0] == "pad":
            if n[0] == "pad" and m[0] != "pad":
                m, n = n, m
            if n[0] == "pad":
                return False
            if n[0] == "line":
                return m[2].on_layer(n[1]) and m[2].seg_dist(n[2], n[3]) <= rc.TOL
            return m[2].edge_dist(n[2]) <= n[4]
        if m[0] == n[0] == "line":
            if m[1] != n[1]:
                return False
            return min(point_seg_dist(m[2], n[2], n[3]), point_seg_dist(m[3], n[2], n[3])) <= max(rc.TOL, n[4]) or \
                min(point_seg_dist(n[2], m[2], m[3]), point_seg_dist(n[3], m[2], m[3])) <= max(rc.TOL, m[4])
        if m[0] == n[0]:
            return dist(m[2], n[2]) <= rc.TOL
        v, l = (m, n) if m[0] == "via" else (n, m)
        return point_seg_dist(v[2], l[2], l[3]) <= v[4]
    for i, j in itertools.combinations(range(len(nodes)), 2):
        if root(i) != root(j) and joined(nodes[i], nodes[j]):
            up[root(i)] = root(j)
    out = {}
    for i, n in enumerate(nodes):
        if n[0] == "pad":
            out.setdefault(root(i), []).append(f"{n[1]['des']}.{n[1]['n']}")
    return sorted(out.values(), key=len)


def cap_order(d):
    skip = poured_nets(d)
    stubs, inpath, unknown = [], [], []
    for des, ps in sorted(parts(d).items()):
        if not re.match(r"C\d", des or "") or len(ps) != 2:
            continue
        hot = [p for p in ps if not is_ground(p[0].get("net") or "")]
        if len(hot) != 1 or not is_power(hot[0][0].get("net") or ""):
            continue
        net = hot[0][0]["net"]
        if net in skip:
            unknown.append(f"{des} ({net})")
            continue
        real = [s for s in sides(net, hot[0], d) if any(not re.match(r"C\d", x) for x in s)]
        if not real:
            continue
        if len(real) < 2:
            stubs.append(f"{des} on {net}: supply and loads stay connected without it")
        else:
            inpath.append(f"{des} on {net}: " + " | ".join(
                ", ".join(s[:6]) + (f" +{len(s) - 6}" if len(s) > 6 else "") for s in real))
    return stubs, inpath, unknown


# ---------------------------------------------------------------- C, D
def hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def half(ps):
        h = []
        for p in ps:
            while len(h) > 1 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h[:-1]
    return half(pts) + half(pts[::-1])


def inside_length(l, poly):
    L = dist(l["a"], l["b"])
    n = max(1, int(L / 2))
    pts = ((l["a"][0] + (l["b"][0] - l["a"][0]) * (i + .5) / n, l["a"][1] + (l["b"][1] - l["a"][1]) * (i + .5) / n) for i in range(n))
    return sum(rc.inside(p, poly) for p in pts) * L / n


def under_parts(d):
    out = []
    for des, ps in sorted(parts(d).items()):
        smd = [(q, p) for q, p in ps if q.get("layer") in (1, 2)]
        if len(smd) != len(ps) or len(smd) < 2:
            continue
        nets, layer = {q.get("net") for q, _ in ps}, smd[0][0]["layer"]
        near = [l for l in d["lines"] if l["layer"] == layer]
        c = [(p.x, p.y) for _, p in smd]
        if len(smd) == 2:
            if dist(*c) <= SMALL_PAIR:
                out += [f"{n} between the pads of {des} {at(*c[0])}" for n in sorted(
                    {l["net"] for l in near if l["net"] not in nets and seg_seg_dist(l["a"], l["b"], *c) == 0})]
            continue
        poly = hull(c)
        if len(poly) < 3 or max(dist(p, q) for p, q in itertools.combinations(poly, 2)) > SMALL_IC:
            continue
        inside = {}
        for l in near:
            if not is_ground(l["net"]):
                inside[l["net"]] = inside.get(l["net"], 0) + inside_length(l, poly)
        out += [f"{n} crosses under {des} {at(*c[0])}" + (" (its own net)" if n in nets else "")
                for n, L in sorted(inside.items()) if L > INSIDE]
    return out


def wide_entries(d):
    pads, out = [Pad.from_dump(q) for q in d["pads"]], set()
    for l in d["lines"]:
        for e, o in ((l["a"], l["b"]), (l["b"], l["a"])):
            for p in pads:
                if p.net != l["net"] or not p.on_layer(l["layer"]) or not p.contains(e, 0) or dist(e, o) < 1:
                    continue
                if p.kind == "circle" or not p.smd:
                    room = min(p.w, p.h)
                else:   # pad size across the direction of travel
                    ang = math.atan2(o[1] - e[1], o[0] - e[0]) - math.radians(p.rot)
                    room = p.h if abs(math.cos(ang)) >= abs(math.sin(ang)) else p.w
                if l["w"] > room + 1:
                    out.add(f"{l['net']} {l['w'] / MM:.2f} mm into {p.des}.{p.num}, {room / MM:.2f} mm wide")
    return sorted(out)


# ---------------------------------------------------------------- E–H GND vias by purpose
def row_crossings(poly_rings, y):
    xs = []
    for r in poly_rings:
        for i in range(len(r)):
            (x1, y1), (x2, y2) = r[i], r[i - 1]
            if (y1 > y) != (y2 > y):
                xs.append((x2 - x1) * (y - y1) / (y2 - y1) + x1)
    return sorted(xs)


def plane_points(d, step=1.0 * MM):
    """Grid points where both outer layers have GND copper. None if the dump has no GND fill on both."""
    k, pours = rc.fill_scale(d), {p["id"]: p for p in d.get("pours") or []}
    by = {1: [], 2: []}
    for f in d.get("fills") or []:
        p = pours.get(f.get("pour"), {})
        layer = f.get("layer", p.get("layer"))
        if layer in by and is_ground(p.get("net") or ""):
            by[layer].append([[(x * k, y * k) for x, y in r] for r in rc.rings(f.get("path") or [])])
    if not by[1] or not by[2]:
        return None
    ys = [q[1] for ps in by.values() for p in ps for r in p for q in r]
    out, y = [], min(ys) + step / 2
    while y < max(ys):
        spans = []
        for ps in by.values():
            s = []
            for p in ps:
                xs = row_crossings(p, y)
                s += list(zip(xs[::2], xs[1::2]))
            spans.append(s)
        for a0, a1 in spans[0]:
            for b0, b1 in spans[1]:
                lo, hi = max(a0, b0), min(a1, b1)
                x = math.ceil(lo / step) * step
                while x <= hi:
                    out.append((x, y))
                    x += step
        y += step
    return out


def loose_areas(pts, ties):
    """(areas farther than TIE_GAP from a tie, median distance, 95 % distance). Worst point of each area first."""
    ds = sorted(((nearest(p, ties), p) for p in pts), reverse=True)
    out, seen = [], []
    for v, p in ds:
        if v <= TIE_GAP:
            break
        if nearest(p, seen) > 2 * TIE_GAP:
            seen.append(p)
            out.append(f"{at(*p)}: nearest GND via {mm(v) if v < 1e9 else '-'} mm away")
    n = len(ds)
    return out, ds[n // 2][0], ds[n // 20][0]


def via_jobs(d):
    """Jobs of the GND vias and the places that miss one."""
    vias, tht = gnd_ties(d)
    ties = vias + tht
    change = [v for v in d["vias"] if v["net"] and not is_ground(v["net"])]
    gpads = [(q, p) for q, p in ((q, Pad.from_dump(q)) for q in d["pads"]) if p.smd and is_ground(p.net)]
    no_return = [f"{v['net']} via {at(v['x'], v['y'])}" for v in change if nearest((v["x"], v["y"]), ties) > NEAR]
    no_pad = [f"{p.des}.{p.num} {at(p.x, p.y)}" for _, p in gpads if min((p.edge_dist(t) for t in ties), default=1e9) > NEAR]
    jobs, kept, rest, idle = {"pad": 0, "return": 0, "plane": 0}, list(tht), [], []
    for v in vias:
        if any(p.edge_dist(v) <= NEAR for _, p in gpads):
            jobs["pad"] += 1
        elif any(dist(v, (c["x"], c["y"])) <= NEAR for c in change):
            jobs["return"] += 1
        else:
            rest.append(v)
            continue
        kept.append(v)
    for v in rest:
        if nearest(v, kept) >= TIE_MIN:
            jobs["plane"] += 1
            kept.append(v)
        else:
            idle.append(f"GND via {at(*v)}")
    return {"jobs": jobs, "idle": idle, "no_return": no_return, "changes": len(change), "no_pad": no_pad, "gnd_pads": len(gpads)}


# ---------------------------------------------------------------- I bundles
def bundles(d):
    net_parts, lines = {}, {}
    for q in d["pads"]:
        if q.get("net"):
            net_parts.setdefault(q["net"], set()).add(q["des"])
    for l in d["lines"]:
        if l["net"] and not is_power(l["net"]):
            lines.setdefault(l["net"], []).append(l)
    out, share, total = [], 0.0, 0.0
    length = {n: sum(dist(l["a"], l["b"]) for l in ls) for n, ls in lines.items()}
    for a, b in itertools.combinations(sorted(lines), 2):
        if len(net_parts.get(a, set()) & net_parts.get(b, set())) < 2 or min(length[a], length[b]) < BUNDLE_LEN:
            continue
        s, o = (a, b) if length[a] <= length[b] else (b, a)
        side = 0.0
        for l in lines[s]:
            L = dist(l["a"], l["b"])
            n = max(1, int(L / MM))
            other = [m for m in lines[o] if m["layer"] == l["layer"]]
            for i in range(n):
                p = [l["a"][k] + (l["b"][k] - l["a"][k]) * (i + .5) / n for k in (0, 1)]
                if any(point_seg_dist(p, m["a"], m["b"]) <= BUNDLE_GAP for m in other):
                    side += L / n
        share, total = share + side, total + length[s]
        if side < 0.5 * length[s]:
            out.append((side / length[s], f"{a} + {b}: side by side for {100 * side / length[s]:.0f} % of {mm(length[s])} mm"))
    return [t for _, t in sorted(out)], (share / total if total else None)


# ---------------------------------------------------------------- report
def review(d):
    f, skipped, m = {}, {}, {}
    f["A"], m["detour"] = detours(d)
    f["B"], inpath, unknown = cap_order(d)
    if unknown:
        skipped["B"] = "supply net is a pour: " + ", ".join(unknown)
    f["C"], f["D"] = under_parts(d), wide_entries(d)
    v = via_jobs(d)
    f["E"], f["F"], f["H"] = v["no_return"], v["no_pad"], v["idle"]
    pts, ties = plane_points(d), sum(gnd_ties(d), [])
    f["G"] = []
    if pts and ties:
        f["G"], med, far = loose_areas(pts, ties)
        m["tie_median_mm"], m["tie_95_mm"] = mm(med), mm(far)
    else:
        skipped["G"] = "no GND fill on both outer layers in the dump, or no GND via"
        m["tie_median_mm"] = m["tie_95_mm"] = None
    f["I"], m["bundled"] = bundles(d)

    def part(bad, n):
        return (n - bad) / n if n else None
    m["caps_in_path"] = part(len(f["B"]), len(f["B"]) + len(inpath))
    m["returns_covered"] = part(len(f["E"]), v["changes"])
    m["gnd_pads_covered"] = part(len(f["F"]), v["gnd_pads"])
    gv = sum(v["jobs"].values()) + len(v["idle"])
    m["gnd_vias_with_job"] = part(len(v["idle"]), gv)
    m["under_parts"], m["wide_entries"] = len(f["C"]), len(f["D"])
    return {"findings": f, "skipped": skipped, "caps": inpath, "jobs": v["jobs"], "metrics": m}


# metric: (label, unit, +1 higher is better / -1 lower is better, difference that matters)
METRICS = {"detour": ("routed / shortest length", "×", -1, 0.05), "caps_in_path": ("supply caps in the path", "%", 1, 0.01),
           "returns_covered": ("layer changes with a return via", "%", 1, 0.02), "gnd_pads_covered": ("GND pads with a via nearby", "%", 1, 0.02),
           "tie_median_mm": ("GND plane to nearest via, median", " mm", -1, 0.3), "tie_95_mm": ("GND plane to nearest via, 95 %", " mm", -1, 0.5),
           "gnd_vias_with_job": ("GND vias with a job", "%", 1, 0.02), "bundled": ("related nets side by side", "%", 1, 0.05),
           "under_parts": ("traces under small parts", "", -1, 0.5), "wide_entries": ("traces wider than their pad", "", -1, 0.5)}


def show(v, unit):
    if v is None:
        return "not evaluated"
    return f"{100 * v:.0f} %" if unit == "%" else f"{v:.2f}×" if unit == "×" else f"{v}{unit}"


def behind(m, ref):
    """Labels of the metrics where m is clearly worse than the reference."""
    return [f"{lab} {show(m[k], u)} (reference {show(ref[k], u)})" for k, (lab, u, sign, tol) in METRICS.items()
            if m[k] is not None and ref[k] is not None and sign * (ref[k] - m[k]) > tol]


def metric_rows(m, ref=None):
    return [[lab, show(m[k], u)] + ([show(ref[k], u)] if ref else []) for k, (lab, u, _, _) in METRICS.items()]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="src", help="saved dump JSON (pcb_route_check.py --save)")
    ap.add_argument("--ref", help="dump of a board the user finished by hand: print its numbers alongside")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit code 1 when anything is found")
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
    r = review(d)
    ref = review(load(a.ref))["metrics"] if a.ref else None
    if ref:
        r["reference"], r["behind"] = ref, behind(r["metrics"], ref)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        for row in metric_rows(r["metrics"], ref):
            print(f"{row[0]:<36} {row[1]:>14}" + (f"   reference {row[2]}" if ref else ""))
        j = r["jobs"]
        print(f"GND vias by job: beside a GND pad {j['pad']}, return for a layer change {j['return']}, joining planes {j['plane']}, "
              f"none {len(r['findings']['H'])}\n")
        lim, was_cut = outcap.limit_of(a), False
        for k, name in NAMES.items():
            items = r["findings"][k]
            state = "NOT EVALUATED" if k in r["skipped"] and not items else "ok" if not items else f"look at {len(items)}"
            print(f"LR-{k} {name:<32} {state}" + (f" ({r['skipped'][k]})" if k in r["skipped"] else ""))
            was_cut |= outcap.print_items(items, lim)
            if k == "B" and r["caps"]:
                print("    caps in the path, parts on each side (every load must be across from the supply):")
                was_cut |= outcap.print_items(r["caps"], lim)
        if ref:
            print("\nBehind the reference: " + ("; ".join(r["behind"]) or "nothing"))
        if was_cut:
            outcap.note_saved(outcap.save_full(r, "pcb_layout_review"))
        print("\nFix each finding or write down why it stays (W37). A finding whose cause is a part position is fixed by moving the part.")
    raise SystemExit(1 if a.strict and any(r["findings"].values()) else 0)


if __name__ == "__main__":
    main()
