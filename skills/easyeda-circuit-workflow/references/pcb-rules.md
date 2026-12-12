# PCB placement, routing, and silkscreen rules

Base rules and industry conventions for any board. Sources are semiconductor-vendor app notes, EDA and PCB-fab guides, and university lectures (not the original standards). Fabrication numbers are for JLCPCB 2-layer and may change, so recheck at [capabilities](https://jlcpcb.com/capabilities/pcb-capabilities) before ordering.

For **boards with 4+ layers, high-speed signals (USB High-speed, Ethernet, fast clocks, etc.), and differential pairs**, also follow `high-speed-rules.md` (M, H, DP rules). On high-speed nets, that document takes precedence.

**The most important principle: routing quality is mostly decided by placement.** If routes tangle or cut the GND plane, revisit part positions before fixing traces.

## Common mistakes and the rules that address them

| Mistake | Rule |
|---|---|
| Trace width unified to one value with no basis | Trace-width procedure, W3 |
| A ×2 margin applied again to a current that is already the worst case (sum of all load peaks), making traces excessively wide | W3: ×1 for worst case |
| Thinking about routing only after placement is finished. As a result traces tangle and cut the opposite-side GND | P9, W21, P16-P21 |
| A bypass C hung as a branch behind the power pin (power trace → pin → C) | W24, P9 |
| Signals scattered over both sides, fragmenting the opposite-side GND plane | W16 |
| Routing a power trace far around the board edge and thinking it avoided cutting the GND plane | W16: keep it short; edge only when start and end are near the edge |
| Routing signals around the edge, adding length and vias | W23: shortest path is the default |
| Right-angle bends remain. Checking only segment angles misses the right angle formed by a 0° segment + a 90° segment | W1, check E |
| Attaching to an SMD pad directly at 45° | W12, W20 |
| Pulling out of through-hole pads along the axis too, making traces longer | W12, W20: through-hole is an exception |
| Vias inside or right next to a pad | W11 |
| Using the autorouter's result as is (small jogs, zigzags) | W15 |
| Designators overlapping outlines and pads, with random orientation and position | S1, S2, S2a |
| After moving a part to the other side, its text (+/−, name) stays on the original side | S4, S5 |
| The Designator of a part rotated 180° ends up upside down | Reset the text rotation to 0 after rotating |
| PCB net names come out like `$1N29` | Name nets in the schematic first |
| Judging "everything is connected" from screenshots only | Review method: judge with scripts and DRC |
| Treating the schematic as fixed and trying to untangle a driver bank only by rotating parts. Two facing ICs that both number pins counter-clockwise always meet in reverse order, and no rotation fixes that | P16-P21: plan the placement first, then change channel/bit assignment in the schematic to match |
| Splitting a repeated block over several board edges (top/bottom/side), so the signal flow loops and lines cross | P17: one row per stage, one flow direction |
| A driver with a different channel count from its source (8-bit shift register → 7-channel driver), so every block straddles two chips | P16: one block = one source chip + one driver chip |

## Placement rules

| # | Rule |
|---|---|
| P0 | **Placement order**: ① things whose position is mechanically fixed (connectors, buttons, displays, antennas, mounting holes) → ② key parts (MCU, power section) → ③ each part's supporting components (decoupling, pull-ups, crystal) → ④ the rest (LEDs, test points) → ⑤ **review a placement screenshot once before routing** |
| P1 | Match the flow direction to the schematic. Put input connectors on the board edge and loads on the opposite side |
| P2 | Align the pads of SMDs in the same chain on one axis so the main path runs in a straight line |
| P3 | **Split into zones**: power / digital / noise sources (switching supplies, motor/speaker drivers, clocks) / sensitive parts (analog inputs, ADC, microphones, sensors). Physically separate noise sources from sensitive parts, and do not let signals cross other zones (together with W19) |
| P4 | Designators upright, **in the same position on every part** (default: below-right, otherwise right). Not overlapping pads or the outline |
| P5 | Polarized parts must have their polarity mark visible on the silk |
| P6 | Keep the board small with rounded corners (R ≈ 1 mm). No large empty areas |
| P7 | **No copper (including GND plane) or parts under and in front of a wireless module's antenna.** Put the antenna toward the board edge, sticking out past the board if possible. Follow the keep-out drawing in the module datasheet |
| P8 | 0 DRC violations. Record the reason for any intended exception |
| P9 | **Decide part positions while thinking about routing.** Before finalizing placement, sketch the paths of the main nets (power, traces that could cut the GND plane), and if they tangle, fix the placement first. Put bypass/bulk caps between the side power comes in from and the part's power pin, so "power trace → C → power pin" is short (W24) |
| P10 | **Place major parts (MCU, display, large modules) on the board's reference axes.** Do not let small parts (switches, connectors) push major parts to one side. A balanced layout comes before awkwardly rotating a large module to shrink the board |
| P11 | Keep the whole body of hand-soldered modules inside the board outline. Parts people look at or touch, such as displays, LEDs, and buttons, face outward |
| P12 | On a 2-layer board, placing parts on both sides (e.g. a large module on the bottom) makes the board smaller. Weigh it together with the assembly method (low-cost SMT that only does one side, hand-soldering order) and W16's choice of signal side |
| P13 | Put crystals/oscillators right next to the MCU pins with short traces and GND plane underneath. Do not run other signals nearby. Surround the crystal and load caps with GND and tie it to the GND below with vias (ST AN2867) |
| P14 | Put ESD/TVS protection **right next to the connector**. If placed next to the IC it protects, the surge travels through the board first |
| P15 | Mounting holes (3.2 mm diameter for M3) get a keepout of at least 1 mm for copper and parts around them. Also consider the screw head size |

### Placement-first co-design (repeated channels: drivers, LEDs, relays, motor/servo outputs)

Routing is decided at placement, and placement is decided together with the schematic's channel assignment. Do not draw the whole schematic and then place; decide the physical order first and let the schematic follow it.

| # | Rule |
|---|---|
| P16 | **One block = one source + one driver + its outputs.** Choose parts so channel counts match (8-bit shift register ↔ 8-channel driver such as ULN2803 ↔ two 4-wire motors). A mismatch (8 bits → 7-channel ULN2003) makes every block straddle two chips, lengthens lines and makes them cross. If the part change affects cost or availability, propose it with the numbers |
| P17 | **Stack one row per stage, signal flowing one way.** Example: controller → shift-register row → driver row → connector row → board edge. Identical blocks get the same pitch and the same rotation in one row. Put same-type connectors on one edge, rotated so same-function pins (e.g. all 5V pins) form one straight line; the power trace then becomes one straight strip. Put external inputs (DC jack, USB) on one edge with the power section next to them |
| P18 | **Line up facing pins.** Place the facing chips so each output pin has the same x (or y) as the input it drives; the target is short straight lines. Daisy chains (QH'→SER) follow the row direction, with chain input/output headers at the two ends of the row |
| P19 | **Fix reversed order in the schematic, not with rotation.** When two facing ICs both number pins counter-clockwise, outputs and inputs meet in reverse order; rotating does not change that. Swap the channel assignment (net labels) on one side instead. Things that can change without changing function: driver channel assignment, shift-register bit order, MCU GPIO choice, connector numbering, which of identical parts serves which channel |
| P20 | **Report firmware-visible effects and ask.** A reassignment can reverse a motor's coil order (direction), bit order, or GPIO numbers. Write the effect in the report (e.g. "IN1 drives coil D: motor direction reversed, handle in code") and get the user's OK before changing the schematic. Propose the schematic relabel before proposing vias or crossed traces |
| P21 | **Measure before routing.** Run `scripts/pcb_ratsnest.py` (schematic nets matched by Unique ID): straight-line crossings of 2-pin signal nets, total length, axis-aligned count. Target 0 crossings for signal nets. When crossings remain, first check whether P19 removes them, then move parts. Put the before/after numbers in the placement report |

Do not: keep the schematic fixed and only rotate; scatter one block type over several edges; mix rotations among identical parts.

Example (8× 4-wire stepper board, 2 layers, 106.5 × 40.5 mm): top edge 8 XH connectors with 5V pins in one line, DC jack and MCU USB-C on the same edge; ULN2803 row (outputs up); 74HC595 row (outputs up, 2.3 mm straight lines to the driver inputs, chain running along the row); chain headers at both ends. Result 0 crossings and 458 mm straight-line length, versus 75-158 crossings and about 1000 mm for the earlier layout that kept the schematic fixed and spread blocks over three edges.

## Trace-width calculation

**IPC-2221**: I = k · ΔT^0.44 · A^0.725
- k = 0.048 (outer layer) / 0.024 (inner layer). A is cross-section (mil²), ΔT is the allowed temperature rise (°C).
- Width = A / (1.378 mil × oz).
- The newer IPC-2152 (real board tests) usually allows narrower widths. So use 2221 as the conservative default, and check with 2152 when space is short.

Minimum width for outer layer 1 oz, ΔT 10 °C: 0.5 A → 0.12 mm, 1 A → 0.30 mm, 2 A → 0.78 mm, 3 A → 1.37 mm, 5 A → 2.77 mm. Inner layers are about 2.5×.

**Design width = max(IPC width(expected current × margin), floor)**
- Margin: **×2 if the expected current is an average/typical value**, **×1 if it is already a worst case that sums the peaks** of all loads.
- Floor: 0.25 mm for signals, 0.4 mm for power/GND. At small currents the floor sets the width.
- If the width is wider than the pin pitch allows (about 1 mm free between 2.54 mm header pins), routing will have to detour, so recheck the basis.
- Shortcut formulas like "10 mil per 1 A" do not match the IPC-2221 calculation (0.30 mm for 1 A). Do not use them.

**Procedure**
1. Find the expected maximum current for each net. Use simulation values, part datasheets (maximum supply current, motor stall current, radio transmit peak), and connector ratings.
2. Compute the width.
   ```
   python3 scripts/trace_width.py <A> --kind signal|power [--margin 1] [--dt 20]
   ```
3. Put the per-net table (net / expected current / margin / IPC width / floor / applied width) in the report.
4. If power can pass to another board through a connector, add that current into the calculation.

## Routing rules

| # | Rule | Why |
|---|---|---|
| W1 | Bends are 45° or arcs. No 90° or acute angles. Check both that each segment is 0°/45°/90° (check A) and that **the bend where two segments meet is not 90° or less (check E)** | Acute angles become acid traps where etchant pools. It is also industry convention. Checking only segment angles lets a right angle of a 0° + 90° segment pass |
| W2 | Draw power, GND, and important nets first, short and straight. Keep the GND return of a power trace directly under (opposite side) or beside the power trace, so the power–GND loop is small | Reduces voltage drop and loop area (TI SZZA009) |
| W3 | Width is set by current (procedure above) | Heating and voltage drop |
| W4 | Clearance ≥ 0.2 mm (margin over JLC 2-layer minimum 0.1 mm) | Do not design at the fab minimum |
| W5 | Do not break the GND plane. Keep the return path directly under the signal. **Keep one GND and do not split it**: separate analog and digital by placement (P3), not by splitting GND. Tie an IC's AGND and DGND pins to the same GND. If there is a reason to split (large current passing a sensitive reference point), write the reason and the connection point in the report | Noise and loop inductance. A signal passing over a split GND loses its return path (ADI mixed-signal guide, Hubing) |
| W6 | Decoupling caps right next to the IC power pin (within a few mm), short to GND | Even a 10 mm trace reduces their effect at high frequency |
| W7 | Minimize vias. Use several vias on high-current paths | Current limit of one via (about 1 A for a 0.3 mm via) |
| W8 | Enter straight toward the pad center, with the track no wider than the pad | Prevents uneven soldering heat and tombstoning |
| W9 | Copper ≥ 0.3 mm from the board outline | Outline machining tolerance (JLC ±0.2 mm) |
| W10 | Silk ≥ 0.15 mm from pads, text height ≥ 1.0 mm | Minimum manufacturable size |
| W11 | **No vias in pads.** Via edge to pad edge ≥ 0.25 mm, with a solder mask dam between | Solder gets sucked into the via (solder wicking). Via-in-pad only with resin fill and plated cap (IPC-4761, extra cost) |
| W12 | From **SMD pads**, go **straight along the pad axis (0°/90°) for ≥ 1 mm** before the first bend. **Through-hole pads (round or square) are an exception**: they may exit at 45° directly from the pad center, and if that is shorter, use it. In every case, use no angle other than 0°/45°/90°. Add **teardrops** | The SMD Entry rule (Altium) keeps the SMD fillet from being lopsided. Through-hole rings solder evenly around the hole, so it does not apply |
| W13 | When passing another net between neighboring pins of the same part, check that **trace-to-pad clearance on each side is ≥ 0.3 mm**. If the clearance is there, prefer passing between pins on the same side over hopping to the other side with vias (W16). If not, avoid it | If narrow, solder bridges and rework are hard. If generous, the benefit of fewer vias and less opposite-side GND cutting is larger |
| W14 | No traces on the same side under parts whose body sits on the board (modules, tact switches) | They touch the module's bottom metal and solder |
| W15 | Do not use the autorouter's result as is. First decide a **route plan (per-net exit direction and corridor)** in a table, bundle traces going the same way side by side at equal spacing, and keep bends per trace at 2–3 or fewer. Check the planned bend points with the script for angle, clearance, outline, body keepouts, and via-to-pad clearance, then apply (`pcb_plan_route.py` → `pcb_route_apply.py`) | Autorouted results connect, but are untidy with small jogs and zigzags |
| W16 | 2-layer boards (4+ layers: `high-speed-rules.md` M2–M7): **gather signals on one side and keep the GND plane on the side with fewer signals as unbroken as possible.** That is the goal; fewer vias is the result. Signals usually go on **the side with more parts**. Between through-hole parts, pass between pins on the same side to reduce layer changes (W13). Cross-overs hop briefly with vias (about 5 mm or less). **Power traces also must not cut across the GND plane**: for each net, sketch the path on both sides and put it on the side/path that cuts the GND plane less, while keeping it short. Use edge corridors only when start and end are near the edge. Routing a center-to-center trace out to the edge and back is worse. +/− traces overlapping on top and bottom is only a result, not a goal. Report **opposite-side copper length** | If GND directly opposite a signal is broken, the return current detours and the loop grows (Espressif, Altium, MIT 2-layer guides) |
| W17 | Signals do not graze past pads; they branch into the pad (T-branch). Exception: **a power bus may place decoupling caps on the bus axis and pass straight through the C pad centers** (it enters and leaves along the pad axis, so it meets W20) | Easier soldering and rework. Passing through on a power bus reduces branches and vias and makes the W24 order natural |
| W18 | **Make return paths with GND stitching vias**: ① a GND via within 2 mm of every via where a signal or power trace changes layers ② about every 4 mm along long traces (4 mm or longer) ③ an approximately 4 mm grid in empty areas. Avoid silk, pads, and under module bodies | When a signal changes layers, its return current must also change layers nearby for the loop to stay small |
| W19 | **Separate noisy traces from sensitive ones.** Between switching nodes, PWM, motor/speaker outputs, clocks and analog/ADC/microphone/sensor traces, leave at least 3× the trace width (3W) or put GND between. Do not run them side by side for long. Do not route noisy traces along the board edge | Coupling (crosstalk). The 3W rule from the MIT PCB lecture. Edge traces radiate more (TI SZZA009) |
| W20 | **Do not enter SMD square pads at 45°.** Enter straight along the pad axis, then bend. **Through-hole pads are an exception regardless of shape** (including square through-hole pads such as header pin 1) | On SMDs the fillet becomes lopsided. `pcb_route_check.py` check F checks SMDs only |
| W21 | **Decide routing topology at the placement stage**: for each net, look at the pin order and pick corridors that do not cross each other, then move small parts or change MCU pin assignment if needed. When changing pins, check strapping/boot pins, pins with on-board LEDs, and ADC/PWM capability in the datasheet; confirm schematic → ERC → PCB apply → 0 net differences; and report the firmware pin changes | With a topologically blocked placement, any routing cuts the other side |
| W22 | No vias either under the body of a module that sits flat on the board | They may touch pads or copper on the module's underside |
| W23 | **The shortest possible path is the default for signal traces.** Use detours only for reasons such as clearance, GND plane protection (W16), or noise separation (W19), and write the reason in the report. Consider **short inner corridors first (under module/socket parts, between pins per W13)**, and edge detours after that. Compute and compare **total trace length, signal via count, and opposite-side copper length** among candidates. Merge same-net exits from one pad into one | Less length and fewer vias reduce noise, resistance, and manufacturing defect risk alike |
| W24 | **Put bypass/bulk caps in the middle of the power path**: enter through the C in the order power trace → C pad → part power pin. This order is set **by placement** more than routing (P9). Do not route the power trace to the power pin first and hang the C behind it as a branch (power trace → power pin → C) | The C supplies transient current and filters noise right before the power pin |
| W25 | For switching regulators, make **the high-current loop (hot loop) input C – switch – diode/high side – input C as small as possible**. Follow the datasheet layout example as is, and keep the feedback trace away from the inductor and switching node | The switching node is the largest noise source (TI SLVA959) |
| W26 | Route USB D+/D− **paired side by side at equal length** (differential pair) and short, without crossing vias or gaps in the GND plane. Full-speed (12 Mbps) is forgiving, but keep it as a habit. High-speed (480 Mbps) and above and other differential interfaces: `high-speed-rules.md` DP1–DP9 | Differential signal quality. From high-speed (480 Mbps), 90 Ω impedance control is needed |
| W27 | Use thermal relief on GND pads that will be hand-soldered, and solid connections on high-current pads | Soldering heat spread vs current path |
| W28 | **Leave no floating copper.** After rebuilding fills (pours), delete pieces (islands) that touch no pad, via, or trace, and either connect pieces touching at only one point at two or more points by adding vias, or delete them. Also delete narrow, long copper slivers. Turn off the pour's keep-islands option. `pcb_route_check.py` check K | Floating or single-point copper does not act as GND and picks up noise like an antenna (TI SZZA009) |

## Silkscreen rules

| # | Rule |
|---|---|
| S1 | Silk does not overlap pads or vias (≥ 0.15 mm) and stays inside the board outline. If it overlaps, it is clipped in fabrication and becomes invisible |
| S2 | Designator height 1 mm. Module names and the board name 1.5–2 mm if there is room. Reading direction **all unified at 0°** (90° only when unavoidable, and then all reading the same way). Position follows the same rule for every part (below-right first, otherwise right → below → above → left). For a vertically stacked group of small parts, align names in one line on the same side. Text inside footprints also follows the same direction |
| S2a | **Designators do not overlap part-outline silk or bodies**; place them outside the outline. The overlap check includes not only pads and vias but **every part's outline silk and other text** |
| S2b | **Pin names** in silk on headers and connectors (Adafruit style). Board name and version in one place |
| S3 | **Write on every module what it is** (part number or function: "USB-C charging", "MCU", module product name) |
| S4 | **Write + / − next to the pins of power and battery connectors.** Mark the ON side and slide direction (arrow) on power switches. An arrow indicates direction, so 90° is fine. **After changing a part's side or orientation**, recheck that the pad closest to each +/− text is on the right net |
| S5 | **Text goes on the silk layer of the side the part is mounted on**: Designator, module name, connector name and polarity, switch marks, all of them. Before reporting, confirm in a table that part side and text side match. EasyEDA mirrors bottom silk text by itself, so keep the mirror argument of `pcb_PrimitiveString.create` **false** (true flips it twice). In a top-view snapshot, bottom text appearing mirrored is correct |
| S6 | Tidy the silkscreen last, after routing is finished. Place while checking overlaps with the script, and confirm by eye with per-layer snapshots (top 1,3,11,12 / bottom 2,4,11,12) |
| S7 | Also check whether silk included in a footprint (module name, etc.) **overlaps other parts' pads**. If it does, edit the footprint (move or delete the text) and move it to board text. Editing a project footprint takes effect in the PCB immediately (do not use Design → Update Project Library; it is the shared-library update dialog) |
| S8 | Polarized parts (diodes, LEDs, electrolytic caps) and IC pin 1 must show a mark (band, dot, triangle) on the silk, in a position not hidden by the part body |

Research material: `references/pcb-artwork-research.md` (app notes, open-source hardware boards, silk conventions, teardrops).

## Review method

- Split the method by what is being looked at. Look at **appearance** (silk overlaps, tidiness of traces, bend shapes) by zooming into per-layer snapshots. Do not judge **facts** (connections, open nets, clearance, via count, trace count) from screenshots; use text summaries and scripts. Images alone almost never find open connections (LLM routing experiment: text 0.82, image 0.03).
- After routing, make a PASS/FAIL table with `scripts/pcb_route_check.py`: traces and vias per net, traces not at 0/45/90° (A), trace pieces with floating ends (B), straight runs split into segments (C), floating vias (D), bends of 90° or less and acute T-branches (E, W1), off-axis entry into SMD square pads (F, W20), insufficient straight SMD exit (G, W12), copper clearance (H, W4), via-to-pad clearance (I, W11), outline margin (J, W9), floating copper (K, W28), per-layer opposite-side copper length (W16). It accounts for pad rotation. Judge open nets from the violation list of `pcb_drc.py`. Report "everything is connected" from these two results, not from a judgment.
- When taking over a PCB the user edited by hand, first dump and record the current state (part positions, traces, vias), and compare with the previous version to learn what was changed and why. Do not touch placement or routing outside the scope.

## Notes

- Place parts of the same type in the same orientation (easier assembly and inspection).
- Put series resistors and filters (USB 22–33 Ω, UART TX series R) close to the pin of the chip that drives the signal.
- Test points on every power rail, where a probe can reach (exposed pad ≥ 1 mm diameter). Put a GND measurement point next to signal test points (`design-checklist.md` D10).
- For parts with an exposed pad (EP) and for regulators and drivers that get hot, put thermal vias in the EP as the datasheet recommends and connect a wide GND copper area (`design-checklist.md` D14).
- Minimum spacing between parts (courtyard) is about 0.25 mm (IPC-7351 B level). Leave more room for a soldering iron around hand-soldered parts.
- Before releasing fabrication files, look in the EasyEDA 3D view at part heights, right-angle connector orientation, and whether the side cables/USB plug into is blocked, and put a screenshot in the review.
- Do not use EasyEDA's built-in autorouting API (`pcb_Document.autoRouting`) or Freerouting as the default procedure. Use planned routing (W15).
- **Opening solder mask on high-current traces**: when the width cannot grow further, you can open the mask (same shape on the top/bottom Solder Mask layers) and add solder to increase the cross-section. The added solder thickness is not uniform, so it is hard to include in the calculation. First consider widening the trace, running the same trace on both sides tied with several vias, or 2 oz copper; use mask opening only as extra margin.
- **Solder paste on exposed pads (EP)**: pasting a large EP solid makes the part float or solder overflow. Split it into several windows as the datasheet recommends and apply only about 50–80% of the area (windowpane pattern). EasyEDA footprints usually handle this, but check the Paste layer when outsourcing assembly.
- **Solid fill is the default.** Use hatched fill only for boards that bend (flex) or for a specific reason. For ordinary boards JLCPCB also recommends solid.

## Sources

- JLCPCB component placement guide: https://jlcpcb.com/blog/pcb-component-placement-guide-2026
- JLCPCB routing rules: https://jlcpcb.com/blog/pcb-routing-rules-best-practices
- JLCPCB board outline design: https://jlcpcb.com/blog/pcb-board-outline
- JLCPCB avoiding damaged traces and pads: https://jlcpcb.com/blog/how-to-avoid-damaged-traces-and-pads
- Via-in-pad and solder wicking (JLCPCB): https://jlcpcb.com/blog/via-in-pad-in-pcb
- Solder escape/wick (Eurocircuits): https://www.eurocircuits.com/pcb-assembly-guidelines-solder-escape-wick/
- MIT PCB lecture 4 (3W, thermal relief): https://pcb.mit.edu/archive/IAP2024/lectures/lecture_04
- Espressif PCB layout (2-layer, antenna keep-out): https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c3/pcb-layout-design.html
- TI SLVA959 switching power layout: https://www.ti.com/document-viewer/lit/html/SLVA959B/GUID-6DD955E8-D335-46E1-8D60-031CDD9B0408
- IPC-2221 vs IPC-2152 (Altium): https://resources.altium.com/p/ipc-2221-vs-2152-truth-about-pcb-trace-current-ratings
- PCB trace width calculator (DigiKey): https://www.digikey.com/en/resources/conversion-calculators/conversion-calculator-pcb-trace-width
- 90°/45° bends (Altium): https://resources.altium.com/p/pcb-routing-angle-myths-45-degree-angle-versus-90-degree-angle
- Chamfering (Cadence): https://resources.pcb.cadence.com/home/everything-you-ever-wanted-to-know-about-chamfering-in-pcb-design-3
- TI SZZA009 PCB design for EMI reduction: https://ti.com/lit/pdf/SZZA009
- ADI mixed-signal PCB guide: https://www.analog.com/en/resources/analog-dialogue/articles/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html
- ST AN2867 oscillator design guide: https://www.st.com/resource/en/application_note/an2867-oscillator-design-guide-for-stm32-microcontrollers-stmicroelectronics.pdf
- AltiumLive footprint mistakes: https://resources.altium.com/p/diabolical-footprint-mistakes-and-how-avoid-them-altiumlive-2022
- LLM routing experiment (KiCad forum): https://forum.kicad.info/t/two-months-of-testing-llms-on-pcb-autorouting-what-worked-what-didnt-and-whats-left-to-try-open-archive/72250
