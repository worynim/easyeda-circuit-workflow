#!/usr/bin/env python3
"""고속 신호·차동 쌍 배선 검사 (references/high-speed-rules.md).

사용법:
  python3 scripts/pcb_hs_check.py --profile usb2                    # EasyEDA에 등록한 차동 쌍 전부를 USB 2.0 기준으로
  python3 scripts/pcb_hs_check.py --auto-pairs --profile eth100     # 넷 이름(_P/_N, +/-, DP/DM)으로 쌍을 찾음
  python3 scripts/pcb_hs_check.py --pairs USB_DP:USB_DN --nets SPI_CLK --clock 'CLK|XTAL'
  python3 scripts/pcb_hs_check.py --from pcb_dump.json --json       # pcb_route_check.py --save 덤프로 (오프라인)

쌍은 ① EasyEDA 차동 쌍 정의(pcb_Drc.getAllDifferentialPairs) ② --pairs P:N ③ --auto-pairs 순으로 모은다.
--nets는 차동이 아닌 고속 넷(클럭, SPI·SDIO, RMII 등)이다. 쌍 검사(A–C)는 빼고 D–H만 본다.

검사:
  A 쌍 길이차   P와 N의 배선 길이 차가 --skew-mm 초과 (DP3). 비아 길이는 넣지 않는다
  B 쌍 비아     P와 N의 비아 수가 다르거나, 한 선의 비아가 --max-vias 초과 (DP5)
  C 결합        P와 N이 나란히(같은 층, 평행, 겹치는 구간) 가지 않는 길이가 --uncoupled-mm 초과,
                또는 나란한 구간의 간격이 중앙값에서 --gap-tol(비율) 넘게 변함 (DP2)
  D 기준면      선 아래(인접 구리층)에 채우기가 없는 구간. 선 중심과 양옆 (선폭/2 + 1.5W) 지점을 같이 본다 (H2).
                인접층이 plane 층(PLANE 형식)이고 채우기가 안 보이면 "평가 안 됨"으로 둔다
  E 리턴 비아   고속 넷 비아마다 --return-via-mm 안에 GND 비아가 없음 (H3)
  F 간격        패키지 탈출 구간(쌍의 패드에서 --breakout-mm) 밖에서, 다른 넷 구리까지 --pair-clear-mm 미만,
                --clock 정규식에 맞는 넷까지 --clock-clear-mm 미만 (DP6). GND 넷은 보지 않는다
  G 스텁        고속 넷의 T 분기, 테스트 포인트(TP*) 패드, 한 층에만 닿은 비아 (H8, DP8)
  H 외곽        고속 선이 보드 외곽 bbox에서 --edge-mm 안 (H2)

프로필 값은 TI SPRAAR7 부록 A와 이더넷 가이드의 대표값이다. 칩 데이터시트·레이아웃 가이드 값이 있으면 그 값을 옵션으로 넣는다.
단위: 덤프는 mil, 옵션과 출력은 mm.
"""
import argparse
import json
import math
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcb_geom import MM, Pad, dist, point_seg_dist, seg_seg_dist  # noqa: E402
from pcb_route_check import TOL, board_bbox, in_fill, point_on_segment, rings  # noqa: E402

GND_NETS = {"GND"}

# 대표값: skew_mm = 쌍 안 길이차, max_vias = 한 선의 비아 수 (TI SPRAAR7 부록 A, JLCPCB 이더넷 가이드)
PROFILES = {
    "usb2": {"skew_mm": 1.27, "max_vias": 4, "z": "90 Ω 차동 ±10%"},
    "usb3": {"skew_mm": 0.127, "max_vias": 2, "z": "90 Ω 차동"},
    "pcie": {"skew_mm": 0.127, "max_vias": 2, "z": "85 또는 100 Ω 차동 (세대·칩 가이드)"},
    "hdmi": {"skew_mm": 0.127, "max_vias": 2, "z": "100 Ω 차동 ±10%"},
    "mipi": {"skew_mm": 0.127, "max_vias": 2, "z": "100 Ω 차동 ±15%"},
    "eth100": {"skew_mm": 1.27, "max_vias": 2, "z": "100 Ω 차동 ±10%"},
    "eth1g": {"skew_mm": 0.5, "max_vias": 2, "z": "100 Ω 차동 ±10%"},
    "lvds": {"skew_mm": 0.127, "max_vias": 2, "z": "100 Ω 차동"},
    "generic": {"skew_mm": 0.25, "max_vias": 2, "z": "칩 가이드 값"},
}
DEFAULTS = {"pair_clear_mm": 0.76, "clock_clear_mm": 1.27, "breakout_mm": 6.35, "return_via_mm": 2.0,
            "edge_mm": 2.3, "uncoupled_mm": 12.7, "gap_tol": 0.2, "void_w": 1.5, "step_mm": 0.5}

PAIR_PATTERNS = [(r"(.*?)_?D(P|\+)$", (r"\1_DM", r"\1_DN", r"\1DM", r"\1DN", r"\1D-", r"\1_D-")),
                 (r"(.*?)_P$", (r"\1_N",)), (r"(.*?)\+$", (r"\1-",)), (r"(.*?)P$", (r"\1N",))]  # 구체적인 것부터


def auto_pairs(nets):
    """넷 이름으로 P/N 쌍을 찾는다. 결과: [(이름, P, N)]."""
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
    """선분 위 점들 (양 끝 포함)."""
    n = max(1, int(math.ceil(seg_len(l) / step)))
    return [(l["a"][0] + (l["b"][0] - l["a"][0]) * i / n, l["a"][1] + (l["b"][1] - l["a"][1]) * i / n) for i in range(n + 1)]


def stack_order(d):
    """구리층 순서 (위 → 아래): 1, 내층(15..), 2."""
    ids = {c["id"] for c in d.get("copperLayers") or []}
    for coll in ("lines", "fills"):
        for x in d.get(coll) or []:
            ids.add(x.get("layer"))
    inner = sorted(i for i in ids if isinstance(i, int) and 15 <= i <= 44)
    return [1] + inner + [2]


def layer_types(d):
    return {c["id"]: c.get("type") for c in d.get("copperLayers") or []}


def coupled_length(pl, nl, gap_max):
    """P 선들 중 N 선과 같은 층에서 평행하고 겹치며 중심 거리 ≤ gap_max인 길이, 그리고 그 중심 거리 목록."""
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
            # q를 p 방향 축에 투영해 겹치는 구간
            t1 = (q["a"][0] - p["a"][0]) * up[0] + (q["a"][1] - p["a"][1]) * up[1]
            t2 = (q["b"][0] - p["a"][0]) * up[0] + (q["b"][1] - p["a"][1]) * up[1]
            lo, hi = max(0.0, min(t1, t2)), min(Lp, max(t1, t2))
            if hi - lo <= TOL:
                continue
            g = abs((q["a"][0] - p["a"][0]) * up[1] - (q["a"][1] - p["a"][1]) * up[0])  # 중심선 사이 거리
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

    # A–C: 쌍
    for name, p, q in pairs:
        pl, nl = by_net.get(p, []), by_net.get(q, [])
        lp, ln = sum(map(seg_len, pl)) / MM, sum(map(seg_len, nl)) / MM
        vp, vn = len(vias_of.get(p, [])), len(vias_of.get(q, []))
        row = {"pair": name, "p": p, "n": q, "len_p_mm": round(lp, 2), "len_n_mm": round(ln, 2),
               "skew_mm": round(abs(lp - ln), 3), "vias_p": vp, "vias_n": vn}
        if not pl or not nl:
            issues["A"].append(f"{name}: 배선 없음 (P {len(pl)}선, N {len(nl)}선)")
            report["pairs"].append(row)
            continue
        if abs(lp - ln) > o["skew_mm"] + 1e-6:
            issues["A"].append(f"{name}: 길이차 {abs(lp - ln):.3f} mm > {o['skew_mm']} mm (P {lp:.2f} / N {ln:.2f})")
        if vp != vn:
            issues["B"].append(f"{name}: 비아 수 다름 P {vp} / N {vn}")
        if max(vp, vn) > o["max_vias"]:
            issues["B"].append(f"{name}: 비아 {max(vp, vn)}개 > {o['max_vias']}개")
        w = max(l["w"] for l in pl + nl)
        gap_max = o.get("gap_max_mm", 0) * MM or max(4 * w, 1.0 * MM)
        cp, gaps = coupled_length(pl, nl, gap_max)
        cn, _ = coupled_length(nl, pl, gap_max)
        unc = (lp + ln) / 2 - (cp + cn) / 2 / MM
        row.update({"coupled_pct": round(100 * cp / MM / lp, 1) if lp else 0, "uncoupled_mm": round(unc, 2)})
        if unc > o["uncoupled_mm"]:
            issues["C"].append(f"{name}: 나란하지 않은 길이 {unc:.1f} mm > {o['uncoupled_mm']} mm")
        if gaps:
            med = statistics.median(gaps)
            row.update({"gap_min_mm": round(min(gaps) / MM, 3), "gap_max_mm": round(max(gaps) / MM, 3)})
            if med > 0 and (max(gaps) - min(gaps)) > o["gap_tol"] * med + 0.02 * MM:
                issues["C"].append(f"{name}: 쌍 간격이 {min(gaps) / MM:.3f}–{max(gaps) / MM:.3f} mm로 변함 (중앙값 {med / MM:.3f})")
        report["pairs"].append(row)

    for n in se_nets:
        report["nets"].append({"net": n, "len_mm": round(sum(map(seg_len, by_net.get(n, []))) / MM, 2),
                               "vias": len(vias_of.get(n, []))})

    # D: 기준면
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
            skipped.setdefault("D", []).append(f"{n}: 인접층이 plane 층이라 분할을 읽지 못함 (평가 안 됨)")
        if bad > TOL:
            (x, y), L = first
            issues["D"].append(f"{n}: 기준면 없는 구간 {bad / MM:.1f} mm, 처음 L{L} ({x:.0f},{y:.0f})")

    # E: 리턴 비아
    gvias = [v for v in vias if v["net"] in gnd]
    for n in hs_nets:
        for v in vias_of.get(n, []):
            near = min((dist((v["x"], v["y"]), (g["x"], g["y"])) for g in gvias), default=float("inf"))
            if near > o["return_via_mm"] * MM:
                txt = "없음" if near == float("inf") else f"{near / MM:.2f} mm"
                issues["E"].append(f"{n} 비아 ({v['x']:.0f},{v['y']:.0f}): 가장 가까운 GND 비아 {txt} > {o['return_via_mm']} mm")

    # F: 간격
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
                    key = m["net"] or "(넷 없음)"
                    hits[key] = min(hits.get(key, (g, need))[0], g), need
            for v in vias:
                if v["net"] in mine or v["net"] in gnd:
                    continue
                need = (o["clock_clear_mm"] if clock_re and clock_re.search(v["net"] or "") else o["pair_clear_mm"]) * MM
                g = min(dist(pt, (v["x"], v["y"])) for pt in pts) - l["w"] / 2 - (v.get("d") or 24) / 2
                if g < need - 0.1:
                    key = f"비아 {v['net'] or '(넷 없음)'}"
                    hits[key] = min(hits.get(key, (g, need))[0], g), need
        for k, (g, need) in sorted(hits.items()):
            issues["F"].append(f"{n} ↔ {k}: {g / MM:.2f} mm < {need / MM:.2f} mm")

    # G: 스텁
    for n in hs_nets:
        ls = by_net.get(n, [])
        for l in ls:
            for e in ("a", "b"):
                pt = l[e]
                if any(point_on_segment(pt, m["a"], m["b"]) for m in ls if m is not l and m["layer"] == l["layer"]):
                    if not any(p.contains(pt, TOL) for p in own_pads.get(n, [])) and \
                            not any(dist(pt, (v["x"], v["y"])) <= (v.get("d") or 24) / 2 for v in vias_of.get(n, [])):
                        issues["G"].append(f"{n} L{l['layer']} ({pt[0]:.0f},{pt[1]:.0f}): T 분기")
        for p in own_pads.get(n, []):
            if re.match(r"^TP\d", p.des or ""):
                issues["G"].append(f"{n}: 테스트 포인트 {p.des} (고속 넷에 두지 않음)")
        for v in vias_of.get(n, []):
            r = (v.get("d") or 24) / 2 + TOL
            layers = {l["layer"] for l in ls if dist(l["a"], (v["x"], v["y"])) <= r or dist(l["b"], (v["x"], v["y"])) <= r}
            layers |= {1 if p.layer in (1, 12) else p.layer for p in own_pads.get(n, []) if p.contains((v["x"], v["y"]), r)}
            if len(layers) < 2:
                issues["G"].append(f"{n} 비아 ({v['x']:.0f},{v['y']:.0f}): 한 층에만 닿음 (비아 스텁)")

    # H: 외곽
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
                issues["H"].append(f"{n}: 외곽까지 {worst / MM:.2f} mm < {o['edge_mm']} mm")
    else:
        skipped.setdefault("H", []).append("보드 외곽을 못 읽음")
    return issues, skipped, report


NAMES = {"A": "쌍 길이차", "B": "쌍 비아", "C": "결합·간격 일정", "D": "기준면 연속", "E": "리턴 비아",
         "F": "다른 넷 간격", "G": "스텁·테스트 포인트", "H": "외곽 거리"}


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
    ap.add_argument("--from", dest="src", help="pcb_route_check.py --save 로 만든 덤프")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--profile", default="generic", choices=sorted(PROFILES))
    ap.add_argument("--pairs", nargs="*", help="P:N 넷 쌍")
    ap.add_argument("--auto-pairs", action="store_true", help="넷 이름으로 쌍 찾기")
    ap.add_argument("--nets", default="", help="차동이 아닌 고속 넷, 쉼표로")
    ap.add_argument("--clock", help="클럭·주기 신호 넷 이름 정규식 (이 넷까지는 --clock-clear-mm)")
    ap.add_argument("--gnd", default="GND", help="GND 넷 이름, 쉼표로")
    ap.add_argument("--skew-mm", type=float)
    ap.add_argument("--max-vias", type=int)
    ap.add_argument("--gap-max-mm", type=float, default=0, help="이 거리 안의 평행 구간만 '결합'으로 봄 (기본: 선폭 4배와 1 mm 중 큰 값)")
    for k, v in DEFAULTS.items():
        ap.add_argument("--" + k.replace("_", "-"), type=float, default=v)
    a = ap.parse_args()
    if a.src:
        d = json.load(open(a.src))
        d = d.get("result", d)
    else:
        from eda_exec import execute
        from pcb_route_check import DUMP_JS
        res = execute(DUMP_JS)
        if not res.get("success"):
            sys.exit(f"조회 실패: {str(res)[:500]}")
        d = res["result"]
    pairs = collect_pairs(d, a)
    se = [n.strip() for n in a.nets.split(",") if n.strip()]
    if not pairs and not se:
        sys.exit("검사할 고속 넷이 없다. EasyEDA에 차동 쌍을 등록하거나 --pairs, --auto-pairs, --nets를 준다.")
    opts = {k: getattr(a, k) for k in DEFAULTS}
    opts.update({"skew_mm": a.skew_mm, "max_vias": a.max_vias, "clock": a.clock, "gap_max_mm": a.gap_max_mm,
                 "gnd_nets": [g.strip() for g in a.gnd.split(",") if g.strip()]})
    prof = PROFILES[a.profile]
    issues, skipped, rep = check(d, pairs, se, prof, opts)
    if a.json:
        print(json.dumps({"profile": a.profile, "report": rep, "issues": issues, "skipped": skipped}, ensure_ascii=False, indent=2))
    else:
        print(f"프로필 {a.profile}: 목표 임피던스 {prof['z']}, 쌍 길이차 ≤ {a.skew_mm or prof['skew_mm']} mm, "
              f"선당 비아 ≤ {a.max_vias if a.max_vias is not None else prof['max_vias']}개")
        print("(임피던스는 이 스크립트가 재지 않는다. 제조사 계산기로 구한 폭·간격과 같은지 넷별 폭 표로 확인한다.)\n")
        if rep["pairs"]:
            print(f"{'쌍':<14} {'P mm':>8} {'N mm':>8} {'차 mm':>7} {'비아P/N':>7} {'결합%':>6} {'간격 mm':>13}")
            for r in rep["pairs"]:
                gap = f"{r.get('gap_min_mm', '-')}–{r.get('gap_max_mm', '-')}"
                print(f"{r['pair']:<14} {r['len_p_mm']:>8} {r['len_n_mm']:>8} {r['skew_mm']:>7} "
                      f"{str(r['vias_p']) + '/' + str(r['vias_n']):>7} {r.get('coupled_pct', '-'):>6} {gap:>13}")
        for r in rep["nets"]:
            print(f"{r['net']:<14} {r['len_mm']:>8} mm, 비아 {r['vias']}")
        print()
        for k, name in NAMES.items():
            if k in ("A", "B", "C") and not pairs:
                state = "N/A"
            else:
                state = "PASS" if not issues[k] else "FAIL"
                if k in skipped and not issues[k]:
                    state = "SKIP"
            print(f"{k} {name:<12} {state} ({len(issues[k])})")
            for i in issues[k][:20] + skipped.get(k, []):
                print(f"    - {i}")
            if len(issues[k]) > 20:
                print(f"    ... 외 {len(issues[k]) - 20}건")
    raise SystemExit(1 if any(issues.values()) else 0)


if __name__ == "__main__":
    main()
