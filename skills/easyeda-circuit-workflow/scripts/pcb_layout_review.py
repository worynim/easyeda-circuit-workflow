#!/usr/bin/env python3
"""Layout quality review of a routed board: what DRC and pcb_route_check.py do not judge (W37 self-review).

DRC 0 and RC-A–K passing only mean the board can be made. This script looks at how good the layout is, by position and
purpose, and lists the places to improve. Findings are not errors: fix each one or write down why it stays.

Usage:
  python3 scripts/pcb_layout_review.py                       # current PCB
  python3 scripts/pcb_layout_review.py --from dump.json      # dump saved with pcb_route_check.py --save (offline)
  python3 scripts/pcb_layout_review.py --from dump.json --ref good_board.json   # next to a board the user finished by hand
  python3 scripts/pcb_layout_review.py --json | --strict     # JSON output | exit code 1 when anything but a note is found

Checks (printed as LR-A … LR-K):
  A detour    routed length over 1.3 × the shortest tree between the net's pads, and over 5 mm longer (W23)
  B cap order    a capacitor on a supply net whose removal does not split supply and loads: a stub, not in the path (W24).
            For caps in the path it lists the parts on each side: every load must be on the other side from the supply.
            Supply nets with a pour or copper fill are not evaluated
  C under parts    a trace between the two pads of a small part, or across the inside of a small SMD IC (W36). Switches and connectors
            are not evaluated: only their pads matter there
  D width    a trace wider than the pad it enters (W8)
  E return via    a signal or power via without a GND via or GND through-hole pad within 3 mm (W18; aim for 2 mm).
            Vias of one net side by side count as one
  F GND pad    a GND SMD pad without a GND via within 2 mm of its edge (W35). Pieces of one pad count once. Pads with no GND
            on any other layer around them (antenna keepout) are left out: a via there reaches no plane
  G plane tie    area with GND on both outer layers, farther than 8 mm from the nearest GND via or through-hole pad (W35)
  H extra via    a note, not a fault: a GND via without a layer change, GND pad or crossing at it, and with another tie
            closer than 2 mm that no trace separates from it (W35). Harmless; leave it unless it is in the way
  I bundle    two signal nets linking the same parts that run apart for over half of the shorter one (W15)
  J crossing    a signal crosses a trace of the other side, and its return current has no way over that cut: no pair of GND
            ties close by, one on each side of the crossed trace and both on the same side of the signal (W38).
            Traces that cross close together count as one crossing. Boards with inner layers are not evaluated
  K long cut    a trace of 10 mm or more on the GND-plane side with a stretch where one side of it has no GND tie within
            6 mm that is reachable without crossing a trace: current has to walk around the cut (W38)
            For J and K, first try to remove or shorten the cut; vias are the repair for what is left (W38)

There is no target for the number of vias: E, F, J and K say where one is missing, G where the planes are loose, H where
one repeats its neighbor. The same numbers as ratios make boards of different size comparable (--ref).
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

NEAR = 2.0 * MM          # a pad via counts within this distance of the pad edge
RETURN_NEAR = 3.0 * MM   # a return via counts within this distance of the layer change
LOOSE = 8.0 * MM         # farther than this from a tie: loose plane
TIE_GAP = 6.0 * MM       # reach of a tie beside a long cut
TIE_MIN = 2.0 * MM       # a stitching via closer than this to another tie adds nothing
ONE_CHANGE = 2.0 * MM    # vias of one net closer than this are one layer change
ONE_PAD = 3.0 * MM       # pads with the same number closer than this are pieces of one pad
NO_BODY = re.compile(r"(SW|S|K|BTN|J|P|H|CN|CON|USB|BT)\d")   # switches, connectors: no LR-C
DETOUR, DETOUR_MM = 1.3, 5.0
SMALL_PAIR = 6.0 * MM    # 2-pad parts up to this pad distance
SMALL_IC = 8.0 * MM      # ICs up to this size (modules are judged by W14/W22)
INSIDE = 0.8 * MM        # trace length inside an IC's pad ring that counts
BUNDLE_LEN, BUNDLE_GAP = 15.0 * MM, 1.5 * MM
CROSS_NEAR = 2.5 * MM     # a tie this close to a crossing carries its return current
CROSS_JOIN = 2.0 * MM     # crossings closer than this are one bundle crossing
CUT_LEN = 10.0 * MM      # shorter cuts are walked around easily
NAMES = {"A": "detour", "B": "supply cap as a stub", "C": "trace under a small part", "D": "trace wider than its pad",
         "E": "layer change without return via", "F": "GND pad without a via nearby", "G": "loose GND plane area",
         "H": "GND via beside another tie (note)", "I": "related nets not bundled",
         "J": "crossing without a return path", "K": "long cut without ties on both sides"}
NOTES = {"H"}            # shown, but not counted by --strict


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
        if NO_BODY.match(des or "") or len(poly) < 3 or max(dist(p, q) for p, q in itertools.combinations(poly, 2)) > SMALL_IC:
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
    """(areas farther than LOOSE from a tie, median distance, 95 % distance). Worst point of each area first."""
    ds = sorted(((nearest(p, ties), p) for p in pts), reverse=True)
    out, seen = [], []
    for v, p in ds:
        if v <= LOOSE:
            break
        if nearest(p, seen) > 2 * LOOSE:
            seen.append(p)
            out.append(f"{at(*p)}: nearest GND via {mm(v) if v < 1e9 else '-'} mm away")
    n = len(ds)
    return out, ds[n // 2][0], ds[n // 20][0]


def two_sided(d):
    """False on boards with inner copper: there the next inner plane carries the return current, not the other outer side."""
    return not any(L.get("id", 0) >= 15 for L in rc.used_layers(d)) and not any(l["layer"] >= 15 for l in d["lines"])


def meet(a, b, c, d):
    """Point where segments ab and cd cross, or None."""
    ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
    den = ux * vy - uy * vx
    if abs(den) < 1e-9:
        return None
    t = ((c[0] - a[0]) * vy - (c[1] - a[1]) * vx) / den
    u = ((c[0] - a[0]) * uy - (c[1] - a[1]) * ux) / den
    return (a[0] + t * ux, a[1] + t * uy) if 0 <= t <= 1 and 0 <= u <= 1 else None


def crossings(d):
    """Places where a signal on one outer side crosses a trace on the other: [{"at", "pts", "nets", "n_sig", "n_cut", ...}].
    The cut trace is the one on the GND-plane side, or the supply trace when only one of the two is a signal.
    n_sig, n_cut: unit normals of the signal and of the cut trace. lo/hi: extent of the bundle along each normal."""
    plane = 1 if rc.layer_summary(d)["gnd_side"] == "top" else 2
    ls = [l for l in d["lines"] if l["net"] and not is_ground(l["net"]) and dist(l["a"], l["b"]) > 1]
    found = []
    for t in (l for l in ls if l["layer"] != plane and l["layer"] in (1, 2)):
        for b in (l for l in ls if l["layer"] == plane):
            if t["net"] == b["net"] or (is_power(t["net"]) and is_power(b["net"])):
                continue
            p = meet(t["a"], t["b"], b["a"], b["b"])
            if p:
                found.append((p, (b, t) if is_power(t["net"]) else (t, b)))
    out = []
    while found:
        group, grew = [found.pop(0)], True
        while grew:
            near = [f for f in found if any(dist(f[0], g[0]) <= CROSS_JOIN for g in group)]
            grew = bool(near)
            group += near
            found = [f for f in found if f not in near]
        c = {"pts": [g[0] for g in group], "nets": sorted({g[1][0]["net"] for g in group} | {g[1][1]["net"] for g in group})}
        c["at"] = tuple(sum(p[k] for p in c["pts"]) / len(group) for k in (0, 1))
        for name, k in (("sig", 0), ("cut", 1)):
            l = group[0][1][k]
            L = dist(l["a"], l["b"])
            n = (-(l["b"][1] - l["a"][1]) / L, (l["b"][0] - l["a"][0]) / L)
            v = [q[0] * n[0] + q[1] * n[1] for q in c["pts"]]
            c["n_" + name], c["w_" + name] = n, max(g[1][k]["w"] for g in group) / 2
            c["lo_" + name], c["hi_" + name] = min(v), max(v)
        out.append(c)
    return out


def corner(c, p):
    """Which corner of a crossing a point is in: (side of the signal, side of the cut), 0 when it is on or inside the bundle."""
    out = []
    for k in ("sig", "cut"):
        v = p[0] * c["n_" + k][0] + p[1] * c["n_" + k][1]
        out.append(1 if v > c["hi_" + k] + c["w_" + k] else -1 if v < c["lo_" + k] - c["w_" + k] else 0)
    return tuple(out)


def corners_tied(c, ties):
    return {corner(c, t) for t in ties if nearest(t, c["pts"]) <= CROSS_NEAR} & {(1, 1), (1, -1), (-1, 1), (-1, -1)}


def bridged(tied):
    """The return current gets over the cut: ties on both sides of it, on the same side of the signal. Two ties on a diagonal do
    not help, because the signal itself separates them on the layer that has to carry the current across."""
    return any({(s, 1), (s, -1)} <= tied for s in (1, -1))


def in_sight(p, t, walls):
    return not any(seg_seg_dist(p, t, w["a"], w["b"]) == 0 for w in walls)


def cut_sides(d, step=2.0 * MM):
    """Points beside the traces that cut the GND-plane side: [(net, side, (x, y), facing point)]."""
    plane = 1 if rc.layer_summary(d)["gnd_side"] == "top" else 2
    walls = [l for l in d["lines"] if l["layer"] == plane and l["net"] and not is_ground(l["net"])]
    total = {}
    for l in walls:
        total[l["net"]] = total.get(l["net"], 0) + dist(l["a"], l["b"])
    out = []
    for l in walls:
        L = dist(l["a"], l["b"])
        if total[l["net"]] < CUT_LEN or L < 1:
            continue
        n, off = max(1, int(L / step)), l["w"] / 2 + 0.6 * MM
        nx, ny = -(l["b"][1] - l["a"][1]) / L * off, (l["b"][0] - l["a"][0]) / L * off
        for i in range(n):
            x, y = (l["a"][k] + (l["b"][k] - l["a"][k]) * (i + .5) / n for k in (0, 1))
            out += [(l["net"], 1, (x + nx, y + ny)), (l["net"], -1, (x - nx, y - ny))]
    return plane, walls, out


def layer_fills(d, layer):
    k, pours = rc.fill_scale(d), {p["id"]: p for p in d.get("pours") or []}
    out = []
    for f in d.get("fills") or []:
        p = pours.get(f.get("pour"), {})
        if f.get("layer", p.get("layer")) == layer and is_ground(p.get("net") or ""):
            out.append([[(x * k, y * k) for x, y in r] for r in rc.rings(f.get("path") or [])])
    return out


def long_cuts(d, ties):
    plane, walls, pts = cut_sides(d)
    fills = layer_fills(d, plane)
    bad = {}
    for net, _, p in pts:
        if not any(rc.in_fill(p, f) for f in fills):
            continue   # no GND copper beside the trace here (another trace, a pad, a keepout)
        near = [t for t in ties if dist(p, t) <= TIE_GAP]
        if not any(in_sight(p, t, walls) for t in near):
            bad.setdefault(net, []).append(p)
    return [f"{net}: {len(ps)} spots beside it, first {at(*ps[0])}" for net, ps in sorted(bad.items(), key=lambda kv: -len(kv[1]))]


def pieces(items, same):
    """Join items that belong together, directly or through others: [[item, ...], ...]"""
    out = []
    for it in items:
        hit = [g for g in out if any(same(it, o) for o in g)]
        out = [g for g in out if g not in hit] + [sum(hit, []) + [it]]
    return out


def reaches_gnd(d):
    """f(pad): some other copper layer, inner ones included, has GND within NEAR of the pad, so a via there joins something.
    True when the dump has no GND fill on another layer."""
    layers = {f.get("layer") for f in d.get("fills") or []} - {None}
    fills = {n: layer_fills(d, n) for n in layers}
    step = 0.5 * MM

    def check(p):
        other = [f for n, fs in fills.items() if n != p.layer for f in fs]
        r = p.radius() + NEAR
        k = range(-math.ceil(r / step), math.ceil(r / step) + 1)
        near = (q for q in ((p.x + i * step, p.y + j * step) for i in k for j in k) if p.edge_dist(q) <= NEAR)
        return not other or any(rc.in_fill(q, f) for q in near for f in other)
    return check


def via_jobs(d):
    """Jobs of the GND vias and the places that miss one."""
    vias, tht = gnd_ties(d)
    ties = vias + tht
    change = [v for v in d["vias"] if v["net"] and not is_ground(v["net"])]
    gpads = [(q, p) for q, p in ((q, Pad.from_dump(q)) for q in d["pads"]) if p.smd and is_ground(p.net)]
    # vias of one net side by side are one layer change
    changes = pieces(change, lambda v, o: v["net"] == o["net"] and dist((v["x"], v["y"]), (o["x"], o["y"])) <= ONE_CHANGE)
    no_return = []
    for g in changes:
        far = [(nearest((v["x"], v["y"]), ties), v) for v in g]
        gap, v = max(far, key=lambda t: t[0])
        if gap > RETURN_NEAR:
            no_return.append(f"{v['net']} via {at(v['x'], v['y'])}" + (f", {len(g)} side by side" if len(g) > 1 else "")
                             + (f": nearest GND via {mm(gap)} mm" if gap < 1e9 else ""))
    groups = pieces([p for _, p in gpads], lambda p, q: (p.des, p.num, p.layer) == (q.des, q.num, q.layer)
                    and dist((p.x, p.y), (q.x, q.y)) <= ONE_PAD)
    reach = reaches_gnd(d)
    bare = [g for g in groups if min((p.edge_dist(t) for p in g for t in ties), default=1e9) > NEAR]
    keepout = [g for g in bare if not any(reach(p) for p in g)]
    bare = [g for g in bare if g not in keepout]
    no_pad = [f"{g[0].des}.{g[0].num} {at(g[0].x, g[0].y)}" for g in bare]
    jobs, kept, rest, idle = {"pad": 0, "return": 0, "crossing": 0, "plane": 0}, list(tht), [], []
    cross = crossings(d) if two_sided(d) else []
    walls = [l for l in d["lines"] if l["net"] and not is_ground(l["net"]) and l["layer"] in (1, 2)]
    for v in vias:
        if any(p.edge_dist(v) <= NEAR for _, p in gpads):
            jobs["pad"] += 1
        elif any(dist(v, (c["x"], c["y"])) <= RETURN_NEAR for c in change):
            jobs["return"] += 1
        elif any(corners_tied(c, [v]) for c in cross):
            jobs["crossing"] += 1
        else:
            rest.append(v)
            continue
        kept.append(v)
    for v in rest:
        if not any(dist(v, t) < TIE_MIN and in_sight(v, t, walls) for t in kept):
            jobs["plane"] += 1
            kept.append(v)
        else:
            idle.append(f"GND via {at(*v)}")
    open_cross = [f"{' × '.join(c['nets'][:4])} {at(*c['at'])}" for c in cross if not bridged(corners_tied(c, ties))]
    return {"open_cross": open_cross, "crossings": len(cross), "jobs": jobs, "idle": idle, "no_return": no_return, "changes": len(changes), "no_pad": no_pad, "gnd_pads": len(groups) - len(keepout)}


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
    pts, ties = plane_points(d), sum(gnd_ties(d), [])
    v = via_jobs(d)
    f["E"], f["F"], f["H"] = v["no_return"], v["no_pad"], v["idle"]
    f["G"] = []
    if pts and ties:
        f["G"], med, far = loose_areas(pts, ties)
        m["tie_median_mm"], m["tie_95_mm"] = mm(med), mm(far)
    else:
        skipped["G"] = "no GND fill on both outer layers in the dump, or no GND via"
        m["tie_median_mm"] = m["tie_95_mm"] = None
    f["I"], m["bundled"] = bundles(d)
    f["J"], f["K"] = v["open_cross"], []
    if not two_sided(d):
        skipped["J"] = skipped["K"] = "board with inner layers: high-speed-rules.md H2, H3"
    elif pts and ties:
        f["K"] = long_cuts(d, ties)
    else:
        skipped["K"] = skipped["G"]

    def part(bad, n):
        return (n - bad) / n if n else None
    m["caps_in_path"] = part(len(f["B"]), len(f["B"]) + len(inpath))
    m["returns_covered"] = part(len(f["E"]), v["changes"])
    m["cut_mm"] = rc.layer_summary(d)["opposite_side_copper_mm"]
    m["crossings"] = v["crossings"] if two_sided(d) else None
    m["crossings_bridged"] = part(len(f["J"]), v["crossings"])
    m["gnd_pads_covered"] = part(len(f["F"]), v["gnd_pads"])
    gv = sum(v["jobs"].values()) + len(v["idle"])
    m["gnd_vias_with_job"] = part(len(v["idle"]), gv)
    m["under_parts"], m["wide_entries"] = len(f["C"]), len(f["D"])
    return {"findings": f, "skipped": skipped, "caps": inpath, "jobs": v["jobs"], "metrics": m}


# metric: (label, unit, +1 higher is better / -1 lower is better, difference that matters)
METRICS = {"detour": ("routed / shortest length", "×", -1, 0.05),
           "caps_in_path": ("supply caps in the path", "%", 1, 0.01),
           "returns_covered": ("layer changes with a return via", "%", 1, 0.02),
           "cut_mm": ("traces cutting the GND-plane side", " mm", -1, 10), "crossings": ("signals crossing such a cut", "", -1, 0.5),
           "crossings_bridged": ("signal crossings with a return path", "%", 1, 0.02),
           "gnd_pads_covered": ("GND pads with a via nearby", "%", 1, 0.02),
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
    ap.add_argument("--strict", action="store_true", help="exit code 1 when anything but a note (LR-H) is found")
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
        print(f"GND vias by job: beside a GND pad {j['pad']}, return for a layer change {j['return']}, "
              f"beside a crossing {j['crossing']}, joining planes {j['plane']}, beside another tie {len(r['findings']['H'])}\n")
        lim, was_cut = outcap.limit_of(a), False
        for k, name in NAMES.items():
            items = r["findings"][k]
            state = "NOT EVALUATED" if k in r["skipped"] and not items else "ok" if not items else f"note {len(items)}" if k in NOTES else f"look at {len(items)}"
            print(f"LR-{k} {name:<32} {state}" + (f" ({r['skipped'][k]})" if k in r["skipped"] else ""))
            was_cut |= outcap.print_items(items, lim)
            if k == "B" and r["caps"]:
                print("    caps in the path, parts on each side (every load must be across from the supply):")
                was_cut |= outcap.print_items(r["caps"], lim)
        if ref:
            print("\nBehind the reference: " + ("; ".join(r["behind"]) or "nothing"))
        if was_cut:
            outcap.note_saved(outcap.save_full(r, "pcb_layout_review"))
        print("\nFix each finding or write down why it stays (W37). A finding whose cause is a part position is fixed by moving the part.\n"
              "For LR-J and LR-K, remove or shorten the cut first; add vias only for what is left (W38).")
    raise SystemExit(1 if a.strict and any(v for k, v in r["findings"].items() if k not in NOTES) else 0)


if __name__ == "__main__":
    main()
