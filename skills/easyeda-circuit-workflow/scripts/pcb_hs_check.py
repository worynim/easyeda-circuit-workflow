#!/usr/bin/env python3
"""High-speed signal and differential pair routing check (references/high-speed-rules.md).

Usage:
  python3 scripts/pcb_hs_check.py --profile usb2                    # all differential pairs registered in EasyEDA, against USB 2.0
  python3 scripts/pcb_hs_check.py --auto-pairs --profile eth100     # find pairs by net name (_P/_N, +/-, DP/DM)
  python3 scripts/pcb_hs_check.py --pairs USB_DP:USB_DN --nets SPI_CLK --clock 'CLK|XTAL'
  python3 scripts/pcb_hs_check.py --from pcb_dump.json --json       # from a pcb_route_check.py --save dump (offline)

Pairs are collected in the order ① EasyEDA differential pair definitions (pcb_Drc.getAllDifferentialPairs) ② --pairs P:N ③ --auto-pairs.
--nets are non-differential high-speed nets (clocks, SPI/SDIO, RMII, etc.). Pair checks (A–C) are skipped; only D–H apply.

Checks (printed as HS-A … HS-H so they do not read as rule IDs; JSON keys stay A … H):
  A pair skew   P and N routed length differ by more than --skew-mm (DP3). Via length is not included
  B pair vias     P and N via counts differ, or one trace has more than --max-vias vias (DP5)
  C coupling        length where P and N do not run together (same layer, parallel, overlapping) exceeds --uncoupled-mm,
                or spacing in parallel sections varies from the median by more than --gap-tol (ratio) (DP2)
  D reference plane      sections with no fill under the trace (adjacent copper layer). Checks the trace center and points on each side (width/2 + 1.5W) (H2).
                If the adjacent layer is a plane layer (PLANE type) and no fill is visible, it is left as "not evaluated"
  E return via   no GND via within --return-via-mm of each high-speed via (H3)
  F clearance        outside the package escape section (--breakout-mm from the pair's pads), less than --pair-clear-mm to other-net copper,
                or less than --clock-clear-mm to nets matching the --clock regex (DP6). GND nets are not checked
  G stubs        T-branches, test point (TP*) pads, and vias touching only one layer on high-speed nets (H8, DP8)
  H outline        high-speed trace within --edge-mm of the board outline bbox (H2)

Profile values are typical values from TI SPRAAR7 Appendix A and Ethernet guides. If the chip datasheet or layout guide gives values, pass them as options.
Units: the dump is in mil, options and output in mm.
"""
import argparse
import json
import math
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outcap  # noqa: E402
from pcb_geom import MM, Pad, dist, point_seg_dist, seg_seg_dist  # noqa: E402
from pcb_route_check import TOL, board_bbox, in_fill, point_on_segment, rings  # noqa: E402

GND_NETS = {"GND"}

# typical values: skew_mm = intra-pair length mismatch, max_vias = vias per trace (TI SPRAAR7 Appendix A, JLCPCB Ethernet guide)
PROFILES = {
    "usb2": {"skew_mm": 1.27, "max_vias": 4, "z": "90 Ω differential ±10%"},
    "usb3": {"skew_mm": 0.127, "max_vias": 2, "z": "90 Ω differential"},
    "pcie": {"skew_mm": 0.127, "max_vias": 2, "z": "85 or 100 Ω differential (per generation/chip guide)"},
    "hdmi": {"skew_mm": 0.127, "max_vias": 2, "z": "100 Ω differential ±10%"},
    "mipi": {"skew_mm": 0.127, "max_vias": 2, "z": "100 Ω differential ±15%"},
    "eth100": {"skew_mm": 1.27, "max_vias": 2, "z": "100 Ω differential ±10%"},
    "eth1g": {"skew_mm": 0.5, "max_vias": 2, "z": "100 Ω differential ±10%"},
    "lvds": {"skew_mm": 0.127, "max_vias": 2, "z": "100 Ω differential"},
    "generic": {"skew_mm": 0.25, "max_vias": 2, "z": "chip guide value"},
}
DEFAULTS = {"pair_clear_mm": 0.76, "clock_clear_mm": 1.27, "breakout_mm": 6.35, "return_via_mm": 2.0,
            "edge_mm": 2.3, "uncoupled_mm": 12.7, "gap_tol": 0.2, "void_w": 1.5, "step_mm": 0.5}

PAIR_PATTERNS = [(r"(.*?)_?D(P|\+)$", (r"\1_DM", r"\1_DN", r"\1DM", r"\1DN", r"\1D-", r"\1_D-")),
                 (r"(.*?)_P$", (r"\1_N",)), (r"(.*?)\+$", (r"\1-",)), (r"(.*?)P$", (r"\1N",))]  # most specific first


def auto_pairs(nets):
    """Find P/N pairs by net name. Result: [(name, P, N)]."""
    found, used = [], set()
    for n in sorted(nets):
        if n in used:
            continue
        for pat, reps in PAIR_PATTERNS:
            if not re.match(pat, n):
                continue
            m = next((x for x in (re.sub(pat, r, n) for r in reps) if x in nets and x != n and x not in used), None)
            if m:
                found.append((re.sub(pat, r"\1", n).rstrip("_") or n, n, m))
                used.update((n, m))
                break
    return found


def seg_len(l):
    return dist(l["a"], l["b"])


def unit(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy) or 1
    return dx / n, dy / n


def samples(l, step):
    """Points along a segment (including both ends)."""
    n = max(1, int(math.ceil(seg_len(l) / step)))
    return [(l["a"][0] + (l["b"][0] - l["a"][0]) * i / n, l["a"][1] + (l["b"][1] - l["a"][1]) * i / n) for i in range(n + 1)]


def stack_order(d):
    """Copper layer order (top → bottom): 1, inner (15..), 2."""
    ids = {c["id"] for c in d.get("copperLayers") or []}
    for coll in ("lines", "fills"):
        for x in d.get(coll) or []:
            ids.add(x.get("layer"))
    inner = sorted(i for i in ids if isinstance(i, int) and 15 <= i <= 44)
    return [1] + inner + [2]


def layer_types(d):
    return {c["id"]: c.get("type") for c in d.get("copperLayers") or []}


def coupled_length(pl, nl, gap_max):
    """Length of P traces that are parallel to and overlap an N trace on the same layer with center distance ≤ gap_max, and the list of those center distances."""
    total, gaps = 0.0, []
    for p in pl:
        up = unit(p["a"], p["b"])
        Lp = seg_len(p)
        if Lp < TOL:
            continue
        best = 0.0
        for q in nl:
            if q["layer"] != p["layer"]:
                continue
            uq = unit(q["a"], q["b"])
            if abs(abs(up[0] * uq[0] + up[1] * uq[1]) - 1) > 1e-3:
                continue
            # project q onto p's direction axis to get the overlapping section
            t1 = (q["a"][0] - p["a"][0]) * up[0] + (q["a"][1] - p["a"][1]) * up[1]
            t2 = (q["b"][0] - p["a"][0]) * up[0] + (q["b"][1] - p["a"][1]) * up[1]
            lo, hi = max(0.0, min(t1, t2)), min(Lp, max(t1, t2))
            if hi - lo <= TOL:
                continue
            g = abs((q["a"][0] - p["a"][0]) * up[1] - (q["a"][1] - p["a"][1]) * up[0])  # distance between centerlines
            if g <= gap_max:
                best = max(best, hi - lo)
                gaps.append(g - (p["w"] + q["w"]) / 2)
        total += min(best, Lp)
    return total, gaps


def check(d, pairs, se_nets, prof, opts=None):
    o = dict(DEFAULTS, **(opts or {}))
    o.update({k: v for k, v in prof.items() if k in ("skew_mm", "max_vias")})
    for k in ("skew_mm", "max_vias"):
        if (opts or {}).get(k) is not None:
            o[k] = opts[k]
    lines, vias = d["lines"], d["vias"]
    pads = [Pad.from_dump(p) for p in d["pads"]]
    gnd = set(o.get("gnd_nets") or GND_NETS)
    clock_re = re.compile(o["clock"]) if o.get("clock") else None
    issues = {k: [] for k in "ABCDEFGH"}
    skipped = {}
    by_net = {}
    for l in lines:
        by_net.setdefault(l["net"], []).append(l)
    vias_of = {}
    for v in vias:
        vias_of.setdefault(v["net"], []).append(v)
    hs_nets = [n for _, p, q in pairs for n in (p, q)] + list(se_nets)
    partner = {}
    for _, p, q in pairs:
        partner[p], partner[q] = q, p
    report = {"pairs": [], "nets": []}

    # A–C: pairs
    for name, p, q in pairs:
        pl, nl = by_net.get(p, []), by_net.get(q, [])
        lp, ln = sum(map(seg_len, pl)) / MM, sum(map(seg_len, nl)) / MM
        vp, vn = len(vias_of.get(p, [])), len(vias_of.get(q, []))
        row = {"pair": name, "p": p, "n": q, "len_p_mm": round(lp, 2), "len_n_mm": round(ln, 2),
               "skew_mm": round(abs(lp - ln), 3), "vias_p": vp, "vias_n": vn}
        if not pl or not nl:
            issues["A"].append(f"{name}: not routed (P {len(pl)} traces, N {len(nl)} traces)")
            report["pairs"].append(row)
            continue
        if abs(lp - ln) > o["skew_mm"] + 1e-6:
            issues["A"].append(f"{name}: skew {abs(lp - ln):.3f} mm > {o['skew_mm']} mm (P {lp:.2f} / N {ln:.2f})")
        if vp != vn:
            issues["B"].append(f"{name}: via counts differ P {vp} / N {vn}")
        if max(vp, vn) > o["max_vias"]:
            issues["B"].append(f"{name}: {max(vp, vn)} vias > {o['max_vias']}")
        w = max(l["w"] for l in pl + nl)
        gap_max = o.get("gap_max_mm", 0) * MM or max(4 * w, 1.0 * MM)
        cp, gaps = coupled_length(pl, nl, gap_max)
        cn, _ = coupled_length(nl, pl, gap_max)
        unc = (lp + ln) / 2 - (cp + cn) / 2 / MM
        row.update({"coupled_pct": round(100 * cp / MM / lp, 1) if lp else 0, "uncoupled_mm": round(unc, 2)})
        if unc > o["uncoupled_mm"]:
            issues["C"].append(f"{name}: uncoupled length {unc:.1f} mm > {o['uncoupled_mm']} mm")
        if gaps:
            med = statistics.median(gaps)
            row.update({"gap_min_mm": round(min(gaps) / MM, 3), "gap_max_mm": round(max(gaps) / MM, 3)})
            if med > 0 and (max(gaps) - min(gaps)) > o["gap_tol"] * med + 0.02 * MM:
                issues["C"].append(f"{name}: pair spacing varies {min(gaps) / MM:.3f}–{max(gaps) / MM:.3f} mm (median {med / MM:.3f})")
        report["pairs"].append(row)

    for n in se_nets:
        report["nets"].append({"net": n, "len_mm": round(sum(map(seg_len, by_net.get(n, []))) / MM, 2),
                               "vias": len(vias_of.get(n, []))})

    # D: reference plane
    order, ltype = stack_order(d), layer_types(d)
    fills_by_layer = {}
    for f in d.get("fills") or []:
        rs = rings(f.get("path") or [])
        if rs and len(rs[0]) >= 3:
            fills_by_layer.setdefault(f.get("layer"), []).append(rs)
    step = o["step_mm"] * MM
    for n in hs_nets:
        bad, unknown, first = 0.0, False, None
        for l in by_net.get(n, []):
            if l["layer"] not in order:
                continue
            i = order.index(l["layer"])
            adj = [order[j] for j in (i - 1, i + 1) if 0 <= j < len(order)]
            seen = [a for a in adj if fills_by_layer.get(a)]
            if not seen:
                if any(ltype.get(a) == "PLANE" for a in adj):
                    unknown = True
                    continue
            ux, uy = unit(l["a"], l["b"])
            off = l["w"] / 2 + o["void_w"] * l["w"]
            pts = samples(l, step)
            for pt in pts:
                probes = [pt, (pt[0] - uy * off, pt[1] + ux * off), (pt[0] + uy * off, pt[1] - ux * off)]
                ok = any(all(any(in_fill(q, rs) for rs in fills_by_layer.get(a, [])) for q in probes) for a in adj)
                if not ok:
                    bad += seg_len(l) / max(1, len(pts) - 1)
                    first = first or (pt, l["layer"])
        if unknown and not bad:
            skipped.setdefault("D", []).append(f"{n}: adjacent layer is a plane layer, so splits cannot be read (not evaluated)")
        if bad > TOL:
            (x, y), L = first
            issues["D"].append(f"{n}: section without reference plane {bad / MM:.1f} mm, first at L{L} ({x:.0f},{y:.0f})")

    # E: return vias
    gvias = [v for v in vias if v["net"] in gnd]
    for n in hs_nets:
        for v in vias_of.get(n, []):
            near = min((dist((v["x"], v["y"]), (g["x"], g["y"])) for g in gvias), default=float("inf"))
            if near > o["return_via_mm"] * MM:
                txt = "none" if near == float("inf") else f"{near / MM:.2f} mm"
                issues["E"].append(f"{n} via ({v['x']:.0f},{v['y']:.0f}): nearest GND via {txt} > {o['return_via_mm']} mm")

    # F: clearance
    own_pads = {}
    for p in pads:
        own_pads.setdefault(p.net, []).append(p)
    brk = o["breakout_mm"] * MM
    for n in hs_nets:
        mine = {n, partner.get(n)}
        near_pads = [p for m in mine for p in own_pads.get(m, [])]
        hits = {}
        for l in by_net.get(n, []):
            pts = [pt for pt in samples(l, step) if all(dist(pt, (p.x, p.y)) > brk for p in near_pads)]
            if not pts:
                continue
            for m in lines:
                if m["layer"] != l["layer"] or m["net"] in mine or m["net"] in gnd:
                    continue
                need = (o["clock_clear_mm"] if clock_re and clock_re.search(m["net"] or "") else o["pair_clear_mm"]) * MM
                if seg_seg_dist(l["a"], l["b"], m["a"], m["b"]) - (l["w"] + m["w"]) / 2 >= need:
                    continue
                g = min(point_seg_dist(pt, m["a"], m["b"]) for pt in pts) - (l["w"] + m["w"]) / 2
                if g < need - 0.1:
                    key = m["net"] or "(no net)"
                    hits[key] = min(hits.get(key, (g, need))[0], g), need
            for v in vias:
                if v["net"] in mine or v["net"] in gnd:
                    continue
                need = (o["clock_clear_mm"] if clock_re and clock_re.search(v["net"] or "") else o["pair_clear_mm"]) * MM
                g = min(dist(pt, (v["x"], v["y"])) for pt in pts) - l["w"] / 2 - (v.get("d") or 24) / 2
                if g < need - 0.1:
                    key = f"via {v['net'] or '(no net)'}"
                    hits[key] = min(hits.get(key, (g, need))[0], g), need
        for k, (g, need) in sorted(hits.items()):
            issues["F"].append(f"{n} ↔ {k}: {g / MM:.2f} mm < {need / MM:.2f} mm")

    # G: stubs
    for n in hs_nets:
        ls = by_net.get(n, [])
        for l in ls:
            for e in ("a", "b"):
                pt = l[e]
                if any(point_on_segment(pt, m["a"], m["b"]) for m in ls if m is not l and m["layer"] == l["layer"]):
                    if not any(p.contains(pt, TOL) for p in own_pads.get(n, [])) and \
                            not any(dist(pt, (v["x"], v["y"])) <= (v.get("d") or 24) / 2 for v in vias_of.get(n, [])):
                        issues["G"].append(f"{n} L{l['layer']} ({pt[0]:.0f},{pt[1]:.0f}): T-branch")
        for p in own_pads.get(n, []):
            if re.match(r"^TP\d", p.des or ""):
                issues["G"].append(f"{n}: test point {p.des} (not allowed on high-speed nets)")
        for v in vias_of.get(n, []):
            r = (v.get("d") or 24) / 2 + TOL
            layers = {l["layer"] for l in ls if dist(l["a"], (v["x"], v["y"])) <= r or dist(l["b"], (v["x"], v["y"])) <= r}
            layers |= {1 if p.layer in (1, 12) else p.layer for p in own_pads.get(n, []) if p.contains((v["x"], v["y"]), r)}
            if len(layers) < 2:
                issues["G"].append(f"{n} via ({v['x']:.0f},{v['y']:.0f}): touches only one layer (via stub)")

    # H: outline
    bb = board_bbox(d)
    if bb:
        x0, y0, x1, y1 = bb
        for n in hs_nets:
            worst = None
            for l in by_net.get(n, []):
                for pt in (l["a"], l["b"]):
                    g = min(pt[0] - x0, x1 - pt[0], pt[1] - y0, y1 - pt[1]) - l["w"] / 2
                    worst = g if worst is None else min(worst, g)
            if worst is not None and worst < o["edge_mm"] * MM - 0.1:
                issues["H"].append(f"{n}: to outline {worst / MM:.2f} mm < {o['edge_mm']} mm")
    else:
        skipped.setdefault("H", []).append("could not read the board outline")
    return issues, skipped, report


NAMES = {"A": "pair skew", "B": "pair vias", "C": "coupling/spacing", "D": "ref plane", "E": "return via",
         "F": "other-net gap", "G": "stub/test point", "H": "outline dist"}


def collect_pairs(d, args):
    pairs = [(p.get("name") or p["p"], p["p"], p["n"]) for p in d.get("diffPairs") or [] if p.get("p") and p.get("n")]
    for s in args.pairs or []:
        p, n = s.split(":")
        pairs.append((p, p, n))
    if args.auto_pairs:
        nets = {l["net"] for l in d["lines"]} | {p.get("net") for p in d["pads"]}
        nets.discard("")
        nets.discard(None)
        have = {x for _, p, n in pairs for x in (p, n)}
        pairs += [t for t in auto_pairs(nets) if t[1] not in have and t[2] not in have]
    seen, out = set(), []
    for t in pairs:
        if (t[1], t[2]) not in seen:
            seen.add((t[1], t[2]))
            out.append(t)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="src", help="dump made with pcb_route_check.py --save")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--profile", default="generic", choices=sorted(PROFILES))
    ap.add_argument("--pairs", nargs="*", help="P:N net pairs")
    ap.add_argument("--auto-pairs", action="store_true", help="find pairs by net name")
    ap.add_argument("--nets", default="", help="non-differential high-speed nets, comma-separated")
    ap.add_argument("--clock", help="regex for clock/periodic signal net names (--clock-clear-mm applies to these nets)")
    ap.add_argument("--gnd", default="GND", help="GND net names, comma-separated")
    ap.add_argument("--skew-mm", type=float)
    ap.add_argument("--max-vias", type=int)
    ap.add_argument("--gap-max-mm", type=float, default=0, help="only parallel sections within this distance count as 'coupled' (default: the larger of 4× trace width and 1 mm)")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k.replace("_", "-"), type=float, default=v)
    outcap.add_args(ap)
    a = ap.parse_args()
    if a.src:
        d = json.load(open(a.src))
        d = d.get("result", d)
    else:
        from eda_exec import execute
        from pcb_route_check import DUMP_JS
        res = execute(DUMP_JS)
        if not res.get("success"):
            sys.exit(f"Query failed: {str(res)[:500]}")
        d = res["result"]
    pairs = collect_pairs(d, a)
    se = [n.strip() for n in a.nets.split(",") if n.strip()]
    if not pairs and not se:
        sys.exit("No high-speed nets to check. Register differential pairs in EasyEDA, or pass --pairs, --auto-pairs, --nets.")
    opts = {k: getattr(a, k) for k in DEFAULTS}
    opts.update({"skew_mm": a.skew_mm, "max_vias": a.max_vias, "clock": a.clock, "gap_max_mm": a.gap_max_mm,
                 "gnd_nets": [g.strip() for g in a.gnd.split(",") if g.strip()]})
    prof = PROFILES[a.profile]
    issues, skipped, rep = check(d, pairs, se, prof, opts)
    if a.json:
        print(json.dumps({"profile": a.profile, "report": rep, "issues": issues, "skipped": skipped}, ensure_ascii=False, indent=2))
    else:
        print(f"Profile {a.profile}: target impedance {prof['z']}, pair skew ≤ {a.skew_mm or prof['skew_mm']} mm, "
              f"vias per trace ≤ {a.max_vias if a.max_vias is not None else prof['max_vias']}")
        print("(This script does not measure impedance. Check against the per-net width table that width/spacing match the fab calculator's values.)\n")
        if rep["pairs"]:
            print(f"{'Pair':<14} {'P mm':>8} {'N mm':>8} {'Δ mm':>7} {'ViaP/N':>7} {'Cpl%':>6} {'Gap mm':>13}")
            for r in rep["pairs"]:
                gap = f"{r.get('gap_min_mm', '-')}–{r.get('gap_max_mm', '-')}"
                print(f"{r['pair']:<14} {r['len_p_mm']:>8} {r['len_n_mm']:>8} {r['skew_mm']:>7} "
                      f"{str(r['vias_p']) + '/' + str(r['vias_n']):>7} {r.get('coupled_pct', '-'):>6} {gap:>13}")
        for r in rep["nets"]:
            print(f"{r['net']:<14} {r['len_mm']:>8} mm, vias {r['vias']}")
        print()
        lim, cut = outcap.limit_of(a), False
        for k, name in NAMES.items():
            if k in ("A", "B", "C") and not pairs:
                state = "N/A"
            else:
                state = "PASS" if not issues[k] else "FAIL"
                if k in skipped and not issues[k]:
                    state = "SKIP"
            print(f"HS-{k} {name:<12} {state} ({len(issues[k])})")
            cut |= outcap.print_items(issues[k], lim)
            outcap.print_items(skipped.get(k, []), 0)
        if cut:
            outcap.note_saved(outcap.save_full({"report": rep, "issues": issues, "skipped": skipped}, "pcb_hs_check"))
    raise SystemExit(1 if any(issues.values()) else 0)


if __name__ == "__main__":
    main()
