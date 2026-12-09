#!/usr/bin/env python3
"""JLCPCB 부품을 그때그때 검색해서 부품 선정 규칙 순서로 보여 준다 (references/part-selection.md).

규칙: 재고 있음 → Basic → Preferred Extended → Extended, 같은 조건이면 싼 것.
데이터: jlcsearch 공개 API (tscircuit, 설치·키 없음). https://docs.tscircuit.com/web-apis/jlcsearch-api

사용법:
  python3 scripts/jlc_part_lookup.py "10k 0402"
  python3 scripts/jlc_part_lookup.py "AMS1117-3.3" --limit 20
  python3 scripts/jlc_part_lookup.py --category resistors --package 0402 --resistance 10k
  python3 scripts/jlc_part_lookup.py "100nF 0402" --json      # 기계가 읽을 출력

카테고리 예: resistors, capacitors, leds, diodes, voltage_regulators, microcontrollers.
API에 접속할 수 없으면 JLCPCB 부품 페이지에서 직접 확인한다.
"""
import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://jlcsearch.tscircuit.com"


def fetch(path, params):
    url = f"{BASE}{path}?{urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, '')})}"
    req = urllib.request.Request(url, headers={"User-Agent": "easyeda-circuit-workflow"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.load(r)
    except (urllib.error.URLError, TimeoutError) as e:
        sys.exit(f"jlcsearch에 접속하지 못했습니다 ({e}). JLCPCB 부품 페이지에서 직접 확인하세요.")


def components_of(data):
    """응답에서 부품 목록을 꺼낸다. /api/search는 {components:[...]}, 카테고리 목록은 {<카테고리>:[...]}."""
    if isinstance(data, list):
        return data
    if "components" in data:
        return data["components"]
    return next((v for v in data.values() if isinstance(v, list)), [])


def tier(c):
    if c.get("is_basic"):
        return "Basic"
    if c.get("is_preferred"):
        return "Preferred"
    return "Extended"


def rank_key(c):
    """선정 규칙 순서: 재고 있음 → Basic → Preferred → 가격."""
    stock = c.get("stock") or 0
    price = c.get("price")
    return (stock <= 0, {"Basic": 0, "Preferred": 1, "Extended": 2}[tier(c)],
            price if isinstance(price, (int, float)) else float("inf"))


def lcsc_id(c):
    v = c.get("lcsc")
    return f"C{v}" if isinstance(v, int) or (isinstance(v, str) and v.isdigit()) else str(v)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query", nargs="?", help="검색어 (품번, 값, 패키지 등)")
    ap.add_argument("--category", help="카테고리 목록 API 사용 (예: resistors)")
    ap.add_argument("--package", help="패키지 (예: 0402)")
    ap.add_argument("--resistance", help="resistors 카테고리용 값 (예: 10k)")
    ap.add_argument("--capacitance", help="capacitors 카테고리용 값 (예: 100nF)")
    ap.add_argument("--limit", type=int, default=30, help="가져올 후보 수 (기본 30)")
    ap.add_argument("--show", type=int, default=10, help="보여 줄 줄 수 (기본 10)")
    ap.add_argument("--in-stock", action="store_true", help="재고 없는 부품은 숨긴다")
    ap.add_argument("--json", action="store_true", help="JSON으로 출력")
    a = ap.parse_args()
    if not a.query and not a.category:
        ap.error("검색어나 --category 중 하나는 필요합니다")

    if a.category:
        data = fetch(f"/{a.category}/list.json", {"search": a.query, "package": a.package,
                                                    "resistance": a.resistance, "capacitance": a.capacitance})
    else:
        q = " ".join(x for x in (a.query, a.package) if x)
        data = fetch("/api/search", {"q": q, "limit": a.limit})

    parts = components_of(data)
    if a.in_stock:
        parts = [c for c in parts if (c.get("stock") or 0) > 0]
    parts.sort(key=rank_key)
    rows = [{"lcsc": lcsc_id(c), "tier": tier(c), "stock": c.get("stock"), "price": c.get("price"),
             "package": c.get("package"), "mfr": c.get("mfr"),
             "description": (c.get("description") or "")[:70]} for c in parts[:a.show]]

    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return
    if not rows:
        print("후보가 없습니다. 검색어를 바꾸거나 JLCPCB 부품 페이지에서 찾으세요.")
        return
    print(f"{'#':>2}  {'LCSC':<10} {'분류':<9} {'재고':>9} {'단가($)':>8}  {'패키지':<10} {'품번':<22} 설명")
    for i, r in enumerate(rows, 1):
        price = f"{r['price']:.4f}" if isinstance(r["price"], (int, float)) else "-"
        print(f"{i:>2}  {r['lcsc']:<10} {r['tier']:<9} {r['stock'] or 0:>9} {price:>8}  "
              f"{(r['package'] or '-'):<10} {(r['mfr'] or '-')[:22]:<22} {r['description']}")
    print("\n정렬: 재고 있음 → Basic → Preferred → 가격. 스펙(전압·허용오차·전력)이 같은지는 설명을 보고 확인한다.")


if __name__ == "__main__":
    main()
