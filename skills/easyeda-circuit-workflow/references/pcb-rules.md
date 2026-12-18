# PCB placement, routing, and silkscreen rules

Base rules and industry conventions for any board. Sources are semiconductor-vendor app notes, EDA and PCB-fab guides, and university lectures (not the original standards). Fabrication numbers are for JLCPCB 2-layer and may change, so recheck at [capabilities](https://jlcpcb.com/capabilities/pcb-capabilities) before ordering.

For **boards with 4+ layers, high-speed signals (USB High-speed, Ethernet, fast clocks, etc.), and differential pairs**, also follow `high-speed-rules.md` (M, H, DP rules). On high-speed nets, that document takes precedence.

**The most important principle: routing quality is mostly decided by placement.** If routes tangle or cut the GND plane, revisit part positions before fixing traces.

## Common mistakes and the rules that address them

| Mistake | Rule |
|---|---|
| Trace width unified to one value with no basis | Trace-width procedure, W3 |
| A ×2 margin applied again to a current that is already the worst case (sum of all load peaks), making traces excessively wide | W3: ×1 for worst case |
| Thinking about routing only after placement is finished. As a result traces tangle and cut the opposite-side GND | P9, W21 |
| Repeated identical ICs (shift registers, driver arrays) scattered over several board edges or mixed rotations, so the ratsnest loops and crosses | P16, P17 |
| Treating the schematic as fixed and trying to untangle pin-order crossings only by rotating parts or adding vias | W21, P18 |
| A bypass C hung as a branch behind the power pin (power trace → pin → C) | W24, P9 |
| A decoupling/bulk C hung on a short side stub off the supply trace (supply → T → C, supply continues to the load without entering the C) | W24 |
| One long supply trace chained from load to load, so every load's current adds up on the shared segments | W32 |
| One cap per N loads in the schematic, but the supply routed as one continuous line past all loads with the caps hanging off it | W33 |
| Input-rail width computed from the charger current only, forgetting the system load that runs at the same time | Trace-width procedure step 1 |
| Signals scattered over both sides, fragmenting the opposite-side GND plane | W16 |
| Fixing "bottom = GND" in advance instead of choosing the side with fewer signals; splitting long buses over both layers | W16, W29 |
| Route plan and report without the W16 numbers, so a fragmented GND side goes unnoticed | W16 |
| Generalizing a layout trick from a repeated-block board (one supply bar across the chip row) to boards without that repetition | P16 |
| Antenna keepout that blocks only the pour, leaving traces and vias in front of the antenna (unless it is a stated, user-approved exception) | P7 |
| Routing a power trace far around the board edge and thinking it avoided cutting the GND plane | W16: keep it short; edge only when start and end are near the edge |
| Routing signals around the edge, adding length and vias | W23: shortest path is the default |
| Right-angle bends remain. Checking only segment angles misses the right angle formed by a 0° segment + a 90° segment | W1, check RC-E |
| Attaching to an SMD pad directly at 45° | W12, W20 |
| Pulling out of through-hole pads along the axis too, making traces longer | W12, W20: through-hole is an exception |
| Vias inside or right next to a pad | W11 |
| Using the autorouter's result as is (small jogs, zigzags) | W15 |
| Designators overlapping outlines and pads, with random orientation and position | S1, S2, S2a |
| After moving a part to the other side, its text (+/−, name) stays on the original side | S4, S5 |
| The Designator of a part rotated 180° ends up upside down | Reset the text rotation to 0 after rotating |
| PCB net names come out like `$1N29` | Name nets in the schematic first |
| Judging "everything is connected" from screenshots only | Review method: judge with scripts and DRC |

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
| P7 | **No copper (including GND plane) or parts under and in front of a wireless module's antenna.** Put the antenna toward the board edge, sticking out past the board if possible. Follow the keep-out drawing in the module datasheet. Make it a **full keepout on every copper layer** — pour, traces and vias (region rule types 5, 6, 7) — from the antenna end of the module to the board edge, regardless of how the module is mounted (W14). A pour-only keepout still lets traces in. **First check where the antenna really is on the module** (datasheet drawing or the part itself; on some modules it sits right beside signal pins) and draw the keepout over the antenna, not just "past the module end". If the module's own pins sit inside the antenna area so traces must pass through it, a pour-only (copper-fill) keepout with the fewest possible traces is an acceptable, deliberate exception: state it and get the user's OK |
| P8 | 0 DRC violations. Record the reason for any intended exception |
| P9 | **Decide part positions while thinking about routing.** Before finalizing placement, sketch the paths of the main nets (power, traces that could cut the GND plane), and if they tangle, fix the placement first. Put bypass/bulk caps between the side power comes in from and the part's power pin, so "power trace → C → power pin" is short (W24) |
| P10 | **Place major parts (MCU, display, large modules) on the board's reference axes.** Do not let small parts (switches, connectors) push major parts to one side. A balanced layout comes before awkwardly rotating a large module to shrink the board |
| P11 | Keep the whole body of hand-soldered modules inside the board outline. Parts people look at or touch, such as displays, LEDs, and buttons, face outward |
| P12 | On a 2-layer board, placing parts on both sides (e.g. a large module on the bottom) makes the board smaller. Weigh it together with the assembly method (low-cost SMT that only does one side, hand-soldering order) and W16's choice of signal side |
| P13 | Put crystals/oscillators right next to the MCU pins with short traces and GND plane underneath. Do not run other signals nearby. Surround the crystal and load caps with GND and tie it to the GND below with vias (ST AN2867) |
| P14 | Put ESD/TVS protection **right next to the connector**. If placed next to the IC it protects, the surge travels through the board first |
| P15 | Mounting holes (3.2 mm diameter for M3) get a keepout of at least 1 mm for copper and parts around them. Also consider the screw head size |
| P16 | **Lay out repeated channels as strips in signal-flow order.** When the same block repeats (source IC → driver → connector, e.g. one shift register + one driver array + its connectors), place each kind in **one row** — source row → driver row → connector row → board edge — with **equal pitch and identical rotation** within a row, so signals flow one way. Keep chain order along the row and put chain in/out headers at the row ends. Put same-type connectors on one edge, oriented so same-function pins (e.g. the common supply pin) line up and the supply can run as one straight strip. Do not scatter the blocks over several edges. **Only in this repeated layout** (the same IC chained in order, same rotation), a supply shared by the row can be one bar across the row with each block's decoupling C on it; compare it with per-chip connections. Do not carry it to boards without the repetition: there each chip gets its own short supply and decoupling path (W6, W24) |
| P17 | **Align facing pins.** Place a source IC and the IC it drives so each output pin sits at the same x (or y) as the input pin it feeds; the link becomes a short straight trace. Rotate/mirror the part or reassign equivalent pins (W21) until the pin rows face each other in order |
| P18 | **Count before routing.** Before the placement review, compute the number of ratsnest crossings between two-pin signal nets and the total straight-line length with `scripts/pcb_ratsnest.py` (`--prefix` to limit nets, `--max 0` fails on any crossing), and report them for each placement candidate. Target: 0 signal crossings in repeated-channel areas. If crossings remain, decide whether the cause is placement or pin assignment, and fix pin assignment first (W21) |
| P19 | **Small moves for corridors are allowed after placement.** If routing would otherwise cross to the GND-plane side, moving decoupling caps or headers 0.5–2 mm, or rotating a connector 180° so its pin order matches the pins it connects to (W21), often opens a same-side corridor. These change placement: show the user the move and the gain (W16 numbers) and get their OK |
| P20 | **Group each functional block, then place the block where its connections are shortest.** Keep all parts of one block (e.g. charger + LDO + switch + battery connector; amp + its connector) together so the wiring inside the block is short. Then put the whole block where its links to the rest of the circuit and to its own connectors/controls are shortest. Being next to the MCU pins is not required; it is only the result when that is where the links are shortest |
| P21 | **Place controls (switches, buttons) where they are easy to operate and wiring stays short.** They do not have to sit on the board edge; inside the board is fine if other parts do not block the finger or the case opening. Confirm the actuator direction from the datasheet |
| P22 | **Include mounting height in clearance checks.** A module soldered on pin headers stands 2–3 mm off the board (more with sockets). Add that stand-off when checking connector/plug clearance (e.g. a USB plug under a board overhang), part heights against the case, and 3D-view collisions |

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
1. Find the expected maximum current for each net. Use simulation values, part datasheets (maximum supply current, motor stall current, radio transmit peak), and connector ratings. **Add up everything that can run at the same time**: e.g. a USB/charger input rail carries the charge current **plus** the system load while the device runs during charging.
2. Compute the width.
   ```
   python3 scripts/trace_width.py <A> --kind signal|power [--margin 1] [--dt 20]
   python3 scripts/trace_width.py <A> --kind power --length-mm <L> --drop-pct 1 --rail 3.3 --vias   # power rails
   ```
   **Power rails also get a voltage-drop limit.** Heating sets a minimum, but on long runs the resistance often sets a wider one. Measure the path length from the source to the farthest load (W32) and pick an allowed drop: by default **1 % of the rail for supplies feeding ICs** (2 % for loads such as motors, LEDs and coils), and less for ADC references and sensor supplies, where the drop is an error. Tighter if the regulator's output tolerance plus the load's minimum supply voltage leave little room. Pass `--return-trace` when the return runs on a trace instead of a GND plane. The script takes the wider of the heating, drop and floor widths.
   **Vias on power paths**: `--vias` gives current and resistance per via from the barrel plating (assumed 0.3 mm hole, 18 µm plating, 1.6 mm board; change with `--via-hole-mm`, `--via-plating-um`, `--board-mm`) and how many to put in parallel at each layer change. Use at least 2 on power paths even when 1 is enough (W7).
3. Put the per-net table (net / expected current / margin / IPC width / floor / length / allowed drop / drop width / applied width / expected drop / vias per layer change) in the report.
4. If power can pass to another board through a connector, add that current into the calculation.
5. The calculated width is a **minimum**. If there is room, make power traces wider than the minimum; do not shrink a power trace to the floor just because the calculation allows it.

## Routing rules

| # | Rule | Why |
|---|---|---|
| W1 | Bends are 45° or arcs. No 90° or acute angles. Check both that each segment is 0°/45°/90° (check RC-A) and that **the bend where two segments meet is not 90° or less (check RC-E)** | Acute angles become acid traps where etchant pools. It is also industry convention. Checking only segment angles lets a right angle of a 0° + 90° segment pass |
| W2 | Draw power, GND, and important nets first, short and straight. Keep the GND return of a power trace directly under (opposite side) or beside the power trace, so the power–GND loop is small | Reduces voltage drop and loop area (TI SZZA009) |
| W3 | Width is set by current (procedure above) | Heating and voltage drop |
| W4 | Clearance ≥ 0.2 mm (margin over JLC 2-layer minimum 0.1 mm) | Do not design at the fab minimum |
| W5 | Do not break the GND plane. Keep the return path directly under the signal. **Keep one GND and do not split it**: separate analog and digital by placement (P3), not by splitting GND. Tie an IC's AGND and DGND pins to the same GND. If there is a reason to split (large current passing a sensitive reference point), write the reason and the connection point in the report | Noise and loop inductance. A signal passing over a split GND loses its return path (ADI mixed-signal guide, Hubing) |
| W6 | Decoupling caps right next to the IC power pin (within a few mm), short to GND | Even a 10 mm trace reduces their effect at high frequency |
| W7 | Minimize vias. Use several vias on high-current paths: at least 2, and as many as `trace_width.py --vias` gives | Current limit of one via (about 1.5 A for a 0.3 mm via with 18 µm plating at ΔT 10 °C; less with thinner plating) |
| W8 | Enter straight toward the pad center, with the track no wider than the pad | Prevents uneven soldering heat and tombstoning |
| W9 | Copper ≥ 0.3 mm from the board outline | Outline machining tolerance (JLC ±0.2 mm) |
| W10 | Silk ≥ 0.15 mm from pads, text height ≥ 1.0 mm | Minimum manufacturable size |
| W11 | **No vias in pads.** Via edge to pad edge ≥ 0.25 mm, with a solder mask dam between | Solder gets sucked into the via (solder wicking). Via-in-pad only with resin fill and plated cap (IPC-4761, extra cost) |
| W12 | From **SMD pads**, go **straight along the pad axis (0°/90°) for ≥ 1 mm** before the first bend. **Through-hole pads (round or square) are an exception**: they may exit at 45° directly from the pad center, and if that is shorter, use it. In every case, use no angle other than 0°/45°/90°. Add **teardrops** | The SMD Entry rule (Altium) keeps the SMD fillet from being lopsided. Through-hole rings solder evenly around the hole, so it does not apply |
| W13 | When passing another net between neighboring pins of the same part, check that **trace-to-pad clearance on each side is ≥ 0.3 mm**. If the clearance is there, prefer passing between pins on the same side over hopping to the other side with vias (W16). If not, avoid it | If narrow, solder bridges and rework are hard. If generous, the benefit of fewer vias and less opposite-side GND cutting is larger |
| W14 | No traces on the same side under parts whose body sits on the board (modules, tact switches). A module raised on pin headers (spacer height above the board) may have same-side traces under its body; decide from the mounting and say so in the report. The antenna end follows P7 in every case | They touch the module's bottom metal and solder |
| W15 | Do not use the autorouter's result as is. First decide a **route plan (per-net exit direction and corridor)** in a table, bundle traces going the same way side by side at equal spacing, and keep bends per trace at 2–3 or fewer. Check the planned bend points with the script for angle, clearance, outline, body keepouts, and via-to-pad clearance, then apply (`pcb_plan_route.py` → `pcb_route_apply.py`) | Autorouted results connect, but are untidy with small jogs and zigzags |
| W16 | 2-layer boards (4+ layers: `high-speed-rules.md` M2–M7): **gather signals on one side and keep the GND plane on the side with fewer signals as unbroken as possible.** That is the goal; fewer vias is the result. Signals usually go on **the side with more parts**. Between through-hole parts, pass between pins on the same side to reduce layer changes (W13). Cross-overs hop briefly with vias (about 5 mm or less). **Power traces also must not cut across the GND plane**: for each net, sketch the path on both sides and put it on the side/path that cuts the GND plane less, while keeping it short. Use edge corridors only when start and end are near the edge. Routing a center-to-center trace out to the edge and back is worse. +/− traces overlapping on top and bottom is only a result, not a goal. **Which side is the GND side is decided per board** (the side with fewer signals after planning), not fixed as bottom. **Required numbers**, in the route plan (for each candidate) and in the report: ① non-GND copper length on the GND side ② GND fill pieces per layer ③ signal via count (`pcb_route_check.py` summary, `pcb_route_compare.py`). The target is ① as small as possible and ② = 1 piece on the GND side | If GND directly opposite a signal is broken, the return current detours and the loop grows (Espressif, Altium, MIT 2-layer guides) |
| W17 | Signals do not graze past pads; they branch into the pad (T-branch). Exception: **a power bus may place decoupling caps on the bus axis and pass straight through the C pad centers** (it enters and leaves along the pad axis, so it meets W20) | Easier soldering and rework. Passing through on a power bus reduces branches and vias and makes the W24 order natural |
| W18 | **Make return paths with GND stitching vias**: ① a GND via within 2 mm of every via where a signal or power trace changes layers ② about every 4 mm along long traces (4 mm or longer) ③ an approximately 4 mm grid in empty areas. Avoid silk, pads, and under module bodies | When a signal changes layers, its return current must also change layers nearby for the loop to stay small |
| W19 | **Separate noisy traces from sensitive ones.** Between switching nodes, PWM, motor/speaker outputs, clocks and analog/ADC/microphone/sensor traces, leave at least 3× the trace width (3W) or put GND between. Do not run them side by side for long. Do not route noisy traces along the board edge | Coupling (crosstalk). The 3W rule from the MIT PCB lecture. Edge traces radiate more (TI SZZA009) |
| W20 | **Do not enter SMD square pads at 45°.** Enter straight along the pad axis, then bend. **Through-hole pads are an exception regardless of shape** (including square through-hole pads such as header pin 1) | On SMDs the fillet becomes lopsided. `pcb_route_check.py` check RC-F checks SMDs only |
| W21 | **Decide routing topology at the placement stage, and change the schematic to fit the placement.** For each net, look at the physical pin order and pick corridors that do not cross. **Pins that are functionally interchangeable** — channels of a driver array, outputs of a shift register (bit order), gates of a buffer, connector pins, MCU GPIOs — are reassigned in the schematic to match the physical pin order so connections do not cross; do not keep a fixed schematic and untangle with rotations or vias. When changing MCU pins, check strapping/boot pins, pins with on-board LEDs, and ADC/PWM capability in the datasheet. Confirm schematic → ERC → PCB apply → 0 net differences, and report every firmware consequence (pin numbers, bit order, motor/coil direction) for the user to confirm | With a topologically blocked placement, any routing cuts the other side; a pin swap often removes dozens of vias |
| W22 | No vias either under the body of a module that sits flat on the board | They may touch pads or copper on the module's underside |
| W23 | **The shortest possible path is the default for signal traces.** Use detours only for reasons such as clearance, GND plane protection (W16), or noise separation (W19), and write the reason in the report. Consider **short inner corridors first (under module/socket parts, between pins per W13)**, and edge detours after that. Compute and compare **total trace length, signal via count, and opposite-side copper length** among candidates. Merge same-net exits from one pad into one | Less length and fewer vias reduce noise, resistance, and manufacturing defect risk alike |
| W24 | **Put bypass/bulk caps in the middle of the power path**: enter through the C in the order power trace → C pad → part power pin. This order is set **by placement** more than routing (P9). Do not route the power trace to the power pin first and hang the C behind it as a branch (power trace → power pin → C). **A C on a side stub is also wrong** (supply → T-branch → C while the supply continues to the load): the supply must enter one C pad and leave from that same pad toward the load. This holds even for very short stubs and on buses and rings: the bus/ring itself runs over the C pads. Check every power-rail cap after routing: the shortest path from the source to the load must pass over the C pad; list cap, rail, "in-path / stub", stub length, C→pin path length | The C supplies transient current and filters noise right before the power pin |
| W25 | For switching regulators, make **the high-current loop (hot loop) input C – switch – diode/high side – input C as small as possible**. Follow the datasheet layout example as is, and keep the feedback trace away from the inductor and switching node. Place in this order: input C → switch/diode/inductor → output C. Keep the switching-node (SW) copper only as large as the current needs, and route no sensitive signal (feedback, analog, clock) under or next to it on any layer. Take the feedback divider's top from the output C (or the load point) as a separate Kelvin trace, and put the divider resistors next to the FB pin, away from SW | The switching node is the largest noise source (TI SLVA959, SLYT614) |
| W26 | Route USB D+/D− **paired side by side at equal length** (differential pair) and short, without crossing vias or gaps in the GND plane. Full-speed (12 Mbps) is forgiving, but keep it as a habit. High-speed (480 Mbps) and above and other differential interfaces: `high-speed-rules.md` DP1–DP9 | Differential signal quality. From high-speed (480 Mbps), 90 Ω impedance control is needed |
| W27 | Use thermal relief on GND pads that will be hand-soldered, and solid connections on high-current pads | Soldering heat spread vs current path |
| W28 | **Leave no floating copper.** After rebuilding fills (pours), delete pieces (islands) that touch no pad, via, or trace, and either connect pieces touching at only one point at two or more points by adding vias, or delete them. Also delete narrow, long copper slivers. Turn off the pour's keep-islands option. `pcb_route_check.py` check RC-K | Floating or single-point copper does not act as GND and picks up noise like an antenna (TI SZZA009) |
| W29 | **Long buses (several parallel signals between part rows) stay on one side.** Run them outside the part rows, along the board edge on the signal side, rather than splitting them over both layers. This is the W16 exception to W23's "shortest path": compare the edge corridor with the shorter two-layer route by the W16 numbers and pick the one with the smaller GND-side copper | A bus split over both layers cuts the GND side into strips |
| W30 | **High-current switch areas (MOSFET, fuse, input protection) use copper fills** (`pcb_PrimitiveFill`) on one side instead of traces and vias. Keep the fill short and wide, and size it by W3 | Lower resistance and inductance with no layer change |
| W31 | **Load outputs (coils, motors, LEDs, relays) are sized by load current (W3)**, so they are usually wider than the signal floor, and go to the connector with a single 45° diagonal where possible | Less voltage drop and fewer bends on the highest-current signal traces |
| W32 | **Distribute power in branches, not one long chain.** From the source (or its bulk C), run separate branches to load groups so each load's current flows on its own branch and currents do not add up on one shared segment. Use a bulk C pad as the distribution point where the branches split (W24). **Give sensitive loads (microphones, ADC/analog references, sensors) their own branch**: no other load's current may flow on any segment of that branch, even a small one (e.g. split a display's supply off before the mic filter, not after it). Pick the split point so the sensitive branch carries only its own current. **Rings and long rows get several feed branches too**: do not run one arm from the feed point all the way along; split into as many branches as routing allows (at least two arms in opposite directions). Each extra branch shortens the path and lowers the current on each first segment. In the route plan and report, give per rail: number of branches, the largest number of loads (and current) sharing one segment, and the path length to the farthest load | Less voltage drop and less coupling of one load's current spikes into the others |
| W33 | **Grouped decoupling: feed line + local line.** When the schematic gives one C per group of N loads (e.g. 1 C per 4 LEDs in a ring or strip), route a feed line to each group's C and a separate local line from that C to its N loads, so each group's C sits in series on that group's path. Do not join the end of one group's local line to the next group. On a ring, the feed and local lines can be two concentric arcs at different radii. Do not run one continuous line past all loads with the caps hanging off it | Each group draws its transient current through its own C; the feed line carries only the averaged current |
| W34 | **Draw circular paths as arcs.** On round boards and ring layouts, draw rings (supply rings, LED chains around a circle) as arcs at a fixed radius instead of many short straight segments. Scripts that read the board must handle arc segments | Even spacing to the ring parts, fewer vertices, cleaner clearance |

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
- After routing, make a PASS/FAIL table with `scripts/pcb_route_check.py`: traces and vias per net, traces not at 0/45/90° (RC-A), trace pieces with floating ends (RC-B), straight runs split into segments (RC-C), floating vias (RC-D), bends of 90° or less and acute T-branches (RC-E, W1), off-axis entry into SMD square pads (RC-F, W20), insufficient straight SMD exit (RC-G, W12), copper clearance (RC-H, W4), via-to-pad clearance (RC-I, W11), outline margin (RC-J, W9), floating copper (RC-K, W28), per-layer opposite-side copper length (W16). It accounts for pad rotation. Judge open nets from the violation list of `pcb_drc.py`. Report "everything is connected" from these two results, not from a judgment.
- When taking over a PCB the user edited by hand, first dump and record the current state (part positions, traces, vias), and compare with the previous version to learn what was changed and why. Do not touch placement or routing outside the scope.
- **Before handing a routed board to the user for edits, save a baseline** (`pcb_route_check.py --save`, top/bottom snapshots, DRC and route-check results). After the edit, run `pcb_route_compare.py <baseline dump>` and read the user's changes as feedback: what moved to which side, W16 numbers, fills, keepouts, widths. Generalize the lessons into rules here.

- **Tool limits to keep in mind**: the compare/check scripts may not read arc track segments (rings drawn as arcs look disconnected, check RC-B false positives); the floating-copper check (RC-K) can misjudge pours on a round outline made of arcs; a straight track passing over a pad can be misread as a stub. Confirm such findings from the board geometry before reporting them.

## Notes

- Place parts of the same type in the same orientation (easier assembly and inspection).
- **Motor/gate drivers**: place the driver's bootstrap and charge-pump capacitors and its supply bypass C first, right at the pins, before the rest of the driver block. Keep the gate-drive loop (driver output → MOSFET gate → source → driver GND) short; the high-current motor path gets copper fill and several vias (W30).
- Series resistors and filters (USB 22–33 Ω, UART TX series R, I2S clock series R): usually close to the pin of the chip that drives the signal, but there is no fixed rule. Choose per case (e.g. a position that removes a crossing is fine).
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
