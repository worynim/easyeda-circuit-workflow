# Workflow: PCB placement, routing, checks, output

Step 3 of the workflow in `SKILL.md`. Read this file when doing PCB work. The rule IDs in brackets are defined in `pcb-rules.md` (P, W, S), `high-speed-rules.md` (M, H, DP) and `schematic-rules.md` (L); look up only the rules you need (see "Token budget" in `SKILL.md`). `scripts/...` paths are relative to the skill folder.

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
   - Draw the current loop of each large or fast load: it closes inside the power zone and does not pass through the GND of the MCU and sensors (P25). Nets above 15 V get a net class with wider clearance (W4). Shunt sense lines go as a pair from the shunt pads (W40).
   - No copper or parts under and in front of a wireless module's antenna; check where the antenna really is first (P7).
   - Group each functional block and put the block where its links are shortest, not necessarily next to the MCU (P20). Controls go where they are easy to operate with short wiring (P21). Count module stand-off height (pin headers) in clearance checks (P22).
   - Decide positions while thinking about routing. **Lay out the power path first**: battery or input → switch → regulator → bulk C → loads, each part on the way to the next (P23). If the path turns back, tangles or would hop to the other side, move the part, not the trace (P9). Small parts beside a pin row stand parallel (P24).
     ```bash
     python3 scripts/pcb_ratsnest.py --chain J1 SW1 U2 U5   # crossings and length of all nets; does the power path turn back?
     ```
   - Make two placement candidates for the part of the board that decides the routing (power block, main module, pin row), compare them with the numbers of `pcb_ratsnest.py` (two-pin, all signal, power, chain), and go on with the better one.
   - **Repeated channels**: place them as strips in signal-flow order (source row → driver row → connector row → edge), equal pitch and rotation, facing pins aligned (P16, P17). Reassign interchangeable pins in the schematic to remove crossings instead of rotating or adding vias (W21), and report the firmware effect. Count ratsnest crossings and total length before the review with `scripts/pcb_ratsnest.py` (P18).
   - **Review a placement screenshot once before routing.**
4. **Calculate trace width per net from current.** Do not use arbitrary values.
   ```bash
   python3 scripts/trace_width.py <expected max current A> --kind signal|power [--margin 1] [--dt 20]
   python3 scripts/trace_width.py <A> --kind power --length-mm <source→farthest load> --drop-pct 1 --rail <V> --vias
   ```
   Design width is max(IPC-2221 width (current × margin), voltage-drop width, floor). Power rails always get the drop check and a via count (`pcb-rules.md` "Trace-width calculation"). The margin is ×2 for average/typical current and ×1 for a worst case that already sums every load's peak. The floor is 0.25 mm for signals and 0.4 mm for power/GND.
   **High-speed nets get their width from impedance, not current.** Decide the layer count (M1), choose the fab's stackup, then get per-layer width and pair spacing from the fab's impedance calculator (M4, H5). The default 4-layer build is L1 signal / L2 GND / L3 power / L4 signal (M2). Change the layer count and register differential pairs in EasyEDA (`api-pitfalls.md` "Layer count / inner layers", "Differential pairs").
5. **Do not use the autorouter's result as is.** For each net, decide the pin exit direction and corridor in a table (planned routing), check angles, clearances, outline, and body keepouts with the script, then apply (W15, `api-pitfalls.md` "Writing PCB routing and silkscreen scripts").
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
   - GND vias by job (W35): beside GND pads, beside layer changes, and where the planes need tying. No target for the count.
   - **Follow the return current (W38)**: an unbroken GND comes first. For each trace on the GND side, first try to remove or shorten the cut (move a part, swap pins, other side), and only then bridge what is left with vias: for supplies, draw the straight way back to the source and put facing vias where a long cut blocks it; for signals, put GND vias at the corners of every crossing with a trace on the other side (four, at least the two across the cut on one side of the signal).
   - **Each trace has a reason (W39)**: compare candidates before drawing. After every edit, also a small one, rebuild the fills and compare all nets, supplies included, with the state before:
     ```bash
     python3 scripts/pcb_route_check.py --save after.json
     python3 scripts/pcb_return_path.py --from after.json --base before.json   # which nets got a longer return path?
     ```
     A worse net means another candidate, or a written reason. Keep the best version, not the latest one. Collect small fixes into one edit, and stop when what remains has a sound reason: good enough with a reason beats endless rework.
   - No trace between the pads of a small part or under a small power IC; fill with GND (W36).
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
   **Then review the layout quality yourself, before showing it (W37).** DRC 0 is where this starts, not the end:
   ```bash
   python3 scripts/pcb_route_check.py --save pcb_dump.json
   python3 scripts/pcb_layout_review.py --from pcb_dump.json [--ref <dump of a board the user finished by hand>]
   ```
   It lists detours, supply caps as stubs, traces under small parts, traces wider than pads, missing return and pad vias, loose plane areas, vias with no job, related nets that run apart, crossings without a return path and long cuts tied on one side only (LR-A–LR-K). Look at each layer image as well. Fix the findings, starting with those a part move solves, and run it again. Show the board after one or two rounds, when every remaining finding and every number behind the reference has a reason.
   Before the user edits the routing, keep this state as a baseline (dump, snapshots, check results). After their edit, compare and learn from it (`pcb-rules.md` "Review method"):
   ```bash
   python3 scripts/pcb_route_compare.py review/route_v1/pcb_dump.json --base-images review/route_v1
   ```
8. Audit the BOM: missing LCSC numbers, stock, Basic/Extended and expected loading fees, whether single-side assembly is possible.
   ```bash
   python3 scripts/bom_audit.py --pcb --lifecycle review/lifecycle.json --boards <N>
   ```
9. Check part heights, connector orientation, and which side cables plug in from in the EasyEDA 3D view, and keep a screenshot. Then export the fabrication files. **Do not order or upload.**
   ```bash
   python3 scripts/export_fab.py <name> --rev v1 -o fab    # → fab/<name>_v1/ + manifest.json; exit 1 if a check fails
   ```
   Suggest a **1:1 paper print** of the top and bottom layers when a footprint is new or hand-made, or when a module, connector or case has to fit: laying the real parts on it finds footprint mistakes that DRC cannot see.
   Write the **order options** in the report for the user to choose: layers, board thickness (1.6 mm by default), copper weight (the one used for the trace widths), surface finish, quantity. Finish: HASL is the cheapest and fine for ordinary boards; ENIG is flatter, so suggest it for fine-pitch ICs, BGA or QFN. For a first revision suggest a small quantity, checked with `bring-up.md` before ordering more.
   It refuses to write into an existing revision folder (use a new `--rev`, or `--overwrite`). It fails on missing or empty files, missing Gerber layers (copper, mask, outline, drill, inner count) and designator mismatches between BOM, pick-and-place and PCB. Write the reason for every intended mismatch (DNP, modules) in the report. Rotation and polarity are not checked: look at them in the fab's assembly viewer.
10. Write the **bring-up expected-value table** (rail resistance, rail voltage range, idle current and supply current limit, reset/boot levels, test points) now, while the design is fresh. When the boards arrive, follow the bench order in `references/bring-up.md`.
