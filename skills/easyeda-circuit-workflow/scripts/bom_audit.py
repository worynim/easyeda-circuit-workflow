#!/usr/bin/env python3
"""BOM 일괄 점검 (references/part-selection.md): 회로도 부품 전체의 LCSC 번호·재고·분류·로딩비를 한 번에 본다.

사용법:
  python3 scripts/bom_audit.py                    # 브리지에서 회로도 넷리스트를 읽고 jlcsearch로 재고 확인
  python3 scripts/bom_audit.py --pcb              # PCB 부품 면도 읽어 한 면 조립(Economic) 가능 여부까지
  python3 scripts/bom_audit.py --netlist x.json   # 저장된 넷리스트로 (easyeda_to_spice.py --save-netlist)
  python3 scripts/bom_audit.py --offline          # 인터넷 조회 없이 회로도 속성(JLCPCB Part Class)만으로
  python3 scripts/bom_audit.py --json

검사:
  - LCSC 번호(Supplier Part) 없음: API로 놓거나 고친 뒤 속성이 사라진 경우가 많다(api-pitfalls.md)
  - C99… 같은 사용자·커뮤니티 부품 번호: LCSC 재고가 아니다. 손납땜 모듈이면 "모듈, 직접 구매"로 적는다
  - 재고 0 / 조회 실패
  - 분류: Basic / Preferred / Extended. Extended 종류 수 × 로딩비(기본 $3, --fee)로 예상 비용
  - (--pcb) SMD 부품이 양면에 있으면 한 면만 조립하는 Economic 조립이 안 된다
종료 코드: 확인할 문제가 있으면 1. 금액·분류는 바뀌므로 주문 화면에서 다시 확인한다.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://jlcsearch.tscircuit.com/api/search"
CUSTOM = re.compile(r"^C99\d{6,}$")  # EasyEDA 사용자·커뮤니티 부품 번호 (LCSC 판매 품목이 아님)

PCB_JS = """
const out = {};
for (const c of await eda.pcb_PrimitiveComponent.getAll()) {
  const pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId()) || [];
  out[c.getState_Designator()] = { layer: c.getState_Layer(), smd: pins.some(p => p.getState_Layer() !== 12) };
}
return out;
"""


def tier_from_class(s):
    s = (s or "").lower()
    if "basic" in s:
        return "Basic"
    if "prefer" in s:
        return "Preferred"
    if "extend" in s:
        return "Extended"
    return ""


def bom_lines(netlist):
    """넷리스트 → C 번호별 묶음."""
    lines = {}
    for comp in (netlist.get("components") or {}).values():
        p = comp.get("props") or {}
        des = p.get("Designator")
        if not des or str(p.get("Add into BOM", "yes")).lower() == "no":
            continue
        lcsc = (p.get("Supplier Part") or p.get("LCSC Part") or "").strip()
        key = lcsc or f"(없음) {p.get('Manufacturer Part') or p.get('Name') or des}"
        ln = lines.setdefault(key, {"lcsc": lcsc, "designators": [], "mfr_part": p.get("Manufacturer Part") or "",
                                    "class": tier_from_class(p.get("JLCPCB Part Class")),
                                    "footprint": p.get("Supplier Footprint") or ""})
        ln["designators"].append(des)
    for ln in lines.values():
        ln["designators"].sort(key=lambda d: (re.sub(r"\d+", "", d), int(re.sub(r"\D", "", d) or 0)))
        ln["qty"] = len(ln["designators"])
    return list(lines.values())


def lookup(lcsc, timeout=15):
    """jlcsearch에서 C 번호 하나를 찾는다. 실패하면 None."""
    url = f"{API}?{urllib.parse.urlencode({'q': lcsc, 'limit': 5})}"
    req = urllib.request.Request(url, headers={"User-Agent": "easyeda-circuit-workflow"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.load(r)
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    for c in data.get("components", []) if isinstance(data, dict) else data:
        if f"C{c.get('lcsc')}" == lcsc or str(c.get("lcsc")) == lcsc:
            return {"stock": c.get("stock") or 0, "price": c.get("price"),
                    "tier": "Basic" if c.get("is_basic") else "Preferred" if c.get("is_preferred") else "Extended"}
    return {"stock": 0, "price": None, "tier": "", "not_found": True}


def audit(lines, live=None, sides=None, fee=3.0):
    """live: {C번호: lookup 결과}, sides: {Designator: {layer, smd}}. 반환: (줄 목록, 요약, 문제 목록)."""
    problems = []
    for ln in lines:
        info = (live or {}).get(ln["lcsc"])
        ln["tier"] = (info or {}).get("tier") or ln["class"]
        ln["stock"] = (info or {}).get("stock") if info else None
        ln["price"] = (info or {}).get("price") if info else None
        tag = f"{ln['lcsc'] or '-'} {','.join(ln['designators'])}"
        if not ln["lcsc"]:
            ln["note"] = "LCSC 번호 없음"
            problems.append(f"{tag}: LCSC 번호(Supplier Part)가 없다")
        elif CUSTOM.match(ln["lcsc"]):
            ln["note"] = "사용자 부품 번호: 모듈·직접 구매인지 확인"
            problems.append(f"{tag}: LCSC 판매 품목이 아닌 번호. 손납땜 모듈이면 '모듈, 직접 구매'로 적는다")
        elif live is not None and info is None:
            ln["note"] = "조회 실패"
        elif info and info.get("not_found"):
            ln["note"] = "jlcsearch에 없음"
            problems.append(f"{tag}: jlcsearch에서 찾지 못함 (단종·번호 오타 확인)")
        elif info and not info["stock"]:
            ln["note"] = "재고 0"
            problems.append(f"{tag}: 재고 0")
        if ln["lcsc"] and not CUSTOM.match(ln["lcsc"]) and not ln["tier"]:
            ln["note"] = (ln.get("note") or "") + " 분류 모름"
    real = [ln for ln in lines if ln["lcsc"] and not CUSTOM.match(ln["lcsc"])]
    ext = [ln for ln in real if ln["tier"] == "Extended"]
    summ = {"lines": len(lines), "parts": sum(ln["qty"] for ln in lines),
            "basic": sum(1 for ln in real if ln["tier"] == "Basic"),
            "preferred": sum(1 for ln in real if ln["tier"] == "Preferred"),
            "extended": len(ext), "loading_fee_usd": round(len(ext) * fee, 2)}
    if sides is not None:
        top = sorted(d for d, s in sides.items() if s.get("smd") and s.get("layer") == 1)
        bot = sorted(d for d, s in sides.items() if s.get("smd") and s.get("layer") == 2)
        summ["smd_top"], summ["smd_bottom"] = top, bot
        summ["single_side"] = not (top and bot)
        if top and bot:
            problems.append(f"SMD 부품이 양면에 있다 (윗면 {len(top)}, 아랫면 {', '.join(bot)}): 한 면 조립(Economic) 불가")
    return lines, summ, problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--netlist", help="JLCEDA 넷리스트 JSON 파일")
    ap.add_argument("--page", help="회로도 시트 번호(1부터) 또는 이름 (회로도가 여럿일 때)")
    ap.add_argument("--pcb", nargs="?", const="", default=None,
                    help="PCB에서 부품 면을 읽는다 (브리지). 값으로 PCB 번호·이름을 줄 수 있다")
    ap.add_argument("--offline", action="store_true", help="jlcsearch 조회를 하지 않는다")
    ap.add_argument("--fee", type=float, default=3.0, help="Extended 부품 종류당 로딩비 USD (기본 3)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.netlist:
        netlist = json.load(open(a.netlist))
    else:
        from eda_exec import execute, open_sch_js
        r = execute(open_sch_js(a.page) + 'return await eda.sch_Netlist.getNetlist("JLCEDA");')
        if not r.get("success") or not r.get("result"):
            sys.exit(f"넷리스트를 읽지 못했습니다: {str(r)[:300]}")
        netlist = json.loads(r["result"])
    sides = None
    if a.pcb is not None:
        from eda_exec import execute, open_pcb_js
        r = execute(open_pcb_js(a.pcb or None) + PCB_JS)
        if not r.get("success"):
            sys.exit(f"PCB 부품을 읽지 못했습니다: {str(r)[:300]}")
        sides = r["result"]
    lines = bom_lines(netlist)
    live = None
    if not a.offline:
        live = {ln["lcsc"]: lookup(ln["lcsc"]) for ln in lines if ln["lcsc"] and not CUSTOM.match(ln["lcsc"])}
        if live and all(v is None for v in live.values()):
            print("jlcsearch에 접속하지 못해 회로도 속성의 분류만 씁니다. 재고는 JLCPCB에서 직접 확인하세요.", file=sys.stderr)
    lines, summ, problems = audit(lines, live, sides, a.fee)
    if a.json:
        print(json.dumps({"lines": lines, "summary": summ, "problems": problems}, ensure_ascii=False, indent=2))
    else:
        print(f"{'LCSC':<12} {'수량':>3} {'분류':<9} {'재고':>8} {'단가$':>7}  {'품번':<22} 부품 / 메모")
        for ln in sorted(lines, key=lambda x: x["designators"][0]):
            price = f"{ln['price']:.4f}" if isinstance(ln.get("price"), (int, float)) else "-"
            stock = ln["stock"] if ln.get("stock") is not None else "-"
            print(f"{ln['lcsc'] or '-':<12} {ln['qty']:>3} {ln['tier'] or '-':<9} {stock!s:>8} {price:>7}  "
                  f"{ln['mfr_part'][:22]:<22} {','.join(ln['designators'])} {ln.get('note') or ''}")
        print(f"\n{summ['lines']}종 {summ['parts']}개: Basic {summ['basic']}, Preferred {summ['preferred']}, "
              f"Extended {summ['extended']} → 예상 로딩비 ${summ['loading_fee_usd']}")
        if "single_side" in summ:
            print("한 면 조립(Economic):", "가능" if summ["single_side"] else "불가 (SMD가 양면)")
        for p in problems:
            print("  -", p)
    raise SystemExit(1 if problems else 0)


if __name__ == "__main__":
    main()
