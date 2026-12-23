# Part selection

Rules set by the user. Part data changes, so **search each time**; do not download and keep a large part DB.

## Rules

Electrical fit comes first; stock, tier and price only rank parts that already fit. A cheap Basic part that is under-rated is not a candidate.

**Fit gate (a part that fails any of these is dropped):**
1. **Function, pins and package**: it does what the circuit needs, and its pinout and package match the footprint (or the footprint can follow).
2. **Ratings with derating** (section below): voltage, current, power and temperature at the operating point stay within the derating limits.
3. **Lifecycle and supply, checked before the part goes into the schematic** (section "Lifecycle and supply" below). Do not use parts marked NRND (not recommended for new designs), end of life, "last time buy" or obsolete in a new design. For main ICs, prefer a part whose footprint and pinout other vendors also make (common regulators, MOSFETs, op-amps in standard pinouts), and say in the report which parts have a single source.
4. **Footprint and assembly**: a correct footprint exists (check pad size and pin 1 against the datasheet), and JLCPCB can place it, unless it is hand-soldered on purpose.

**Ranking (among parts that passed the gate):**
5. Prefer **parts JLCPCB has in stock**. With 0 stock, an assembly order is blocked or the part becomes a consigned part.
6. Choose in the order **Basic → Preferred Extended → Extended**.
7. Choose **the lower total cost**: unit price at the order quantity (price breaks), plus the loading fee for Extended parts, plus any minimum order quantity you must buy. Compare totals for the whole order, not the 1-piece price.

**After choosing:**
8. **Put the chosen part's LCSC number (C number) in the schematic part properties.** After placing or editing a part, read back that the property is still there (`api-pitfalls.md`).
9. Hand-soldered modules (MCU dev boards, charger/power modules, sensor breakouts, etc.) are exempt from the ranking rules; write "module, bought separately" in the report.
10. In the report, for every part chosen among several candidates (ICs, regulators, connectors, anything not a plain R/C), list the dropped candidates with the reason (which gate step failed, out of stock, Extended) and the total-cost comparison when cost decided it.

Basis: in JLCPCB assembly, Basic parts are preloaded on the machines and cost nothing extra. Extended parts need an operator to load a feeder, so a **$3 loading fee per part type** applies. Preferred Extended has the loading fee waived in Economic assembly. Amounts change, so recheck on the order page.

## Lifecycle and supply

Stock at JLCPCB says nothing about lifecycle: a part can show thousands in stock after its last order date has passed. A part recommended without this check can force a redesign, so do it **while choosing, before proposing the part or drawing the schematic**, and again for any part suggested in a plan or a comparison.

For every IC, module, sensor, transistor, connector and other special part (plain R, C, L, ferrite beads, pin headers, jumpers and test points are exempt):
1. **Status at the source**: open the manufacturer's product page, and search for `<part number> PCN`, `EOL`, `last time buy`, `discontinued`. A distributor's product page (its "product status" field) is a second source. A datasheet without a notice is not proof that the part is active.
2. **Supply**: stock for this order plus spares, at more than one distributor when possible. Name what else fits the footprint: a pin-compatible second source, or "none".
3. **Write it down** in `review/lifecycle.json`, one entry per LCSC number or manufacturer part number:
   ```json
   {"C12345": {"status": "active", "source": "https://…product page or PCN", "checked": "2026-01-31", "second_source": "none"}}
   ```
   `status`: `active`, `nrnd`, `eol`, `obsolete` or `unknown`. Unknown is not a pass: tell the user that it could not be confirmed.
4. **If the best part is ending**: say so in the same message that recommends it, with the last order and last shipment dates, and show the best active alternative next to it. Using it anyway is the user's decision (for example a one-off board with enough stock); then record `"accepted": "<reason>"` and tell the user how many to buy now, spares included.

`bom_audit.py --lifecycle review/lifecycle.json --boards <N>` reports missing, ending and old entries (over 180 days) and stock too low for the order. Run it before the schematic review and again before ordering.

## Search procedure

```bash
python3 scripts/jlc_part_lookup.py "10k 0402"                 # keyword
python3 scripts/jlc_part_lookup.py --category resistors --package 0402 --resistance 10k
```

1. The script fetches candidates from the public jlcsearch API (no install, no key) and sorts them `stock>0 → Basic → Preferred → price`. This sort does **not** check fit: apply the fit gate (rules 1–4) to the list before taking the top entry.
2. Find the part in the EasyEDA library by the chosen C number: `eda.lib_Device.getByLcscIds(["C25744"])`.
3. After placing, read back that the C number is still in the properties (`Supplier Part`, etc.).
4. If jlcsearch is unreachable, check stock, category, and price directly on the JLCPCB part page. **jlcsearch can also be wrong without failing**: it may return stock as null, or miss a part (or a whole variant family) entirely. Confirm every part that decides the design (main ICs, anything where stock or Basic status changes the choice) on the JLCPCB part page before reporting it.
5. When the schematic is done, audit everything at once with `python3 scripts/bom_audit.py --pcb --lifecycle review/lifecycle.json --boards <N>`: lifecycle and supply, missing C numbers, user part numbers (C99…, modules), 0 stock, Basic/Preferred/Extended counts and expected loading fees, whether SMDs are on both sides.

## Default choice conventions

- Passive size: 0402/0603 for machine assembly, 0805 or larger for hand soldering. Using one size within a board makes it easier to pick Basic parts.
- Capacitor voltage rating at least 2× the applied voltage (ceramics lose capacitance with DC bias); use X5R/X7R. Avoid Y5V.
- For regulators and charger ICs, use the datasheet's recommended circuit and part values as is; if you change them, write down why.
- **Match channel counts between chained parts.** When a source drives a driver (shift register bits → driver array channels, expander port → buffer), prefer parts whose widths match (e.g. 8 bits ↔ 8 channels) so one block ends at a chip boundary. Mismatched widths (e.g. 8 ↔ 7) split a block across chips and cause long, crossing traces. If the matching part is not Basic, compare the loading fee against the simpler layout and report the trade-off.
- For connectors, look first at standard items whose mates (cables, mating connectors) are easy to get (JST PH/XH, 2.54 mm headers, 16-pin USB-C for power).

## Derating

Run a part below its rating so it lasts and survives tolerances and surges. Default limits (fraction of the datasheet rating at the operating temperature). They are conservative starting points taken from NASA PD-ED-1201 and common practice; if the user or the product has its own rule, that wins.

| Part / quantity | Use at most |
|---|---|
| Capacitor applied voltage (ceramic, electrolytic) | 60% (ceramics also lose capacitance with DC bias, so 2× rating is the usual choice) |
| Resistor power | 60% |
| Semiconductor power (transistor, diode, regulator, driver) | 50% |
| Semiconductor voltage (MOSFET VDS, diode VR, TVS standoff vs. rail) | 75% |
| Current through connectors, fuses, inductors, regulators | 80% (inductor: also peak current ≤ Isat with 30–40% margin) |

Check with `python3 scripts/design_calc.py derate --kind <kind> --actual <value> --rated <value>`. Write the parts that exceed a limit, and why it is acceptable, in the report.

## Notes

- Use values you can buy: E24 first for resistors, E12 for capacitors. Common R and C values are mostly in the JLC Basic list, so following the rules above usually takes care of this.
- Only when using JLC assembly: parts on one side (Economic assembly allows only one side). Fiducials: 1 mm diameter exposed copper, 2 mm mask opening, 3 of them, at least 3.35 mm from the edge. Before ordering, check once with JLCDFM or EasyEDA DFM.
- **Double-sided / Standard assembly**: if there are SMDs on both sides, or parts Economic cannot do (large BGAs, some connectors), it becomes Standard assembly. Then the board needs **edge rails** (usually 5 mm top and bottom, for the panel process) and fiducials on the rails. It costs more, so first see whether single-side placement works (the single-side assembly check in `bom_audit.py`). Check JLCPCB's guide for current conditions.

## Sources

- JLCPCB PCBA FAQ (Basic/Extended/Preferred): https://jlcpcb.com/help/article/pcb-assembly-faqs
- JLCPCB edge rails and fiducials: https://jlcpcb.com/help/article/how-to-add-edge-rails-fiducials-for-pcb-assembly-order
- NASA PD-ED-1201 (EEE parts derating, referenced through NASA EEE-INST-002)
- jlcsearch API: https://docs.tscircuit.com/web-apis/jlcsearch-api
