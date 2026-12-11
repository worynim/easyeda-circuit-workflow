#!/usr/bin/env python3
"""회로도 넷리스트와 PCB 패드 넷을 비교한다. importChanges 전후에 쓴다 (references/api-pitfalls.md).

사용법:
  python3 scripts/sync_check.py           # 차이를 출력. 차이가 있으면 종료 코드 1
  python3 scripts/sync_check.py --json
  python3 scripts/sync_check.py --page 1 --pcb 2   # 회로도·PCB가 여럿일 때 (번호 또는 이름, eda_exec.py --docs)

- 반영 전: 무엇이 바뀔지 본다. 반영 후: 차이가 0이어야 한다.
- 같은 Designator가 "PCB에 없음"과 "PCB에만 있음"에 함께 나오면 회로도와 PCB의 Unique ID가 달라
  importChanges가 그 부품을 아무 말 없이 건너뛴 것이다.
- 넷 이름이 달라도 같은 핀들이 묶여 있으면 연결은 같다. 이름만 다른 넷은 따로 표시한다
  (회로도에서 이름을 안 붙인 넷은 PCB에 `$`로 시작하는 자동 이름이 나온다).
- 회로도에서 addIntoPcb:false로 뺀 부품은 "PCB에 없음"에 나올 수 있다. 의도한 것인지 확인한다.

읽기 전용이다. 회로도를 잠깐 열었다가 원래 문서로 돌아온다.
"""
import argparse
import json
import sys

from eda_exec import execute, open_pcb_js, open_sch_js

DUMP_JS = """
const sch = JSON.parse(await eda.sch_Netlist.getNetlist("JLCEDA") || "{}");
__OPEN_PCB__
const pcbInfo = __pcb;
const pcb = [];
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId()) || [];
  pcb.push({ des: c.getState_Designator(),
    uid: c.getState_UniqueId ? c.getState_UniqueId() : null,
    pins: pins.map(p => [String(p.getState_PadNumber()), p.getState_Net() || ""]) });
}
if (before && before.uuid && before.uuid !== pcbInfo.uuid) { try { await eda.dmt_EditorControl.openDocument(before.uuid); } catch (e) {} }
return { sch, pcb };
"""


def sch_pins(netlist):
    """회로도: {(des, pin번호): net}, {des: unique id}"""
    pins, uids = {}, {}
    for comp in (netlist.get("components") or {}).values():
        p = comp.get("props") or {}
        des = p.get("Designator")
        if not des:
            continue
        uids[des] = p.get("Unique ID") or p.get("UniqueId") or ""
        for pin in (comp.get("pinInfoMap") or {}).values():
            pins[(des, str(pin.get("number")))] = pin.get("net") or ""
    return pins, uids


def pcb_pins(pcb):
    pins, uids = {}, {}
    for c in pcb:
        des = c.get("des")
        if not des:
            continue
        uids[des] = c.get("uid") or ""
        for num, net in c.get("pins", []):
            pins[(des, str(num))] = net
    return pins, uids


def groups(pins):
    """넷 이름 → 핀 묶음. 이름 없는 핀(미연결)은 뺀다."""
    g = {}
    for k, net in pins.items():
        if net:
            g.setdefault(net, set()).add(k)
    return g


def compare(sch, pcb):
    sp, su = sch_pins(sch)
    pp, pu = pcb_pins(pcb)
    sdes, pdes = set(su), set(pu)
    out = {
        "missing_on_pcb": sorted(sdes - pdes),
        "only_on_pcb": sorted(pdes - sdes),
        "uid_mismatch": sorted(d for d in sdes & pdes if su[d] and pu[d] and su[d] != pu[d]),
        "pin_diff": [],
        "renamed_nets": [],
        "connection_diff": [],
    }
    common = sdes & pdes
    for k in sorted(set(sp) | set(pp)):
        if k[0] not in common:
            continue
        if (k in sp) != (k in pp):
            out["pin_diff"].append({"pin": f"{k[0]}.{k[1]}", "sch": sp.get(k), "pcb": pp.get(k)})

    # 연결 비교: 공통 부품의 핀만 보고, 넷 이름 대신 핀 묶음으로 비교한다
    sg = {n: {k for k in s if k[0] in common} for n, s in groups(sp).items()}
    pg = {n: {k for k in s if k[0] in common} for n, s in groups(pp).items()}
    sg = {n: frozenset(s) for n, s in sg.items() if s}
    pg = {n: frozenset(s) for n, s in pg.items() if s}
    by_set_p = {s: n for n, s in pg.items()}
    matched_p = set()
    for n, s in sorted(sg.items()):
        if s in by_set_p:
            matched_p.add(by_set_p[s])
            if by_set_p[s] != n:
                out["renamed_nets"].append({"sch": n, "pcb": by_set_p[s]})
        else:
            pcb_nets = sorted({pp.get(k, "") or "(미연결)" for k in s})
            out["connection_diff"].append({"sch_net": n, "pins": sorted(f"{d}.{p}" for d, p in s), "pcb_nets": pcb_nets})
    for n, s in sorted(pg.items()):
        if n not in matched_p and not any(s == t for t in sg.values()):
            sch_nets = sorted({sp.get(k, "") or "(미연결)" for k in s})
            out["connection_diff"].append({"pcb_net": n, "pins": sorted(f"{d}.{p}" for d, p in s), "sch_nets": sch_nets})
    return out


def report(out):
    both = sorted(set(out["missing_on_pcb"]) & set(out["only_on_pcb"]))
    lines = []
    if out["missing_on_pcb"]:
        lines.append(f"PCB에 없음 (회로도에만 있음): {', '.join(out['missing_on_pcb'])}")
    if out["only_on_pcb"]:
        lines.append(f"PCB에만 있음: {', '.join(out['only_on_pcb'])}")
    if both:
        lines.append(f"  → Unique ID 불일치 의심 (importChanges가 건너뜀): {', '.join(both)}")
    if out["uid_mismatch"]:
        lines.append(f"Unique ID 다름: {', '.join(out['uid_mismatch'])}")
    for d in out["pin_diff"]:
        lines.append(f"핀 차이 {d['pin']}: 회로도 {d['sch']!r} / PCB {d['pcb']!r}")
    for d in out["connection_diff"]:
        if "sch_net" in d:
            lines.append(f"연결 다름: 회로도 넷 {d['sch_net']} {d['pins']} → PCB 넷 {d['pcb_nets']}")
        else:
            lines.append(f"연결 다름: PCB 넷 {d['pcb_net']} {d['pins']} → 회로도 넷 {d['sch_nets']}")
    for d in out["renamed_nets"]:
        lines.append(f"이름만 다름: 회로도 {d['sch']} = PCB {d['pcb']}")
    return lines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--page", help="회로도 시트 번호(1부터) 또는 이름. 그 시트가 속한 회로도의 넷리스트를 쓴다")
    ap.add_argument("--pcb", help="PCB 번호(1부터) 또는 이름")
    a = ap.parse_args()
    js = ("const before = await eda.dmt_SelectControl.getCurrentDocumentInfo();" + open_sch_js(a.page)
          + DUMP_JS.replace("__OPEN_PCB__", open_pcb_js(a.pcb)))
    res = execute(js)
    if not res.get("success"):
        sys.exit(f"조회 실패: {str(res)[:500]}")
    data = res["result"]
    if not data.get("sch"):
        sys.exit("회로도 넷리스트를 읽지 못했습니다 (빈 결과).")
    out = compare(data["sch"], data["pcb"])
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        lines = report(out)
        for l in lines:
            print(l)
        n = sum(len(out[k]) for k in ("missing_on_pcb", "only_on_pcb", "uid_mismatch", "pin_diff", "connection_diff"))
        print(f"차이 {n}건 (이름만 다른 넷 {len(out['renamed_nets'])}개는 차이로 세지 않음)")
    bad = any(out[k] for k in ("missing_on_pcb", "only_on_pcb", "uid_mismatch", "pin_diff", "connection_diff"))
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
