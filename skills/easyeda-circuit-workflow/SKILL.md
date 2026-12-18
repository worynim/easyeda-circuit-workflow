---
name: easyeda-circuit-workflow
description: Workflow for EasyEDA Pro (嘉立创EDA) boards built at JLCPCB - part selection (fit first, then stock and Basic), schematic drawing and review, verification (ERC, checklist, SPICE), PCB artwork (placement, current/voltage-drop trace width, planned routing, design-rule audit, DRC, Gerber/BOM output) and 4-layer, impedance and differential-pair rules from real reviews. Use it first for these tasks when the board is in EasyEDA or the user is working on such a board. Korean triggers - 회로도, 회로 그려줘, 회로 검증, PCB 아트웍, 아트웍 해줘, PCB 만들어, 배치, 배선, 선폭, 선폭 얼마로, 거버, 4층, 차동 쌍 - apply in that context. Do not use it for KiCad/Altium/other-EDA work or general electronics questions with no EasyEDA board involved, unless the user asks. For API call syntax, also consult easyeda-api-skill.
---

# EasyEDA circuit design workflow

The work order, base rules, and industry conventions for general boards (see "Scope and limits"). The goal is not only **correct connections** but **a design a person can read at a glance, with numbers that have a basis**. The rules come from feedback repeated while people reviewed AI designs, and from semiconductor-vendor and PCB-fab guides. The core of this skill is to follow these rules from the start and cut down trial and error.

Write reports in the language the user writes in (a Korean request gets a Korean report, an English one an English report). Keep rule IDs, net names and script names as they are.

Five core principles:
1. **Search for parts each time.** A part must first fit electrically (function, ratings with derating, lifecycle, footprint); only among parts that fit, pick JLCPCB in stock → Basic → lower total cost.
2. **Make the schematic easy to read**: functional blocks, short wires, net flags, uniform label positions.
3. **Placement decides routing**: place with routing in mind, and if routes tangle, fix the placement first.
4. **Numbers have a basis**: trace width from per-net current, part values from calculation.
5. **Confirm results by reading them back**: with netlists, DRC, and check scripts, not with API success responses or screenshots.

## Read first

- Before calling the API: `references/api-pitfalls.md`. It lists calls that got stuck and their workarounds.
- When drawing or editing a schematic: `references/schematic-rules.md`
- When doing PCB work: `references/pcb-rules.md`. It has the trace-width procedure.
- For 4+ layers, or when there are high-speed signals or differential pairs (USB High-speed, Ethernet, HDMI, MIPI, fast clocks): `references/high-speed-rules.md`. It has stackup, reference plane, impedance, and length-matching rules.
- When choosing parts: `references/part-selection.md`
- When reviewing a circuit: `references/design-checklist.md`
- When the boards arrive (first power-on): `references/bring-up.md`
- Which rules a script checks and which a person must check: `references/rule-index.md` (generated). Check IDs carry a script prefix (RC-, HS-, PL-, SL-) so they never read as rule IDs

Scripts are in this skill's `scripts/`. `scripts/...` in the commands below is **relative to the folder that holds this SKILL.md**. When running from another working folder, prefix the absolute path of the skill folder (e.g. `python3 <skill folder>/scripts/pcb_drc.py`). Scripts find `eda_exec.py` in their own folder, so they can run from anywhere. If the user's project has copies with the same names (`scripts/`, `sim/`), those may be used instead.

## Scope and limits

Fits well: EasyEDA Pro, JLCPCB fabrication and assembly, low-voltage (roughly ≤ 60 V DC) digital and mixed-signal boards, 2 and 4 layers, differential pairs up to USB 2.0 / Ethernet (100M/1G), boards that carry modules (ESP32, etc.).

**Specialist areas** — the rules here are not enough; the datasheet, the vendor's layout guide, the applicable standard and a specialist review come first:
- Mains (AC-connected) power, high voltage, isolation (creepage/clearance)
- RF transmit circuits and antenna matching (placing an existing module's antenna by its guide is fine)
- Precision measurement, low-noise analog (µV-level signals, high-resolution ADCs)
- High power: roughly ≥ 5 A or tens of watts, motor drivers beyond small ones, designing a switching regulator's power stage from discrete parts
- Safety or EMC certification, medical, automotive or other regulated products
- High-speed memory and serial buses (DDR, PCIe, HDMI 2.x, multi-gigabit SerDes)

In step 0.3, check every requirement against this list and write the result ("specialist area: none" or which ones). If any apply: tell the user before going on, apply the vendor's guide on top of these rules, record the items these rules do not cover as **not evaluated** in the report, and do not call the design done on these rules alone. Recommend a specialist review for that part.

## 0. Check the connection

```bash
python3 scripts/eda_exec.py 'return await eda.dmt_Project.getCurrentProjectInfo();'
```
If it does not connect, follow the "Connection" section of `api-pitfalls.md`. Ask the user to start the bridge server.

## 0.3 Requirements and block diagram

Before choosing parts, make one table and one block diagram. For items the user did not state, write down an assumption and get it confirmed.

| Item | Example |
|---|---|
| Input power | Type (USB, battery, adapter), voltage range |
| Rails (power tree) | Per rail: source, voltage and allowed tolerance, maximum and peak current with margin (start +20%, +10% once measured), ripple budget for sensitive loads, power-on order dependencies (a rail or enable that must come up after another) |
| Functions/loads | Sensors, outputs, communication, parts people see and touch |
| Mechanical | Board size limit, connector/button/display positions, mounting holes |
| Assembly | Hand soldering / JLC assembly, layer count |
| High-speed signals | List of high-speed nets (interface, target impedance, length-mismatch limit), differential pairs. Judge by edge rate (`high-speed-rules.md` H1) |
| Specialist areas | None, or which items of "Scope and limits" apply (mains, high voltage, RF transmit, precision analog, high power, certification, DDR/PCIe…) |

The block diagram shows power flow and signal flow together. This table is the input to D11 (power budget), D14 (thermal), the trace-width calculation, and the layer-count decision (M1).

## 0.5 Part selection

Search for parts each time (`python3 scripts/jlc_part_lookup.py "10k 0402"`). Its list is sorted by stock, tier and price, **not by fit**: first drop the candidates that fail steps 1–4, then rank the rest by 5–7.
1. **Function and pins**: does what the circuit needs, pinout and package match (or the footprint can follow).
2. **Ratings with derating**: voltage, current, power and temperature within the derating limits (`design_calc.py derate`).
3. **Lifecycle**: no NRND/obsolete; note single-source main ICs.
4. **Footprint and assembly**: the footprint exists and is correct, JLC can place it (or it is hand-soldered on purpose).
5. **In stock** at JLCPCB.
6. **Basic → Preferred Extended → Extended.** Extended adds a loading fee per part type.
7. **Lower total cost**: unit price at the order quantity + loading fee + minimum order quantity, not the 1-piece unit price alone.

Find the chosen C number in the EasyEDA library (`lib_Device.getByLcscIds`) and place it, then read back that the C-number property is still there after placing. Hand-soldered modules (MCU dev boards, charger modules, etc.) are an exception; say so in the report. Details in `references/part-selection.md`.

## 1. Schematic

1. Split the circuit into functional blocks and decide the flow of each block.
   - Flow is usually top→bottom, left→right. It is not an absolute rule.
   - **Do not automatically place series parts vertically.** Choose the direction that reads best, but **keep one direction within a chain.**
   - If a wire bends twice or more, try rotating the part.
2. Place parts tightly (5–10 between pins). Connect blocks with flags or net labels.
3. Align the heights of nearby power/GND flags.
4. Move the circuit into an empty area away from the title block and frame.
5. Name the main nets (LED_A, 3V3 …). Put the voltage in power net names (`3V3`, `5V`, `VBAT`; not just `VCC`). Move auto-generated labels if they overlap.
   - Check pin numbers and names against the library symbol or datasheet. Do not write them from memory. If the part is not in the library, stop and ask.
   - Mark intentionally unused pins with No-Connect.
   - Name differential pairs as matching `<name>_P`/`<name>_N`, and attach target impedance and length mismatch to high-speed nets as placement notes (L17).
   - Attach intent that the artwork must respect as placement notes: "this C next to the power pin", "this trace max 1 A", "keep away from noise source" (`schematic-rules.md` L16).
6. Keep Designator/Value **in the same position on every part (default: right of or below-right of the part), consistent within 1 grid**.
7. Run verification.
   ```bash
   python3 scripts/sch_erc.py                          # ERC, must be 0
   python3 scripts/sch_layout_check.py --parts U1,R1,C1  # layout rules L4–L10, L12, L15, R3, R8
   ```
   For multiple sheets use `--page <number|name>` or `--all-pages`. List sheets and PCBs with `python3 scripts/eda_exec.py --docs`. Other scripts that read schematics or PCBs also accept `--page`, `--pcb`.
8. Zoom into screenshots and check by eye (save a region with `scripts/sch_snap.py`, or use the zoom of a screen-control tool). Look for overlaps and awkwardness the automatic checks miss. Before writing "no overlaps", read every piece of text one by one.
9. Go through the **circuit checklist** (`references/design-checklist.md`). After the D1–D16 rule checks (including footprint cross-check, thermal calculation, and test pads), re-read the netlist for a meaning review (TX/RX, pin functions, logic levels).
   Calculate part values with the script and paste its output line as the schematic comment (D7, D14):
   ```bash
   python3 scripts/design_calc.py led --vs 3.3 --vf 2.0 --i 0.005      # also: crystal, ldo, divider, buck, derate
   ```

**Edit incrementally.** To fix a schematic or PCB, change only what needs changing (move, relabel, replace that part). Never wipe and redraw the whole sheet or board.

Do not touch parts the user drew themselves. Even if a check flags them, only report it. When continuing on a schematic or placement the user edited by hand, **first read and record the current state (part positions, wires, labels)** and edit on top of it. Leave placement outside the scope of work as it is.

**Confirm work results by reading them back.** Do not trust the API's success response or a judgment that "it's done" (`api-pitfalls.md` "Confirming results").

## 2. Simulation (only for circuits that allow it)

```bash
python3 scripts/easyeda_to_spice.py --fetch --save-netlist sim/x.netlist.json --vsrc +5V=5 -o sim/x.cir --run
```
Requires ngspice. Only R/C/L/D/LED are supported. Use the per-net currents directly when calculating PCB trace width.

## 3. PCB

1. Send only the parts to be built to the PCB. Exclude reference circuits in the schematic with `addIntoPcb:false`. If it is the user's circuit, ask first.
2. Compare nets before and after applying the schematic to the PCB.
   ```bash
   python3 scripts/sync_check.py     # before: what will change / after: must be 0 differences
   ```
   Calling `importChanges()` opens a confirmation dialog. Check the items with computer-use and apply.
3. Extract the schematic's placement notes (L16) as a list and use it as the placement checklist. Place in this order: mechanically fixed parts (connectors, buttons, displays, antennas) → key parts → supporting components → the rest. Keep the board small and round the corners. Put input connectors on the edge, and make the flow match the schematic's direction.
   - Split into zones. Keep noise sources (switching supplies, motor/speaker drivers, clocks) away from sensitive parts (analog, ADC, microphones, sensors) (`pcb-rules.md` P3, W19).
   - Place major parts (MCU, display, large modules) balanced on the board's reference axes. Do not push them to one side because of small parts (P10). Parts people look at face outward (P11).
   - Crystal next to the MCU, ESD protection next to the connector (P13, P14).
   - No copper or parts under and in front of a wireless module's antenna; check where the antenna really is first (P7).
   - Group each functional block and put the block where its links are shortest, not necessarily next to the MCU (P20). Controls go where they are easy to operate with short wiring (P21). Count module stand-off height (pin headers) in clearance checks (P22).
   - Decide positions while thinking about routing. Sketch the main power paths, and if they tangle, fix the placement first (P9).
   - **Repeated channels**: place them as strips in signal-flow order (source row → driver row → connector row → edge), equal pitch and rotation, facing pins aligned (P16, P17). Reassign interchangeable pins in the schematic to remove crossings instead of rotating or adding vias (W21), and report the firmware effect. Count ratsnest crossings and total length before the review with `scripts/pcb_ratsnest.py` (P18).
   - **Review a placement screenshot once before routing.**
4. **Calculate trace width per net from current.** Do not use arbitrary values.
   ```bash
   python3 scripts/trace_width.py <expected max current A> --kind signal|power [--margin 1] [--dt 20]
   python3 scripts/trace_width.py <A> --kind power --length-mm <source→farthest load> --drop-pct 1 --rail <V> --vias
   ```
   Design width is max(IPC-2221 width (current × margin), voltage-drop width, floor). Power rails always get the drop check and a via count (`pcb-rules.md` "Trace-width calculation"). The margin is ×2 for average/typical current and ×1 for a worst case that already sums every load's peak. The floor is 0.25 mm for signals and 0.4 mm for power/GND.
   **High-speed nets get their width from impedance, not current.** Decide the layer count (M1), choose the fab's stackup, then get per-layer width and pair spacing from the fab's impedance calculator (M4, H5). The default 4-layer build is L1 signal / L2 GND / L3 power / L4 signal (M2). Change the layer count and register differential pairs in EasyEDA (`api-pitfalls.md` "Layer count / inner layers", "Differential pairs").
5. **Do not use the autorouter's result as is.** For each net, decide the pin exit direction and corridor in a table (planned routing), check angles, clearances, outline, and body keepouts with the script, then apply (W15, `api-pitfalls.md` "PCB routing and silkscreen scripts").
   ```bash
   python3 scripts/pcb_route_check.py --save pcb_dump.json                          # dump pads and outline
   python3 scripts/pcb_plan_route.py plan.json --pads pcb_dump.json -o route_out.json  # check plan JSON + GND stitching vias
   python3 scripts/pcb_route_apply.py route_out.json --dry-run --replace-all       # preview: what gets erased/created per net
   python3 scripts/pcb_route_apply.py route_out.json --replace-all                 # apply (backup first; or --nets A,B / --add-only)
   ```
   The plan JSON format is in the header of `pcb_plan_route.py`. **Always run the dry run first and read it**: project/PCB name, erase layers, per-net counts, and the warning for existing traces that are not in the plan. If that warning appears or the user edited routing by hand, do not use `--replace-all`: narrow the scope with `--with-existing` (include as obstacles) and `pcb_route_apply.py --nets` (replace only those nets) or `--add-only`. Every apply saves a backup under `route_backups/<time>/`; `--restore <backup>/dump.json` puts traces and vias back. On 4-layer boards, inner-layer traces in the erase scope must be in the plan, or the apply stops.
   - Use only 45° bends. No 90° or acute bends (W1).
   - From **SMD pads**, exit straight at 0°/90° and then bend 45°. **Through-hole pads are an exception even when square**, so they may exit at 45° directly (W12, W20).
   - Draw signal traces on the shortest possible path. If a route detours, write down why (W23).
   - Bundle traces that go the same way side by side. Pass between pins only when clearance on both sides is ≥ 0.3 mm (W13).
   - Consider corridors starting from the short inner path, and compare candidates on total length, signal via count, and opposite-side copper length (W23). For power traces too, choose the side that does not cut across the GND plane (W16).
   - No vias inside a pad or within 0.25 mm of a pad edge.
   - On 2-layer boards, gather signals on the side with more parts, and keep the GND plane on the side with fewer signals as unbroken as possible. The GND side is chosen per board, not fixed as bottom. Power traces also take short paths that cut the GND plane less. Routing around the edge is only for when start and end are near the edge (W16), except long buses, which stay on one side along the edge rather than splitting over both layers (W29). Keep copper at least 0.3 mm from the outline.
   - **Write the W16 numbers in the route plan for each candidate**: non-GND copper on the GND side, GND fill pieces per layer, signal vias. If a small part move or connector rotation would keep a route on the signal side, propose it to the user (P19).
   - High-current switch areas use copper fills (W30). Load outputs are sized by load current and go out with one 45° diagonal (W31).
   - Antenna end: full keepout (pour, traces, vias) on every copper layer to the board edge (P7).
   - Make bypass/bulk caps pass in the order "power trace → C → power pin"; a C on a side stub does not count. This order is set by placement, so put the C between the supply side and the power pin (W24, P9). After routing, check every power-rail cap (in-path or stub).
   - Distribute power in branches from the source or bulk C instead of one long chain (W32). One C per N loads → feed line to each C + local line from the C to its N loads (W33). Draw rings as arcs (W34). Power widths: sum loads that run at the same time and widen beyond the minimum when there is room (trace-width procedure).
   - Keep one GND and do not split it. Separate analog and digital by placement (W5).
   - GND stitching vias: beside signal vias that change layers, beside long traces, and in a grid in empty areas.
   - After rebuilding fills, remove floating copper islands and pieces that touch at only one point (W28).
   - Keep switching regulators' high-current loop as small as possible (W25); route USB D+/D− paired and side by side (W26).
   - **Route high-speed and differential nets first**, over an unbroken reference plane: do not cross gaps in the plane (H2), add a GND via within 2 mm when changing layers (H3), no stubs or test points (H8). Route a differential pair together on the same layer at constant spacing, match length mismatch near where it arises, and give P and N the same number of vias (DP2–DP5). On 4 layers, put no traces on the GND plane layer (M3).
   - Teardrops have no API, so add them with the EasyEDA Tools → Teardrop menu.
6. Tidy the silkscreen after routing is finished. Keep it off part-outline silk, pads, vias, traces, and other text, and make the reading direction uniformly 0° (S2). Put text on the silk layer of the side the part is mounted on (S5). Prefer Designator to the right (below). Write the name on modules and polarity/pin names on connectors. Check overlaps with an image of only the silk layer (`pcb-rules.md` S rules, `api-pitfalls.md`).
   ```bash
   python3 scripts/pcb_silk_place.py [silk.json] --dry-run  # compute text positions only (reverted)
   python3 scripts/pcb_silk_place.py [silk.json]            # find positions + apply (needs Pillow)
   python3 scripts/pcb_snap.py review/top.png 1,3,11,12     # per-layer snapshot (top)
   ```
7. Run the routing check and DRC. Judge connections and opens from these results, not from screenshots.
   ```bash
   python3 scripts/pcb_route_check.py   # RC-A–RC-K: angles, floating ends/vias, split straight lines, acute bends/T-branches, SMD entry/exit, clearance, via-pad, outline, floating copper + opposite-side copper length
   python3 scripts/pcb_drc_rules.py --layers 2 --save review/drc_rules.json   # first: are the rules themselves tight enough?
   python3 scripts/pcb_drc.py           # save + list of DRC violations
   python3 scripts/pcb_hs_check.py --profile usb2   # when there are high-speed/differential nets: pair length mismatch, vias, coupling, reference plane, return vias, spacing, stubs, outline (HS-A–HS-H)
   ```
   **Audit the rules before trusting DRC**: 0 violations against loose rules proves nothing. `pcb_drc_rules.py` reads the current rule configuration and compares the loosest clearance, track width, via and board-edge values with the fab minimum (FAIL) and this skill's targets (WARN); kinds it cannot read are NOT EVALUATED, never a pass. Fix FAIL rules (Design → Design Rules) before running DRC, and report WARN and NOT EVALUATED items with the DRC result. With differential pairs or impedance nets, also confirm their net-class rules (width, gap) match the impedance calculator.
   Confirm 0 DRC violations. If exceptions remain, write down the cause and ask the user how to handle them.
   Before the user edits the routing, keep this state as a baseline (dump, snapshots, check results). After their edit, compare and learn from it (`pcb-rules.md` "Review method"):
   ```bash
   python3 scripts/pcb_route_compare.py review/route_v1/pcb_dump.json --base-images review/route_v1
   ```
8. Audit the BOM: missing LCSC numbers, stock, Basic/Extended and expected loading fees, whether single-side assembly is possible.
   ```bash
   python3 scripts/bom_audit.py --pcb
   ```
9. Check part heights, connector orientation, and which side cables plug in from in the EasyEDA 3D view, and keep a screenshot. Then export the fabrication files. **Do not order or upload.**
   ```bash
   python3 scripts/export_fab.py <name> --rev v1 -o fab    # → fab/<name>_v1/ + manifest.json; exit 1 if a check fails
   ```
   It refuses to write into an existing revision folder (use a new `--rev`, or `--overwrite`). It fails on missing or empty files, missing Gerber layers (copper, mask, outline, drill, inner count) and designator mismatches between BOM, pick-and-place and PCB. Write the reason for every intended mismatch (DNP, modules) in the report. Rotation and polarity are not checked: look at them in the fab's assembly viewer.
10. Write the **bring-up expected-value table** (rail resistance, rail voltage range, idle current and supply current limit, reset/boot levels, test points) now, while the design is fresh. When the boards arrive, follow the bench order in `references/bring-up.md`.

## 4. Records and report

- Keep screenshots (`<name>_vN.jpg`, `<name>_pcb_vN.jpg`) in the project's `review/` folder, and accumulate decisions and lessons learned this time as tables in a lessons document.
- Include in the report:
  - Board size
  - Per-net trace-width table: net / expected current / margin (×1·×2) / IPC width / floor / applied width; power rails also length / allowed drop / expected drop / vias per layer change
  - ERC, DRC, and layout check results (DRC as a list of violations, routing check as a PASS/FAIL table), with the design-rule audit table from `pcb_drc_rules.py` (rule name, values used, WARN / NOT EVALUATED items)
  - W16 numbers: GND side, its non-GND copper length, GND fill pieces per layer, signal via count
  - Parts table: Designator / part / LCSC number / Basic·Preferred·Extended / stock / unit price (modules: "bought separately")
  - For parts chosen among several candidates (ICs, regulators, connectors, anything not a plain R/C): the candidates dropped and why (fit step 1–4 failed, out of stock, Extended), and the total-cost comparison when cost decided it
  - If there are high-speed signals: layer count and reason, stackup name and layer roles, high-speed net table (net·pair / target impedance / layer / width·spacing / length·mismatch / via count), `pcb_hs_check.py` results and "not evaluated" items (`high-speed-rules.md` section 7)
  - Circuit checklist D1–D16 results: pass / not applicable / needs user decision / not evaluated. Do not record what you could not check as a pass
  - Files generated: the revision folder and its `manifest.json` (SHA-256 per file), and the `export_fab.py` check result
  - Bring-up expected-value table (`bring-up.md`)
  - Specialist areas found in step 0.3 and what stayed not evaluated because of them
  - What a person had to help with by hand
  - What the user must decide
- When one message asks several sets of questions, number them in one scheme (1, 2, 3 / 1-a, 1-b). Do not mix labels such as "card A/B" with "(a)(b)": a reply like "A" then becomes ambiguous.
- Rules marked **manual** in `references/rule-index.md` are not checked by any script: confirm them yourself and report each as pass / not applicable / not evaluated.
- Generalize new feedback from the user into **a rule that works for any board**, not a story about a specific board, and add it to this skill's `references/`. Do not put board names, part numbers, or coordinates in rules. Give a new rule the next free ID of its table, never reuse an ID, and in the repository run `python3 tools/rule_index.py` to regenerate `references/rule-index.md`.
