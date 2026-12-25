# Schematic layout rules

Layout rules for any circuit. They come from feedback repeated in schematic reviews and from reference schematic conventions (Raspberry Pi Pico 2 W, Altium, TU Delft, and MIT guides).
**A layout a person can read at a glance comes first.** Items marked "(guideline)" are only defaults; judge the situation and break them when it makes sense. Do not turn every small thing into a rule. What is not a rule goes under "Notes".

Coordinate units (EasyEDA Pro): 1 schematic unit = 10 mil, y is + upward. The A4 sheet bbox is 0–1170 × 0–825, and the title block is roughly x 458–1160, y 15–191. For other sheet sizes, measure the frame and title block first with `getPrimitivesBBox`.

## Common mistakes

| Mistake | Cause | Rule |
|---|---|---|
| Parts sit far apart and the circuit spreads wide (several times the area and wire length of a human drawing) | Generous gaps between blocks and between parts | L2, L7 |
| The circuit overlaps the title block or frame | Placed without checking sheet coordinates | L6 |
| A GND wire loops around the circuit | Power branches joined with wires | L9: use flags instead |
| Series parts always stacked vertically | Generalizing "series = vertical" | L2: direction is whichever reads best |
| A horizontal resistor makes the wire bend twice | Rotated without considering the connection direction | L4 (bends ≤ 1) |
| In one chain, R is horizontal and the LED vertical | Mixed directions | L2: one direction within a chain |
| Neighboring GND flags differ in height by one step | Each block placed separately | L5 |
| A net name label lands on top of a part body | Giving a wire a net name auto-places the label | Move the label after naming (L10) |
| Designator/Value far from the part and in random positions | Left at default positions | L10 |
| Pin numbers written from memory are wrong | Skipped checking the datasheet | L14 |
| The schematic's intent (which C goes next to which pin, which trace carries high current) is lost at the PCB stage | Schematic and PCB worked on separately | L16 |
| Differential pair net names are inconsistent, so the PCB does not group them as a pair | No naming rule | L17 |

## Rules

| # | Rule | Threshold | Auto check |
|---|---|---|---|
| L1 | (guideline) Flow is usually top→bottom, left→right. Power at top, GND at bottom. Whatever is easier to understand wins | warning only | – |
| L2 | (guideline) Keep series parts close, and choose the direction (horizontal/vertical) that reads best. E.g. a power→load chain vertical, an input→output signal path horizontal. **Series parts within one chain share one direction** | pin-to-pin wire ≤ 10 (5 recommended) | – |
| L3 | Connectors and power input are separate blocks. Connect blocks with net flags or net labels, not long wires | 0 wires between blocks | – |
| L4 | Bends per wire group ≤ 1, segment length ≤ 100 | | O |
| L5 | Align the heights of nearby same-net power/GND flags | violation if height differs by 1–30 within 150 horizontally | O |
| L6 | Circuit bbox has inner margin ≥ 50 from the frame and gap ≥ 30 from the title block | | O |
| L7 | Density: part bbox area / part count ≤ 6000 (flags excluded). A small circuit a person drew neatly is about 5000 | | O |
| L8 | Coordinates on a 5-unit grid | | O |
| L9 | Junctions (T-branches) only when truly needed. Use flags for power branches. 4-way junctions are forbidden | | O (4-way junctions only) |
| L10 | Designator/Value **in the same position on every part**, **to the right or below-right** of the part (default), within 1 grid. Not overlapping other symbols or wires | distance from part bbox ≤ 10 | O (position only; check overlap by eye) |
| L11 | Right after drawing, zoom into a screenshot and check by eye | | – |
| R3 | Power flags sit above the pin pointing up (rot 0); GND sits below the pin pointing down | | O |
| R9 | Give important nets short uppercase names (3V3, LED_A). Without a name, the PCB shows auto names like `$1N29` | 0 auto names on main nets | – |
| R10 | Power net and flag names **include the voltage**: `3V3`, `5V`, `VBAT` (short like `3V3` rather than `+3V3`, one style per project). Do not use just `VCC` or `VDD`. Use a role name only when the circuit's voltage is not fixed, and add the range as a comment | | – |
| L12 | **Wires do not pass over part symbols.** Wires only horizontal and vertical | 0 intersections of wire segments with part bboxes | O |
| L13 | Mark intentionally unused pins with **No-Connect (X)**. This separates intended ERC warnings from mistakes | | – |
| L14 | **Do not write pin numbers or names from memory.** Check them against the library symbol or datasheet (for modules, the pinout table). If the part is not in the library, stop and ask the user | | – |
| L15 | Wire cleanup: merge segments joined in a straight line into one, and delete short wires with floating ends | 0 joined segments on the same straight line, 0 wires whose end touches nothing | O |
| L16 | **Put placement notes on the schematic**: briefly write the intent the artwork must respect. E.g. "this C right next to U? power pin", "keep this node small", "keep this block away from the noise source", "this trace max 1 A". At the PCB stage, use these notes directly as the placement and trace-width checklist | 1 note per net where current or proximity matters | – |
| L17 | **Pair differential nets by name**: `<name>_P` / `<name>_N` (for USB, `USB_DP`/`USB_DN` or `D+`/`D−`). On high-speed nets (`high-speed-rules.md` H1), add the target impedance and length-mismatch limit as a placement note (L16) ("90 Ω differential, mismatch ≤ 1.27 mm"). Register them as differential pairs in the PCB; `pcb_hs_check.py --auto-pairs` finds pairs by these names | 1 name pair per pair | – |

## Reference conventions

- Group by functional block: IC + decoupling C + crystal + pull-ups. Only signals leave the block.
- Put decoupling caps right next to the power pin of the IC they serve, vertical between the rail and GND.
- Keep conventional orientation for op-amps and transistors (input left, output right). R/C/L/LED may be rotated freely.
- Split large ICs into functional units (U4A/U4B…).
- Add short comments to important design choices: LED current, divider ratio, pull-up value, why a reverse-voltage protection was chosen (`design-checklist.md` D7, D8).
- Fill in the title block (board name, version, date).
- Draw connectors with both pin numbers and signal names visible, in the same pin order as the real connector. That lets you check it mates with the board on the other end of the cable.
- **Try one sheet first.** For a small or medium circuit, use one larger sheet (A3) rather than several pages; a person reads one sheet faster. Split sheets by function (power / MCU / I/O, same net names across sheets) only when one A3 sheet becomes unreadable.
- **Draw repeated channels the way they will be placed.** When channels repeat (source IC → driver → connector), draw them as identical strips in signal-flow order, with interchangeable pins assigned in physical pin order (`pcb-rules.md` W21), so the schematic does not cross either and matches the PCB.
- Put mounting holes, test points, and fiducials in the schematic as symbols too, so they carry over to the PCB.

## Notes (not quite rules)

- Basis for placement notes (L16): ADI *Passing EMI Compliance Testing the First Time, Part 3* — mark on the schematic the circuits to keep close and the nodes to keep small.

- Designator is a type letter + number (R, C, U, J, D, Q, SW, M). Do not reuse deleted numbers. EasyEDA's auto numbering usually keeps this.
- Use one value notation (4.7k or 4K7). Mark + on polarized caps. Do not convey information by color alone.
- Show function names on IC and module pins. If the symbol only has numbers, supplement with net labels.
- Split schematic checks by what is being looked at. Check **appearance** (text overlap, tidiness, orientation) with zoomed screenshots, and **facts** (connections, net count, bend count) with `sch_layout_check.py` and the netlist. Before writing "no overlaps", read every piece of text one by one.

## Drawing order

1. Split the circuit into functional blocks.
2. Place each block so its flow reads naturally. Part spacing 5–10.
3. Lay blocks out left→right, 50–100 apart. Connect with flags or labels.
4. Align the heights of nearby power/GND flags.
5. Move the whole bbox into the empty area above/left of the title block.
6. Name the main nets and fix the positions of auto-placed labels.
7. Make Designator/Value uniformly right (below).
8. ERC → `sch_layout_check.py` → zoomed screenshot check.
9. Go through `design-checklist.md` (D1–D16 + meaning review).
10. Check that every placement note (L16) is in place.
