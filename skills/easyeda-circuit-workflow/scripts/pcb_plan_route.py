#!/usr/bin/env python3
"""Planned routing check (W15): check a person-decided path (list of bend points) before drawing it in EasyEDA, and produce route_out.json.

This is not an autorouter. Paths are written in the plan JSON; this script only does rule checks and GND stitching via calculation.
pcb_route_apply.py does the applying.

Usage:
  python3 scripts/pcb_route_check.py --save pcb_dump.json           # 1) dump the current PCB's pads and outline
  python3 scripts/pcb_plan_route.py plan.json --pads pcb_dump.json -o route_out.json   # 2) check the plan
  python3 scripts/pcb_route_apply.py route_out.json --dry-run --replace-all   # 3) preview, then apply if it passed
  (without --pads it reads straight from the bridge. --with-existing: also include already-drawn traces/vias as obstacles)

Plan JSON (units mil, y is + upward, layer 1 top / 2 bottom / 15–44 inner 1–30; on a 4-layer board 15 = L2, 16 = L3):
{
  "board": [x0, y0, x1, y1],                 # if omitted, the dump's outline bbox
  "rules": {"clearance_mm": 0.2, "edge_mm": 0.3, "via_pad_mm": 0.25, "smd_exit_mm": 1.0,
            "via_d_mm": 0.6, "via_hole_mm": 0.3, "pad_entry_mm": 1.5, "hole_gap_mm": 0.5},
  "keepouts": [{"name": "module body", "layers": [1], "box": [x0, y0, x1, y1], "vias": true}],
  "routes": [{"net": "VSYS", "layer": 2, "width_mm": 0.6, "points": [[x, y], [x, y], ...]}],
  "vias": [{"net": "3V3", "x": 440, "y": 1290}, {"net": "VSYS", "x": 0, "y": 0, "d_mm": 1.0, "hole_mm": 0.5}],
  "stitch": {"net": "GND", "near_vias": true, "crossings": true, "near_pads": true, "cuts": true, "grid_mm": 8, "along_mm": 0}
                                             # if "stitch" is omitted, no stitching
}
- Put the first and last point of a path on a pad center or a via. Where the layer changes, list a via in vias.
- keepouts: same side under parts whose body sits on the board (W14), in front of antennas, etc. The pad entry section within pad_entry_mm of a pad center is allowed.
  With "vias": true, no vias either in that zone (W22).
- stitch places GND vias by purpose (W35, W38): beside layer changes, at the corners of signal crossings (the pair across the
  cut first, up to four), beside GND SMD pads (they connect through the GND pour on the pad's side), facing each other across
  long cuts of the GND-plane side, then a grid that ties the planes. A blocked grid point moves to the nearest free spot. along_mm adds
  vias along long traces of the nets in "along_nets" (all nets if left out); use it for clocks and other noisy nets only.
- Use trace widths decided with trace_width.py.
- Layers: a route on a layer that is not copper, or that the PCB does not have (dump copperLayers), is a failure (PL-L).
  pcb_route_apply.py erases top, bottom and every inner layer the plan draws on, so plan inner-layer routes here too,
  or it stops when the board already has inner traces in the erase scope.

Checks: all of pcb_route_check.py A–J (angle, floating ends, bends, SMD entry/exit, clearance, via-pad, outline) + keepouts (PL-K) + layers (PL-L).
  K keepout  a trace or via inside a keepout zone (W14, W22)
  L layers   a route on a non-copper layer or a layer this PCB does not have
Exit code: 0 if no problems, 1 otherwise. pcb_route_apply.py applies only if fails in the result file is empty.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcb_layout_review as quality  # noqa: E402
import pcb_route_check as rc  # noqa: E402
from pcb_geom import MM, Pad, dist, point_seg_dist  # noqa: E402

RULES = dict(rc.DEFAULTS, via_d_mm=0.6, via_hole_mm=0.3, pad_entry_mm=1.5, hole_gap_mm=0.5)


def build(plan, dump, with_existing=False):
    """Plan → route_check dump format (lines, vias, pads, board)."""
    r = dict(RULES, **plan.get("rules", {}))
    vd, vh = r["via_d_mm"] * MM, r["via_hole_mm"] * MM
    lines, vias = [], []
    if with_existing:
        lines += [dict(l, existing=True) for l in dump.get("lines", [])]
        vias += [dict(v, existing=True) for v in dump.get("vias", [])]
    for i, rt in enumerate(plan.get("routes", [])):
        pts = rt["points"]
        w = round(rt["width_mm"] * MM, 2) if "width_mm" in rt else rt["width_mil"]
        for j, (a, b) in enumerate(zip(pts, pts[1:])):
            lines.append({"id": f"p{i:03d}_{j:02d}", "net": rt["net"], "layer": rt["layer"], "a": list(a), "b": list(b), "w": w})
    for i, v in enumerate(plan.get("vias", [])):
        vias.append({"id": f"pv{i:03d}", "net": v["net"], "x": v["x"], "y": v["y"],
                     "d": v["d_mm"] * MM if "d_mm" in v else vd, "h": v["hole_mm"] * MM if "hole_mm" in v else vh})
    d = {"lines": lines, "vias": vias, "pads": dump.get("pads", []), "outline": dump.get("outline", [])}
    if plan.get("board"):
        d["board"] = plan["board"]
    elif dump.get("board"):
        d["board"] = dump["board"]
    return d, r


def keepout_issues(d, plan, r):
    pads = [Pad.from_dump(p) for p in d["pads"]]
    entry = r["pad_entry_mm"] * MM
    out = []
    for k in plan.get("keepouts", []):
        x0, y0, x1, y1 = k["box"]
        layers = k.get("layers", [1, 2])
        name = k.get("name", str(k["box"]))
        for l in d["lines"]:
            if l.get("existing") or l["layer"] not in layers:
                continue
            hw = l["w"] / 2
            n = max(1, int(dist(l["a"], l["b"]) / 2))
            for i in range(n + 1):
                x = l["a"][0] + (l["b"][0] - l["a"][0]) * i / n
                y = l["a"][1] + (l["b"][1] - l["a"][1]) * i / n
                if x0 - hw <= x <= x1 + hw and y0 - hw <= y <= y1 + hw and \
                        min((dist((x, y), (p.x, p.y)) for p in pads), default=1e9) > entry:
                    out.append(f"{l['net']} L{l['layer']} ({x:.0f},{y:.0f}) in keepout '{name}'")
                    break
        if k.get("vias"):
            for v in d["vias"]:
                rr = (v.get("d") or 24) / 2
                if not v.get("existing") and x0 - rr <= v["x"] <= x1 + rr and y0 - rr <= v["y"] <= y1 + rr:
                    out.append(f"via {v['net']} ({v['x']:.0f},{v['y']:.0f}) in keepout '{name}'")
    return out


def pad_hole(q, p):
    """Drill diameter (mil) of a through-hole pad from the dump; 0 for SMD. Older dumps without "hole": 60% of the smaller pad size."""
    if q.get("layer") != 12:
        return 0
    h = q.get("hole")
    if isinstance(h, (list, tuple)):
        h = next((v for v in h if isinstance(v, (int, float))), None)
    return float(h) if isinstance(h, (int, float)) and h > 0 else 0.6 * min(p.w, p.h)


def add_stitching(d, plan, r, dump_layers=None):
    """GND vias by purpose (W18, W35, W38): ① beside signal/power vias that change layers, at signal crossings ② beside GND
    SMD pads, across long cuts ③ along long traces when asked ④ grid that ties the planes. A spot that already has a tie gets no second one. Returns the vias added."""
    st = plan.get("stitch")
    dump_layers = {"copperLayers": (dump_layers or {}).get("copperLayers")}
    if not st:
        return []
    net = st.get("net", "GND")
    vd, vh = r["via_d_mm"] * MM, r["via_hole_mm"] * MM
    rad = vd / 2
    clr, edge, vpg = r["clearance_mm"] * MM, r["edge_mm"] * MM, r["via_pad_mm"] * MM
    pads = [Pad.from_dump(p) for p in d["pads"]]
    holes = [pad_hole(q, p) for q, p in zip(d["pads"], pads)]
    hgap = r["hole_gap_mm"] * MM
    board = rc.board_bbox(d)
    keep = [k for k in plan.get("keepouts", []) if k.get("vias")]
    added = []

    def ok(x, y, spacing):
        if board and not (board[0] + edge + rad <= x <= board[2] - edge - rad and board[1] + edge + rad <= y <= board[3] - edge - rad):
            return False
        if any(k["box"][0] - rad <= x <= k["box"][2] + rad and k["box"][1] - rad <= y <= k["box"][3] + rad for k in keep):
            return False
        for p, h in zip(pads, holes):
            g = p.edge_dist((x, y)) - rad
            if (p.smd and g < vpg) or (p.net != net and g < clr):
                return False
            if h and dist((x, y), (p.x, p.y)) - h / 2 - vh / 2 < hgap:  # drill-to-drill, same net too
                return False
        for l in d["lines"]:
            if l["net"] != net and point_seg_dist((x, y), l["a"], l["b"]) - l["w"] / 2 - rad < clr:
                return False
        for v in d["vias"] + added:
            gap = dist((x, y), (v["x"], v["y"])) - rad - (v.get("d") or vd) / 2
            if gap < (clr if v["net"] != net else 0) or dist((x, y), (v["x"], v["y"])) < spacing:
                return False
        return True

    def put(x, y):
        added.append({"id": f"st{len(added):03d}", "net": net, "x": round(x, 1), "y": round(y, 1), "d": vd, "h": vh})

    if st.get("near_vias", True):  # ① within 2 mm
        for v in [v for v in d["vias"] if v["net"] != net]:
            done = False
            for rr in (1.1, 1.4, 1.65, 2.0):
                for k in range(16):
                    a = k * math.pi / 8
                    x, y = v["x"] + rr * MM * math.cos(a), v["y"] + rr * MM * math.sin(a)
                    if ok(x, y, 1.1 * MM):
                        put(x, y)
                        done = True
                        break
                if done:
                    break
    ties = [(p.x, p.y) for p in pads if p.net == net and not p.smd] + [(v["x"], v["y"]) for v in d["vias"] if v["net"] == net]

    def tied(x, y, gap):
        return any(dist((x, y), t) < gap for t in ties + [(v["x"], v["y"]) for v in added])

    def all_ties():
        return ties + [(v["x"], v["y"]) for v in added]

    outer = quality.two_sided(dict(dump_layers, lines=d["lines"]))
    if st.get("crossings", True) and outer:  # ① return path over a crossed trace: the pair across the cut first, then the others
        for c in quality.crossings(d):
            spots = [(c["at"][0] + g * MM * math.cos(k * math.pi / 12), c["at"][1] + g * MM * math.sin(k * math.pi / 12))
                     for g in (0.7, 0.9, 1.1, 1.4, 1.7, 2.1, 2.5, 3.0, 3.6) for k in range(24)]
            spots = [q for q in spots if quality.nearest(q, c["pts"]) <= quality.CROSS_NEAR]
            tied_at = quality.corners_tied(c, all_ties())
            free = {k: next((q for q in spots if quality.corner(c, q) == k and ok(*q, 0.9 * MM)), None)
                    for k in ((1, 1), (1, -1), (-1, 1), (-1, -1)) if k not in tied_at}
            have = tied_at | {k for k, q in free.items() if q}
            if quality.bridged(have):   # without a pair on one side of the signal, single vias here would not help
                for k, q in free.items():
                    if q:
                        put(*q)
    if st.get("near_pads", True):  # ② at the edge of GND SMD pads
        for p in [p for p in pads if p.smd and p.net == net]:
            if any(p.edge_dist(t) <= 2 * MM for t in ties + [(v["x"], v["y"]) for v in added]):
                continue
            spots = [(p.x + (p.radius() + g * MM) * math.cos(k * math.pi / 8), p.y + (p.radius() + g * MM) * math.sin(k * math.pi / 8))
                     for g in (0.6, 0.9, 1.3, 1.8) for k in range(16)]
            spot = min((q for q in spots if p.edge_dist(q) <= 2 * MM and ok(*q, 1.1 * MM)), key=p.edge_dist, default=None)
            if spot:
                put(*spot)
    if st.get("cuts", True) and outer:  # ② across long cuts of the GND-plane side, one on each side
        _, walls, sides = quality.cut_sides(d)
        for _, _, p in sides:
            if any(dist(p, t) <= quality.TIE_GAP and quality.in_sight(p, t, walls) for t in all_ties()):
                continue
            spots = [(p[0] + g * MM * math.cos(k * math.pi / 8), p[1] + g * MM * math.sin(k * math.pi / 8))
                     for g in (0, 0.3, 0.6, 1.0, 1.5) for k in range(16 if g else 1)]
            spot = next((q for q in spots if quality.in_sight(p, q, walls) and ok(*q, 0.9 * MM)), None)
            if spot:
                put(*spot)
    step = st.get("along_mm", 0) * MM
    if step:  # ③ along long traces of the chosen nets
        for l in d["lines"]:
            if l["net"] == net or l["net"] not in st.get("along_nets", [l["net"]]):
                continue
            L = dist(l["a"], l["b"])
            if L < step:
                continue
            ux, uy = (l["b"][0] - l["a"][0]) / L, (l["b"][1] - l["a"][1]) / L
            off = l["w"] / 2 + clr + rad + 4
            for i in range(1, int(L // step) + 1):
                cx, cy = l["a"][0] + ux * (step * i - step / 2), l["a"][1] + uy * (step * i - step / 2)
                for side in (1, -1):
                    x, y = cx - uy * off * side, cy + ux * off * side
                    if ok(x, y, step * 0.7):
                        put(x, y)
                        break
    grid = st.get("grid_mm", 8) * MM
    if grid and board:  # ④ grid that ties the planes; a blocked point moves to the nearest free spot
        shifts = [(0, 0)] + [(q * grid * math.cos(k * math.pi / 4), q * grid * math.sin(k * math.pi / 4))
                             for q in (0.12, 0.24, 0.36) for k in range(8)]
        y = board[1] + grid / 2
        while y < board[3]:
            x = board[0] + grid / 2
            while x < board[2]:
                if not tied(x, y, grid * 0.6):
                    spot = next(((x + dx, y + dy) for dx, dy in shifts if ok(x + dx, y + dy, grid * 0.5)), None)
                    if spot:
                        put(*spot)
                x += grid
            y += grid
    return added


def layer_issues(plan, dump):
    """Routes on non-copper layers, or on copper layers this PCB does not have."""
    known = {L["id"] for L in dump.get("copperLayers", [])}
    out = []
    for i, rt in enumerate(plan.get("routes", [])):
        layer = rt.get("layer")
        if not (layer in (1, 2) or (isinstance(layer, int) and 15 <= layer <= 44)):
            out.append(f"route {i} ({rt.get('net')}) on layer {layer}: not a copper layer (1, 2, 15–44)")
        elif known and layer not in known:
            out.append(f"route {i} ({rt.get('net')}) on layer {layer}: this PCB has copper layers {sorted(known)}")
    return out


def plan_route(plan, dump, with_existing=False):
    d, r = build(plan, dump, with_existing)
    stitch = add_stitching(d, plan, r, dump)
    d["vias"] += stitch
    opts = {k: r[k] for k in rc.DEFAULTS}
    issues = rc.check(d, opts)
    issues["K"] = keepout_issues(d, plan, r)
    issues["L"] = layer_issues(plan, dump)
    fails = [f"{'PL' if k in ('K', 'L') else 'RC'}-{k} {msg}" for k, msgs in issues.items() for msg in msgs]
    out = {"tracks": [{"net": l["net"], "layer": l["layer"], "a": l["a"], "b": l["b"], "w": l["w"]}
                      for l in d["lines"] if not l.get("existing")],
           "vias": [{"net": v["net"], "x": v["x"], "y": v["y"], "d": round(v["d"], 2), "h": round(v.get("h") or v["d"] / 2, 2)}
                    for v in d["vias"] if not v.get("existing")],
           "stitch_count": len(stitch), "layers": rc.layer_summary(d), "fails": fails}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan")
    ap.add_argument("--pads", help="dump made with pcb_route_check.py --save (read from the bridge if omitted)")
    ap.add_argument("-o", "--output", default="route_out.json")
    ap.add_argument("--with-existing", action="store_true", help="also include already-drawn traces/vias as obstacles")
    a = ap.parse_args()
    plan = json.load(open(a.plan))
    if a.pads:
        dump = json.load(open(a.pads))
        dump = dump.get("result", dump)
    else:
        from eda_exec import execute
        res = execute(rc.DUMP_JS)
        if not res.get("success"):
            sys.exit(f"Query failed: {str(res)[:500]}")
        dump = res["result"]
    out = plan_route(plan, dump, a.with_existing)
    json.dump(out, open(a.output, "w"), ensure_ascii=False, indent=1)
    print("\n".join(out["fails"]) if out["fails"] else "Check passed")
    lay = out["layers"]
    print(f"{len(out['tracks'])} traces, {len(out['vias'])} vias (GND stitching {out['stitch_count']}), "
          f"copper on GND-plane side {lay['opposite_side_copper_mm']} mm → {a.output}")
    raise SystemExit(1 if out["fails"] else 0)


if __name__ == "__main__":
    main()
