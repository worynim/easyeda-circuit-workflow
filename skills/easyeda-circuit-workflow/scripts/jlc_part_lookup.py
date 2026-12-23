#!/usr/bin/env python3
"""Search JLCPCB parts on demand and show them in part-selection rule order (references/part-selection.md).

Rule: in stock → Basic → Preferred Extended → Extended; cheaper when otherwise equal.
Data: public jlcsearch API (tscircuit, no install, no key). https://docs.tscircuit.com/web-apis/jlcsearch-api

Usage:
  python3 scripts/jlc_part_lookup.py "10k 0402"
  python3 scripts/jlc_part_lookup.py "AMS1117-3.3" --limit 20
  python3 scripts/jlc_part_lookup.py --category resistors --package 0402 --resistance 10k
  python3 scripts/jlc_part_lookup.py "100nF 0402" --json      # machine-readable output

Example categories: resistors, capacitors, leds, diodes, voltage_regulators, microcontrollers.
If the API is unreachable, check the JLCPCB part page directly.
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
        sys.exit(f"Could not reach jlcsearch ({e}). Check the JLCPCB part page directly.")


def components_of(data):
    """Extract the part list from a response. /api/search gives {components:[...]}, category lists give {<category>:[...]}."""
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
    """Selection rule order: in stock → Basic → Preferred → price."""
    stock = c.get("stock") or 0
    price = c.get("price")
    return (stock <= 0, {"Basic": 0, "Preferred": 1, "Extended": 2}[tier(c)],
            price if isinstance(price, (int, float)) else float("inf"))


def lcsc_id(c):
    v = c.get("lcsc")
    return f"C{v}" if isinstance(v, int) or (isinstance(v, str) and v.isdigit()) else str(v)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query", nargs="?", help="search term (part number, value, package, etc.)")
    ap.add_argument("--category", help="use the category list API (e.g. resistors)")
    ap.add_argument("--package", help="package (e.g. 0402)")
    ap.add_argument("--resistance", help="value for the resistors category (e.g. 10k)")
    ap.add_argument("--capacitance", help="value for the capacitors category (e.g. 100nF)")
    ap.add_argument("--limit", type=int, default=30, help="number of candidates to fetch (default 30)")
    ap.add_argument("--show", type=int, default=10, help="number of rows to show (default 10)")
    ap.add_argument("--in-stock", action="store_true", help="hide parts with no stock")
    ap.add_argument("--json", action="store_true", help="output as JSON")
    a = ap.parse_args()
    if not a.query and not a.category:
        ap.error("either a search term or --category is required")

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
        print("No candidates. Change the search term or look on the JLCPCB part page.")
        return
    print(f"{'#':>2}  {'LCSC':<10} {'Tier':<9} {'Stock':>9} {'Price($)':>8}  {'Package':<10} {'MfrPart':<22} Description")
    for i, r in enumerate(rows, 1):
        price = f"{r['price']:.4f}" if isinstance(r["price"], (int, float)) else "-"
        print(f"{i:>2}  {r['lcsc']:<10} {r['tier']:<9} {r['stock'] or 0:>9} {price:>8}  "
              f"{(r['package'] or '-'):<10} {(r['mfr'] or '-')[:22]:<22} {r['description']}")
    print("\nSorted: in stock → Basic → Preferred → price. Check from the description that specs (voltage, tolerance, power) match.\n"
          "Stock is not lifecycle: before proposing an IC, sensor, module or connector, check the manufacturer page and PCN/EOL notices.")


if __name__ == "__main__":
    main()
