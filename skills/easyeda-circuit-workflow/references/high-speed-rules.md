# 4-layer stackup, high-speed signal, and differential-pair rules

Base rules and industry conventions for any board. They add to the placement, routing, and silkscreen rules in `pcb-rules.md`. Where the two differ, this document takes precedence, for high-speed nets only. Sources are semiconductor-vendor layout guides (TI SPRAAR7, etc.), ADI and Altium material, and PCB-fab guides. Numbers are typical values. **If the chip datasheet or the chip vendor's layout guide gives a value, use that value.**

**The most important principle: a high-speed signal is a pair made of the trace and the reference plane (return path) under it.** Do not look at the trace alone; also check that the plane directly under the trace is unbroken, and that when changing layers the return current has a way to cross over too.

## Common mistakes and the rules that address them

| Mistake | Rule |
|---|---|
| Assuming a signal is not high-speed because the clock frequency is low. In reality the edge (rise time) is fast, so long traces cause reflection and radiation | H1 |
| On a 4-layer board, drawing traces on the GND plane (layer 2) with a 2-layer mindset and cutting the plane | M3 |
| A high-speed trace passes over a power plane split or a GND gap | H2 |
| A high-speed net changes layers through a via with no GND via nearby | H3 |
| Using 2-layer trace widths as is on a 4-layer board, so the impedance is wrong | M4, H5 |
| Drawing a differential pair as separate traces so spacing is uneven, and cramming length matching into one big serpentine at one end | DP2, DP3 |
| Putting vias, parts, or test points on only one side of a differential pair | DP5, DP7, H8 |
| Overbuilding the board by thinking even USB Full-speed needs impedance control | DP9 |

## 1. Deciding whether it is high-speed

| # | Rule |
|---|---|
| H1 | **Decide high-speed by the edge, not the clock.** Bandwidth ≈ 0.35 / rise time. On FR-4, signal speed is about 15 cm/ns (about 6.7 ps/mm; slightly faster on outer layers). If trace length (mm) is roughly **25 × rise time (ns)** or more, treat it as a transmission line: impedance control, termination, reference plane continuity (Bogatin/Olney rule of thumb). Find the rise time in the datasheet (or IBIS model). Modern MCU GPIO edges are a few ns, so GPIO traces over tens of mm may qualify. Record the result in the 0.3 requirements table as a **list of high-speed nets** (net, interface, target impedance, length-mismatch limit) |

**Typical values by interface** (TI SPRAAR7 Appendix A, JLCPCB Ethernet guide, Altium USB 2.0 article. Chip guide values take precedence)

| Interface | Impedance | Intra-pair mismatch | Vias per trace | Notes |
|---|---|---|---|---|
| USB 2.0 Full-speed (12 Mbps) | no control needed | pair them as a habit | – | Rise 4–20 ns. Drawing them short and paired on 2 layers is enough (DP9) |
| USB 2.0 High-speed (480 Mbps) | 90 Ω differential ±10% | ≤ 1.27 mm (50 mil) | ≤ 4 | Rise about 500 ps. Pair to other signals ≥ 0.76 mm, to clocks ≥ 1.27 mm |
| USB 3.x SuperSpeed | 90 Ω differential | ≤ 0.127 mm (5 mil) | ≤ 2 | AC-coupling C on the TX pair, close to the connector |
| PCIe | 85 or 100 Ω differential (per generation/chip guide) | ≤ 0.127 mm | 0–2 | Pair-to-pair mismatch within spec |
| HDMI TMDS | 100 Ω differential ±10% | ≤ 0.127 mm | 0–2 | Also check lane-to-lane mismatch in the spec |
| MIPI CSI/DSI, LVDS | 100 Ω differential (±15%) | ≤ 0.127 mm | ≤ 2 | Lane-to-lane mismatch is given in time (ps) |
| Ethernet 10/100 MDI | 100 Ω differential ±10% | ≤ 1.27 mm | few | PHY → transformer 50 mm or less, pair to pair ≥ 0.76 mm |
| Ethernet 1000BASE-T MDI | 100 Ω differential ±10% | ≤ 0.5 mm (20 mil) | few | Pair-to-pair mismatch is often compensated by the PHY (datasheet) |
| Single-ended (SPI, SDIO, RMII, clocks) | usually 50 Ω | intra-bus mismatch per timing budget | few | Series termination (H6) |

## 2. Layer count and stackup (M)

| # | Rule |
|---|---|
| M1 | **Criteria for choosing 4 layers**: start with 4 layers if any of the following applies. ① An interface needing impedance control (USB HS and above, Ethernet, HDMI, MIPI, memory buses) ② Several single-ended signals that are high-speed per H1 ③ Fine-pitch BGA/QFN that cannot escape on 2 layers ④ A board where radio transmission or EMC testing matters ⑤ So much routing that the GND plane cannot be protected on 2 layers (following W16, traces keep cutting the opposite-side GND). A 4-layer board radiates about 20 dB less than a 2-layer board of the same circuit (All About Circuits). Write this judgment and the reason in the requirements table |
| M2 | **Default 4-layer build**: L1 signal + parts / **L2 GND plane (unbroken)** / L3 power fill + slow signals / L4 signal + GND fill. Put high-speed traces **on L1, using L2 GND as the reference plane**. If there are few power rails and they can be handled with wide traces and fills on L1/L4, **make L3 GND too** (SIG/GND/GND/SIG). With this build the reference plane is GND whichever layer you change to, so it is the easiest to handle (Altium, ADI). If high-speed traces must go on L4, make L3 GND |
| M3 | **Put no traces on GND plane layers (L2, and L3 when used as GND).** Do not split the plane (`pcb-rules.md` W5). When splitting the power layer (L3) per rail, do not let high-speed traces on L4 pass over the split line. Let only slow signals (UART, I2C, buttons) cross split lines (Altium) |
| M4 | **Choose the fab's stackup first, then calculate trace width with that stackup.** Even on the same 4 layers, if the dielectric (prepreg) thickness between L1 and L2 differs (e.g. on JLCPCB 1.6 mm 4-layer, 7628 is about 0.21 mm and 3313 about 0.1 mm, values at time of writing), the width for the same impedance differs by about 2×. The thinner one gives narrower traces and less crosstalk. Get width and spacing from the fab's impedance calculator (JLCPCB Impedance Calculator, etc.), **write the stackup name, per-layer widths, and pair spacing in the report, and select impedance control when ordering.** Do not reuse widths from 2-layer boards |
| M5 | **Tie outer-layer GND fills densely to L2 GND with vias** (`pcb-rules.md` W35). Keep fill and copper distribution similar on top and bottom to prevent warping. If EMC matters, put a row of GND vias (via fence) along the board edge |
| M6 | **Connect decoupling caps pad → short trace → via straight to the plane.** The C's power pad goes to the L3 power plane and the GND pad to L2 GND, each with at least one via. Several caps do not share one via. On 4 layers too, keep the C next to the power pin (W6) |
| M7 | On 4 layers, do not use `pcb-rules.md` W16 (choosing the signal side on 2 layers). Instead follow M2–M3 and check from **inner-layer copper length** in the `pcb_route_check.py` summary that there are no traces on GND layers |

## 3. Reference plane and return path (H)

| # | Rule | Why |
|---|---|---|
| H2 | **High-speed traces run only over a reference plane that is unbroken from start to end.** Do not cross gaps, split lines, or slots in the plane. Stay at least 1.5× the trace width from the edge of a void in the plane, and about 2.3 mm (90 mil) or more from the plane edge (board edge) (TI SPRAAR7 3.2). Do not cross places where via antipads run together and form a long slot in the plane, such as a connector pin row. Do not enlarge antipads so much that no plane remains between pins | Return current flows in the plane directly under the trace. When it meets a gap it detours, the loop grows, and radiation and crosstalk result |
| H3 | **Put a GND via next to every high-speed via that changes layers.** Within 2 mm by default, at most 5 mm (200 mil), closer is better. For a differential pair, symmetrically on both sides of the pair (TI SPRAAR7 2.4). Avoid layer changes where the reference plane switches from GND to the power plane. If unavoidable, put a stitching C of 1 µF or less near the transition, but first look at changing the routing to avoid it | The return current must change layers at the same spot |
| H4 | **Minimize the via count** on high-speed signals, and when changing layers, move between layers whose reference plane is the same GND (M2's SIG/GND/GND/SIG helps) | Every via disturbs the impedance |
| H5 | **Impedance-controlled traces have constant width.** Use the calculator's width all the way, and narrow only briefly in the pad escape section (within 6.35 mm of the package, TI). If a neighboring GND fill was included in the calculation (coplanar), keep that spacing; if not, keep it at least 3× the trace width away (5× recommended) (JLCPCB Ethernet guide) | Where width or spacing changes, a reflection occurs |
| H6 | **Put a series termination R within 5 mm of the driver pin on fast single-ended signals (clocks, SPI/SDIO, memory)** (Olney). Value = trace impedance − driver output resistance (usually 22–33 Ω). If the value is uncertain, leave a 0 Ω position (`design-checklist.md` D10). Terminate buses with several receivers per their spec (both-end termination, etc.) | Reduces ringing from reflections and EMI |
| H7 | **Crosstalk**: ordinary nets use 3W (W19). Do not run high-speed nets parallel to other signals for more than 12.7 mm (500 mil) (Olney); keep spacing generous and the reference plane close (thin dielectric, M4). On 6+ layers, route two adjacent signal layers with no GND between them in perpendicular directions (TI) | Coupling falls off with the square of distance, and is smaller the closer the reference plane |
| H8 | **No stubs on high-speed nets**: no T-branches, test points, or branches to unused pads (TI table: stubs 0, test points 0). If the net must pass several parts, daisy-chain directly through the pads. The part of a through via left below the layer where the signal exits is also a stub: for several Gbps and above, keep it 0.38 mm (15 mil) or less (a layer pair that uses the whole via, like L1↔L4, or backdrilling). At USB 2.0 / 100M Ethernet levels, via stubs are not a problem | Reflections come back from the end of a stub |
| H9 | Clock traces are as short as possible, on L1 over the GND plane, with no layer changes. Keep them away from the board edge, connectors, and differential pairs (≥ 1.27 mm) (TI, All About Circuits) | A clock is a periodic signal, so it radiates the most |

## 4. Differential pairs (DP)

| # | Rule | Why |
|---|---|---|
| DP1 | **Naming and registration**: name schematic nets as pairs `<name>_P` / `<name>_N` (for USB, `USB_DP`/`USB_DN` or `D+`/`D−`) (`schematic-rules.md` L17). In the PCB, register them as EasyEDA differential pairs (Design → Differential Pair Manager or `pcb_Drc.createDifferentialPair(name, P, N)`). The check script reads this registration | Tools and checks must know the pair to route and measure it as a pair |
| DP2 | **Route as a pair from start to end**: same layer, constant spacing (calculator value), bending together, left-right symmetric. Only the package/connector escape sections may separate, and they rejoin within 6.35 mm (TI 3.3). Do not pass other traces, vias, or parts between the pair | Where coupling breaks, that section turns into common mode and becomes vulnerable to radiation and noise |
| DP3 | **Intra-pair mismatch within the interface limit** (table above). Add matching as small bumps **close to where the mismatch arises** (usually at each bend), not crammed into a big serpentine at one end. Keep bumps low and short (taller and longer bumps increase mode conversion). There is no need to aim for 0 (Altium). If the datasheet gives connector/package internal lengths, add them | Mismatch is a time difference (skew). If matched far away, the section in between runs misaligned |
| DP4 | **Match lengths between pairs only when the spec requires it** (HDMI/MIPI lanes, parallel buses). Do not do it when there is a single pair as in USB 2.0, or when the PHY compensates as in Ethernet | Unneeded serpentines only add area and coupling |
| DP5 | **Vias on P and N in equal numbers and symmetric positions**, close to the IC if possible (TI 3.9). Limits: USB 2.0 4 per trace, USB 3 / MIPI 2, PCIe / HDMI 0–2. GND vias on both sides of the pair vias (H3) | A via on only one side is itself skew and imbalance |
| DP6 | **Spacing** (after the escape section): to other pairs ≥ 0.76 mm (30 mil), to other signals ≥ 0.76 mm, to clocks/periodic signals ≥ 1.27 mm (50 mil) (TI). GND fill per H5 | Crosstalk |
| DP7 | **Place parts on the pair (series R, AC-coupling C, ESD, common-mode choke) as the same footprint side by side and symmetric**, with the traces passing straight over the pads (flow-through). Put the ESD device next to the connector (P14) with the pair passing over the device pads, without branches. For several Gbps and above, clear the reference plane under large pads per the chip guide (TI 3.10) | Part pads are a low-impedance discontinuity. Symmetry is needed to keep the pair balanced |
| DP8 | No test points on a pair (H8). If testing is needed, measure at the connector or at points the datasheet allows | Stubs |
| DP9 | **2-layer exception**: USB Full-speed (12 Mbps) can simply be drawn short and paired on 2 layers without impedance control (W26). If USB High-speed must be done on 2 layers, keep the pair very short, about 19 mm (0.75 in) or less, or keep the entire plane directly below as GND and use width/spacing calculated as coplanar (the fab calculator's 2-layer coplanar differential). Go to 4 layers if possible (Altium) | On 2 layers the reference plane is 1.6 mm below, making 90 Ω hard to hit |

## 5. Interface notes

- **USB**: series R (if any) and ESD follow the datasheet positions. ESD next to the connector. Route the pair straight in the order connector → ESD → (series R) → chip. A USB-C receptacle has two sets of D+/D− pins (A6/B6, A7/B7) so it works flipped, and they must be tied on the board. The leftover side of the tie becomes a stub, so tie them short right next to the connector pads, and if vias are used, tie P and N symmetrically.
- **Ethernet MDI**: PHY → transformer (magnetics) 50 mm or less. Clear copper under a discrete transformer on every layer (to about 0.5 mm outside the part); under other parts in the pair (chokes, AC-coupling C, ESD) on at least two layers, and keep chassis GND and board GND at least 0.5 mm apart on every layer. If there is an isolation test requirement, space them further. Bob Smith termination (75 Ω + C) and chassis connection (C + 1 MΩ or more) follow the chip/transformer reference circuit. ESD position also follows the PHY datasheet (JLCPCB Ethernet guide).
- **Switching nodes and motor traces** must not overlap high-speed traces on any layer above or below the high-speed signal layer (L1). With signals on L3 as in SIG/GND/SIG/PWR, switching nodes on L4 above it inject noise (Altium).
- **Fiber weave**: applies only at 10 Gbps class and above. Route pairs rotated 10–35° from the board axis or use a material with a tighter weave (TI 2.1). Ignore on ordinary boards.
- **Old MCU EMI countermeasure** (50–100 Ω series R and a small C on every output pin): not added by default on modern MCUs/modules. If a fast output that causes radiation problems runs a long trace, leave a 0 Ω position as in H6 and set the value after testing.

## 6. Checks (`scripts/pcb_hs_check.py`)

```bash
python3 scripts/pcb_hs_check.py --profile usb2                 # check registered differential pairs
python3 scripts/pcb_hs_check.py --auto-pairs --profile eth100 --nets RMII_REF_CLK --clock 'CLK'
```

| Check | Rule | Content |
|---|---|---|
| A | DP3 | Intra-pair mismatch > limit |
| B | DP5 | P/N via counts differ, vias per trace over the limit |
| C | DP2 | Non-parallel length > 12.7 mm (sum of escapes at both ends), pair spacing varies by more than 20% |
| D | H2 | Sections with no fill on the adjacent copper layer under the trace (out to 1.5W on each side of the trace). "Not evaluated" if unreadable because it is a plane layer |
| E | H3 | No GND via within 2 mm of a high-speed via |
| F | DP6 | Outside the escape section, less than 0.76 mm to another net or 1.27 mm to a clock |
| G | H8 | T-branches, TP pads, vias touching only one layer |
| H | H2 | Within 2.3 mm of the outline bbox |

**What the script cannot see** (write "not evaluated" in the report and have a person look): actual impedance (compare width/spacing to the calculator values using per-net widths from `pcb_route_check.py`), stackup choice (M4), via stub length (H8), pair part symmetry (DP7), lane-to-lane length matching (DP4), arc bends.

## 7. Include in the report

- Layer count and reason (M1), stackup name and layer build (L1–L4 roles)
- High-speed net table: net·pair / interface / target impedance / layer / width·spacing / length / mismatch / via count / check result
- `pcb_hs_check.py` HS-A–HS-H PASS/FAIL table and "not evaluated" items

## Sources

- TI SPRAAR7 High-Speed Interface Layout Guidelines (reference planes, stitching vias 200 mil, stubs, via count, pair spacing, Appendix A table): https://www.ti.com/lit/pdf/spraar7
- ADI *Passing EMI Compliance Testing the First Time, Part 4* (4-layer build): https://www.analog.com/en/resources/technical-articles/passing-emi-compliance-testing-first-time-part-4.html
- Altium, using power planes in a 4-layer stackup: https://resources.altium.com/p/right-way-use-power-planes-4-layer-pcb-stackup
- All About Circuits, 4-layer stackups: https://www.allaboutcircuits.com/technical-articles/common-layer-stack-ups-for-a-four-layer-board/
- JLCPCB impedance calculator user guide: https://jlcpcb.com/help/article/User-Guide-to-the-JLCPCB-Impedance-Calculator
- JLCPCB Ethernet routing guide: https://jlcpcb.com/blog/ethernet-pcb-routing-guidelines-mac-phy-rj45
- Altium, 2-layer USB 2.0 routing: https://resources.altium.com/p/routing-requirements-usb-20-2-layer-pcb
- Altium, differential pair length matching: https://resources.altium.com/p/differential-pair-length-matching-best-practices-signal-integrity
- Barry Olney, *High-speed Rules of Thumb* (I-Connect007): https://iconnect007.com/article/143099/beyond-design-highspeed-rules-of-thumb/143096/pcb
- Eric Bogatin, *Rules of Thumb* (University of Colorado): https://www.colorado.edu/faculty/bogatin/rules-thumb
- EasyEDA Pro API (`EPCB_LayerId`, `pcb_Layer`, `pcb_Drc`): https://prodocs.easyeda.com/en/api/reference/pro-api.html
