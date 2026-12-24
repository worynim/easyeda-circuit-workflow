#!/usr/bin/env python3
"""Summarize routing results as text and build a PASS/FAIL table (references/pcb-rules.md "Review method").

Usage:
  python3 scripts/pcb_route_check.py            # current PCB
  python3 scripts/pcb_route_check.py --json     # summary and issue list as JSON
  python3 scripts/pcb_route_check.py --save dump.json   # save a dump (also used as pcb_plan_route.py input)
  python3 scripts/pcb_route_check.py --from dump.json   # from a saved dump (offline)
  python3 scripts/pcb_route_check.py --clearance-mm 0.2 --edge-mm 0.3 --via-pad-mm 0.25 --smd-exit-mm 1.0

Checks (printed as RC-A … RC-K so they do not read as rule IDs; JSON keys stay A … K):
  A angle   traces not at 0°/45°/90° (W1)
  B floating end  a trace end touching no other same-net trace, via, or pad (trace fragments, incompletely joined traces)
  C split straight line  two traces of the same net/layer/width join in a straight line at a point with nothing else there (can be merged into one)
  D via    a via touching no same-net trace or pad (GND excluded since stitching vias attach to the plane; vias without a net also excluded)
  E bend    two same-net/layer traces meeting at a point without a pad/via and bending at 90° or less (W1),
            or a branch forming an angle smaller than 90° (acute) with the trunk at a T-branch.
            Traces meeting at a pad or via are not treated as bends
  F square pad entry  a trace attached to an SMD square pad in a direction off the pad axis (45°, etc.) (W20). Accounts for pad rotation.
            Through-hole pads (round or square) are an exception
  G SMD exit  a trace leaving an SMD pad along the axis bends within --smd-exit-mm (default 1 mm) of the pad edge (W12).
            Exception if it continues straight into another pad, via, or T-branch (also a T-branch whose trunk EasyEDA
            split into two collinear pieces at the junction)
  H clearance    edge-to-edge clearance between copper of different nets (traces, vias, pads) below --clearance-mm (default 0.2 mm) (W4). Pad-to-pad is not checked
  I via-pad  via edge to SMD pad edge clearance below --via-pad-mm (default 0.25 mm), or a via in a pad (W11)
  J outline    a trace or via within --edge-mm (default 0.3 mm) of the board outline bbox (W9). Skipped if the outline cannot be read
  K floating copper  a fill (pour) piece touching fewer than 2 same-net pads, vias, or trace ends (W28).
            0 means an island touching nothing, 1 means a piece touching at only one point. Also reports pours with preserve islands on.
            Fill piece paths come in 10-mil units (scaled automatically). Through-hole pads and vias sit in a clearance hole
            joined by thermal spokes, so a point on a ring inside the pad also counts as touching.
            The pour outline is drawn with a line width, so copper reaches half that width past the piece path, and pieces
            closer than that width are one piece of copper.
            Run after rebuilding fills (pcb_PrimitivePour.rebuildAllCopperRegions). Skipped if there are no fills

The summary shows traces and vias per net, and non-GND copper length per layer (W16 "opposite-side copper length").
Open nets (not connected) are judged not by this script but by the DRC violation list from pcb_drc.py.
Units are mil (per the trace/via/pad getters). Layers: 1 Top, 2 Bottom, 11 Board Outline, 12 Multi (through-hole),
15–44 inner 1–30 (on a 4-layer board 15 = layer 2, 16 = layer 3). The dump also includes the copper layer list (copperLayers) and
the differential pairs registered in EasyEDA (diffPairs), copper fill shapes (copperFills: net, layer, bbox) and
keepout regions (regions: layer, rule types, name, bbox). Pads carry their drill (hole).
pcb_hs_check.py does the high-speed/differential pair checks from this dump.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outcap  # noqa: E402
from pcb_geom import MM, Pad, corner_angle, dist, octilinear, point_seg_dist, seg_seg_dist  # noqa: E402

TOL = 1.0          # distance at which endpoints count as the same (mil)
ANGLE_TOL = 0.5    # angle tolerance (degrees)
ARC_STEP = 15.0    # arcs in copper outlines become chords of at most this angle (degrees) …
ARC_SAG = 0.05     # … and at most this far from the arc, in path units (10 mil or mil)
STITCH_NETS = {"GND"}
DEFAULTS = {"clearance_mm": 0.2, "edge_mm": 0.3, "via_pad_mm": 0.25, "smd_exit_mm": 1.0}

DUMP_JS = """
const out = { lines: [], vias: [], pads: [], outline: [] };
for (const l of await eda.pcb_PrimitiveLine.getAll()) {
  const layer = l.getState_Layer();
  const a = [l.getState_StartX(), l.getState_StartY()], b = [l.getState_EndX(), l.getState_EndY()];
  if (layer === 11) { out.outline.push(a, b); continue; }
  if (layer !== 1 && layer !== 2 && !(layer >= 15 && layer <= 44)) continue;  // top, bottom, inner 1–30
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
      rot: p.getState_Rotation ? p.getState_Rotation() : 0, hole: p.getState_Hole ? p.getState_Hole() : null });
out.pours = [];
for (const p of (await eda.pcb_PrimitivePour.getAll()) || [])
  out.pours.push({ id: p.getState_PrimitiveId(), net: p.getState_Net() || "", layer: p.getState_Layer(),
    name: p.getState_PourName ? p.getState_PourName() : "", lw: p.getState_LineWidth ? p.getState_LineWidth() : 0,
    keepIslands: !!(p.getState_PreserveSilos && p.getState_PreserveSilos()) });
out.fills = [];
for (const q of (await eda.pcb_PrimitivePoured.getAll()) || [])
  for (const f of (q.getState_PourFills() || []))
    if (f.fill && f.path) out.fills.push({ pour: q.getState_PourPrimitiveId(), layer: q.getState_Layer(), path: f.path.getSource() });
out.copperFills = []; out.regions = [];
try { for (const f of (await eda.pcb_PrimitiveFill.getAll()) || []) {
  const bb = await eda.pcb_Primitive.getPrimitivesBBox([f.getState_PrimitiveId()]);
  out.copperFills.push({ id: f.getState_PrimitiveId(), net: f.getState_Net() || "", layer: f.getState_Layer(),
    bbox: bb ? [bb.minX, bb.minY, bb.maxX, bb.maxY] : null }); } } catch (e) {}
try { for (const r of (await eda.pcb_PrimitiveRegion.getAll()) || []) {
  const bb = await eda.pcb_Primitive.getPrimitivesBBox([r.getState_PrimitiveId()]);
  out.regions.push({ id: r.getState_PrimitiveId(), layer: r.getState_Layer(), rules: r.getState_RuleType() || [],
    name: r.getState_RegionName ? r.getState_RegionName() || "" : "", bbox: bb ? [bb.minX, bb.minY, bb.maxX, bb.maxY] : null }); } } catch (e) {}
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
    """Outline points in the dump → (x0, y0, x1, y1). Falls back to d["board"], then None."""
    if d.get("board"):
        return tuple(d["board"])
    pts = d.get("outline") or []
    if len(pts) < 2:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def point_on_segment(p, a, b):
    """Whether p lies on segment ab (excluding endpoints) — a T-branch."""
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


def used_layers(d):
    """Copper layers the board uses. EasyEDA lists all 32; status 0 is EPCB_LayerStatus.NOT_USED (2, hidden, is a used layer).
    Entries without a status (older dumps) count as used."""
    return [L for L in d.get("copperLayers") or [] if L.get("status") != 0]


def arc_points(a, angle, b):
    """Points of the arc from a to b, close enough together (ARC_STEP, ARC_SAG), without a. Positive angles run counterclockwise (y up)."""
    if abs(angle) < 1e-6 or dist(a, b) < 1e-9:
        return [b]
    h = 0.5 / math.tan(math.radians(angle) / 2)
    cx, cy = (a[0] + b[0]) / 2 - (b[1] - a[1]) * h, (a[1] + b[1]) / 2 + (b[0] - a[0]) * h
    dx, dy = a[0] - cx, a[1] - cy
    step = min(ARC_STEP, math.degrees(2 * math.acos(max(0.0, 1 - ARC_SAG / math.hypot(dx, dy)))))
    n = math.ceil(abs(angle) / step)
    turn = [math.radians(angle) * k / n for k in range(1, n)]
    return [(cx + dx * math.cos(t) - dy * math.sin(t), cy + dx * math.sin(t) + dy * math.cos(t)) for t in turn] + [b]


def ring_points(src):
    """Convert an EasyEDA single-polygon source array into a vertex list. Arcs become short chords ("ARC", angle, end x, end y;
    CARC is read the same way, not confirmed on a board). Other curves use their listed points (approximation)."""
    if src and src[0] == "R":
        x, y, w, h = src[1:5]
        return [(x, y), (x + w, y), (x + w, y - h), (x, y - h)]
    if src and src[0] == "CIRCLE":
        cx, cy, r = src[1:4]
        return [(cx + r * math.cos(k * math.pi / 36), cy + r * math.sin(k * math.pi / 36)) for k in range(72)]
    pts, nums, arc = [], [], False
    for t in src:
        if isinstance(t, str):
            nums, arc = [], t in ("ARC", "CARC")
            continue
        nums.append(t)
        if arc and len(nums) == 3:
            pts += arc_points(pts[-1], nums[0], (nums[1], nums[2])) if pts else [(nums[1], nums[2])]
            nums = []
        elif not arc and len(nums) == 2:
            pts.append(tuple(nums))
            nums = []
    return pts


def rings(src):
    """getSource() result: [..] for a single polygon, [[..], [..]] for a compound one. The first is the outer boundary, the rest are holes."""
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


def fill_scale(d):
    """Unit of fill piece paths: EasyEDA returns them in 10-mil units. Detected from the board outline; 1 if they already look like mil."""
    board = board_bbox(d)
    xs = [abs(t) for f in d.get("fills") or [] for r in rings(f.get("path") or []) for q in r for t in q]
    if not board or not xs:
        return 1
    return 10 if max(xs) * 3 < max(abs(v) for v in board) else 1


def near_edge(pt, rs, reach):
    """pt is within reach of any outline of the piece (outer boundary or hole)."""
    return reach > 0 and any(point_seg_dist(pt, r[i - 1], r[i]) <= reach for r in rs for i in range(len(r)))


def touches(fill_rings, x, y, r, reach=0.0):
    """Pad/via at (x, y) touches the fill: its center, or a point on a ring of radius r (thermal spokes reach the pad edge).
    reach: half the pour's outline width, which is copper outside the path."""
    return in_fill((x, y), fill_rings) or any(
        in_fill((x + r * math.cos(k * math.pi / 8), y + r * math.sin(k * math.pi / 8)), fill_rings) for k in range(16)
    ) or near_edge((x, y), fill_rings, r + reach if reach else 0)


def pieces_joined(a, b, gap):
    """True if the outlines of two fill pieces come within gap (the pour's outline width) of each other."""
    ba, bb = ([min(q[0] for q in r[0]), min(q[1] for q in r[0]), max(q[0] for q in r[0]), max(q[1] for q in r[0])] for r in (a, b))
    if gap <= 0 or ba[0] - gap > bb[2] or bb[0] - gap > ba[2] or ba[1] - gap > bb[3] or bb[1] - gap > ba[3]:
        return False
    near = [q for r in b for q in r if ba[0] - gap <= q[0] <= ba[2] + gap and ba[1] - gap <= q[1] <= ba[3] + gap]
    return any(near_edge(q, b, gap) for r in a for q in r) or any(near_edge(q, a, gap) for q in near)


def check_pours(d):
    """K: count same-net connection points (pads, vias, trace ends) in each fill piece."""
    out = []
    pours = {p["id"]: p for p in d.get("pours") or []}
    for p in pours.values():
        if p.get("keepIslands"):
            out.append(f"{p['net']} L{p['layer']} pour {p.get('name') or p['id']}: preserve islands is on")
    k = fill_scale(d)
    pads = [(q, Pad.from_dump(q)) for q in d["pads"]]
    pieces = []
    for f in d.get("fills") or []:
        p = pours.get(f.get("pour"), {})
        net, layer = p.get("net", f.get("net", "")), f.get("layer", p.get("layer"))
        rs = [[(x * k, y * k) for x, y in r] for r in rings(f.get("path") or [])]
        if not rs or len(rs[0]) < 3:
            continue
        lw = p.get("lw") or 0
        n = sum(1 for v in d["vias"] if v["net"] == net and touches(rs, v["x"], v["y"], 0.45 * (v.get("d") or 24), lw / 2))
        for q, pad in pads:
            if q.get("net") == net and q.get("layer", 1) in (layer, 12):
                r = 0.45 * (max(pad.w, pad.h) if q.get("layer") == 12 else min(pad.w, pad.h))
                n += touches(rs, q["x"], q["y"], r, lw / 2)
        n += sum(1 for l in d["lines"] if l["net"] == net and l["layer"] == layer
                 for e in ("a", "b") if in_fill(l[e], rs) or near_edge(l[e], rs, lw / 2))
        pieces.append({"net": net, "layer": layer, "rs": rs, "n": n, "lw": lw})
    group = list(range(len(pieces)))   # pieces joined by the outline width are one piece of copper: add their contacts up
    weak = [i for i, p in enumerate(pieces) if p["n"] < 2 and p["lw"]]
    for i in weak:
        for j, q in enumerate(pieces):
            p = pieces[i]
            if group[i] != group[j] and (p["net"], p["layer"]) == (q["net"], q["layer"]) and pieces_joined(p["rs"], q["rs"], p["lw"]):
                old, new = group[i], group[j]
                group = [new if g == old else g for g in group]
    total = {}
    for g, p in zip(group, pieces):
        total[g] = total.get(g, 0) + p["n"]
    for g, p in zip(group, pieces):
        if total[g] < 2:
            xs, ys = [q[0] for q in p["rs"][0]], [q[1] for q in p["rs"][0]]
            what = "island touching nothing" if total[g] == 0 else "touches at only one point"
            out.append(f"{p['net']} L{p['layer']} piece ({min(xs):.0f},{min(ys):.0f})-({max(xs):.0f},{max(ys):.0f}): {what}")
    return out


def check(d, opts=None):
    o = dict(DEFAULTS, **(opts or {}))
    clr, edge, vpg, smd_exit = (o["clearance_mm"] * MM, o["edge_mm"] * MM, o["via_pad_mm"] * MM, o["smd_exit_mm"] * MM)
    lines, vias = d["lines"], d["vias"]
    pads = [Pad.from_dump(p) for p in d["pads"]]
    issues = {k: [] for k in "ABCDEFGHIJ"}
    issues["K"] = check_pours(d)

    def tag_of(l):
        return f"{l['net'] or '(no net)'} L{l['layer']} ({l['a'][0]:.0f},{l['a'][1]:.0f})-({l['b'][0]:.0f},{l['b'][1]:.0f})"

    def touching(pt, layer, net, skip_id):
        """List of same-net objects touching pt (trace ends, trace middles, vias, pads)."""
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
        """A description string if the trace bends before going straight out of the pad for smd_exit."""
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
            if len(ends) == 2 and collinear(ends[0], ends[1]) and not collinear(cur, ends[0]):
                return None  # T-branch onto a trunk that EasyEDA split into two pieces at the junction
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
            return f"straight before bend {straight / MM:.2f} mm < {smd_exit / MM:.2f} mm" if straight < smd_exit - TOL else None

    for l in lines:
        tag = tag_of(l)
        if not angle_ok(l["a"], l["b"]):
            issues["A"].append(tag)
        for end in ("a", "b"):
            hits = touching(l[end], l["layer"], l["net"], l["id"])
            if not hits:
                issues["B"].append(f"{tag} end {end.upper()}")
            ends = [h[1] for h in hits if h[0] == "end"]
            others = [h for h in hits if h[0] != "end"]
            far_l = l["b"] if end == "a" else l["a"]
            if len(ends) == 1 and not others:
                m = ends[0]
                if m["w"] == l["w"] and l["id"] < m["id"] and collinear(l, m):
                    issues["C"].append(f"{tag} + next trace")
                if l["id"] < m["id"]:
                    inner = corner_angle(l[end], far_l, far_end(m, l[end]))
                    if inner <= 90 + ANGLE_TOL:
                        issues["E"].append(f"{tag} end {end.upper()} bend {inner:.0f}°")
            for kind, m in hits:  # T-branch: the smaller angle between branch (l) and trunk (m)
                if kind == "mid" and not [h for h in hits if h[0] in ("via", "pad")]:
                    ang = min(corner_angle(l[end], far_l, m["a"]), corner_angle(l[end], far_l, m["b"]))
                    if ang < 90 - ANGLE_TOL:
                        issues["E"].append(f"{tag} end {end.upper()} acute T-branch {ang:.0f}°")
            for kind, p in others:
                if kind != "pad" or not p.smd:
                    continue
                if p.kind == "rect" and not p.axis_aligned(l["a"], l["b"]):
                    issues["F"].append(f"{tag} → {p.des}.{p.num}")
                elif p.axis_aligned(l["a"], l["b"]):
                    g = smd_exit_issue(l, end, p)
                    if g:
                        issues["G"].append(f"{tag} {p.des}.{p.num} {g}")

    # D: floating vias
    for v in vias:
        if v["net"] in STITCH_NETS or not v["net"]:  # vias without a net are treated as mounting holes etc.
            continue
        pt = (v["x"], v["y"])
        r = via_r(v) + TOL
        touched = any(l["net"] == v["net"] and (dist(pt, l["a"]) <= r or dist(pt, l["b"]) <= r) for l in lines)
        touched = touched or any(p.net == v["net"] and p.contains(pt, via_r(v)) for p in pads)
        if not touched:
            issues["D"].append(f"{v['net'] or '(no net)'} via ({v['x']:.0f},{v['y']:.0f})")

    # H: clearance to copper of other nets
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
                    issues["H"].append(f"{tag_of(l)} ↔ via {v['net'] or '(no net)'} ({v['x']:.0f},{v['y']:.0f}) {gap / MM:.2f} mm")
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
                    issues["H"].append(f"via {v['net']} ({v['x']:.0f},{v['y']:.0f}) ↔ via {w['net']} {gap / MM:.2f} mm")
        for p, ppb in pb:
            if not p.smd and differ(v["net"], p.net) and bbox_gap(b, ppb) < clr:
                gap = p.edge_dist((v["x"], v["y"])) - via_r(v)
                if short(gap):
                    issues["H"].append(f"via {v['net']} ({v['x']:.0f},{v['y']:.0f}) ↔ {p.des}.{p.num} {gap / MM:.2f} mm")
            # I: via to SMD pad (regardless of net)
            if p.smd and bbox_gap(b, ppb) < vpg:
                gap = p.edge_dist((v["x"], v["y"])) - via_r(v)
                if gap < vpg - 0.1:
                    what = "via in pad" if p.edge_dist((v["x"], v["y"])) < 0 else f"gap {gap / MM:.2f} mm"
                    issues["I"].append(f"via {v['net'] or '(no net)'} ({v['x']:.0f},{v['y']:.0f}) ↔ {p.des}.{p.num} {what}")

    # J: board outline
    bb = board_bbox(d)
    if bb:
        x0, y0, x1, y1 = bb

        def edge_gap(pt, r):
            return min(pt[0] - x0, x1 - pt[0], pt[1] - y0, y1 - pt[1]) - r

        for l in lines:
            g = min(edge_gap(l["a"], l["w"] / 2), edge_gap(l["b"], l["w"] / 2))
            if g < edge - 0.1:
                issues["J"].append(f"{tag_of(l)} to outline {g / MM:.2f} mm")
        for v in vias:
            g = edge_gap((v["x"], v["y"]), via_r(v))
            if g < edge - 0.1:
                issues["J"].append(f"via {v['net']} ({v['x']:.0f},{v['y']:.0f}) to outline {g / MM:.2f} mm")
    return issues


def summary(d):
    nets = {}
    for l in d["lines"]:
        s = nets.setdefault(l["net"] or "(no net)", {"lines": 0, "len_mm": 0.0, "vias": 0, "layers": set(), "widths": set()})
        s["lines"] += 1
        s["len_mm"] += dist(l["a"], l["b"]) / MM
        s["layers"].add(l["layer"])
        s["widths"].add(round(l["w"] / MM, 2))
    for v in d["vias"]:
        s = nets.setdefault(v["net"] or "(no net)", {"lines": 0, "len_mm": 0.0, "vias": 0, "layers": set(), "widths": set()})
        s["vias"] += 1
    return {n: {"lines": s["lines"], "len_mm": round(s["len_mm"], 1), "vias": s["vias"],
                "layers": sorted(s["layers"]), "widths_mm": sorted(s["widths"])} for n, s in sorted(nets.items())}


def layer_summary(d):
    """W16: non-GND copper length per layer. The shorter side is the 'GND-plane side (opposite side)', and its length is the opposite-side copper length."""
    by, inner = {1: 0.0, 2: 0.0}, {}
    for l in d["lines"]:
        if l["net"] not in STITCH_NETS:
            tgt = by if l["layer"] in (1, 2) else inner
            tgt[l["layer"]] = tgt.get(l["layer"], 0.0) + dist(l["a"], l["b"]) / MM
    signal_vias = sum(1 for v in d["vias"] if v["net"] not in STITCH_NETS)
    minor = min(by, key=by.get)
    out = {"top_mm": round(by[1], 1), "bottom_mm": round(by[2], 1), "gnd_side": "top" if minor == 1 else "bottom",
           "opposite_side_copper_mm": round(by[minor], 1), "signal_vias": signal_vias}
    if inner:  # 4+ layers: inner-layer copper length (traces on a GND plane layer are violation candidates (M3))
        out["inner_mm"] = {f"L{k}": round(v, 1) for k, v in sorted(inner.items())}
    return out


NAMES = {"A": "angle 0/45/90°", "B": "floating trace end", "C": "split straight line", "D": "floating via",
         "E": "bend ≤ 90°", "F": "off-axis SMD square pad entry", "G": "short straight SMD exit",
         "H": "copper clearance", "I": "via-pad clearance", "J": "outline margin", "K": "floating copper"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--from", dest="src", help="saved dump JSON")
    ap.add_argument("--save", help="save the dump to a file")
    ap.add_argument("--net-table", action="store_true", help="print the per-net table even when there are many nets")
    outcap.add_args(ap)
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k.replace("_", "-"), type=float, default=v)
    a = ap.parse_args()
    if a.src:
        with open(a.src, encoding="utf-8") as f:
            d = json.load(f)
        d = d.get("result", d)
    else:
        from eda_exec import execute
        res = execute(DUMP_JS)
        if not res.get("success"):
            sys.exit(f"Query failed: {str(res)[:500]}")
        d = res["result"]
    if a.save:
        with open(a.save, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    opts = {k: getattr(a, k) for k in DEFAULTS}
    issues, summ, lay = check(d, opts), summary(d), layer_summary(d)
    skipped = [] if board_bbox(d) else ["J"]
    if a.json:
        print(json.dumps({"summary": summ, "layers": lay, "issues": issues, "skipped": skipped}, ensure_ascii=False, indent=2))
    else:
        if a.net_table or len(summ) <= 15:
            print(f"{'Net':<16} {'Trk':>4} {'Len mm':>7} {'Vias':>4}  Layers Width mm")
            for n, s in summ.items():
                print(f"{n:<16} {s['lines']:>4} {s['len_mm']:>7} {s['vias']:>4}  {s['layers']!s:<5} {s['widths_mm']}")
        else:
            print(f"{len(summ)} routed nets (per-net table: --net-table, or --json)")
        print(f"\nNon-GND copper per layer: top {lay['top_mm']} mm / bottom {lay['bottom_mm']} mm, "
              f"GND-plane side ({lay['gnd_side']}) copper {lay['opposite_side_copper_mm']} mm, signal vias {lay['signal_vias']} (W16)")
        if lay.get("inner_mm"):
            print(f"Non-GND inner-layer copper: {lay['inner_mm']} — for 4+ layers, high-speed-rules.md M rules instead of W16 (no traces on GND plane layers)")
        print()
        lim, cut = outcap.limit_of(a), False
        for k, name in NAMES.items():
            state = "SKIP" if k in skipped else ("PASS" if not issues[k] else "FAIL")
            print(f"RC-{k} {name:<14} {state} ({len(issues[k])})")
            cut |= outcap.print_items(issues[k], lim)
        if cut:
            outcap.note_saved(outcap.save_full({"summary": summ, "layers": lay, "issues": issues}, "pcb_route_check"))
        print("\nCheck open nets with the violation list from pcb_drc.py.")
    raise SystemExit(1 if any(issues.values()) else 0)


if __name__ == "__main__":
    main()
