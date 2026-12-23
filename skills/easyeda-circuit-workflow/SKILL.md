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
3. **Placement decides routing**: place with routing in mind, and if routes tangle, fix the placement first. DRC 0 is the start of the quality review, not the end (W37).
4. **Numbers have a basis**: trace width from per-net current, part values from calculation.
5. **Confirm results by reading them back**: with netlists, DRC, and check scripts, not with API success responses or screenshots.

## Stages: what to read and run

Read only the file for the stage you are in. Do not load every reference up front.

| Stage | Read | Main scripts |
|---|---|---|
| Any API call | `references/api-pitfalls.md` (only the section for the editor you use: Connection, Schematic, PCB, routing scripts) | `eda_exec.py` |
| 0.3–0.5 Requirements, parts | `references/workflow-design.md` (0.3, 0.5), `references/part-selection.md` | `jlc_part_lookup.py`, `design_calc.py derate`, `bom_audit.py --lifecycle` |
| 1 Schematic | `references/workflow-design.md` (1), `references/schematic-rules.md` | `sch_netlist_diff.py`, `sch_erc.py`, `sch_layout_check.py`, `sch_snap.py`, `design_calc.py` |
| 1 Circuit review (step 9) | `references/design-checklist.md` | `design_calc.py` |
| 2 Simulation | `references/workflow-design.md` (2) | `easyeda_to_spice.py` |
| 3 PCB | `references/workflow-pcb.md`, then rules from `references/pcb-rules.md` | `sync_check.py`, `pcb_ratsnest.py`, `trace_width.py`, `pcb_route_check.py`, `pcb_plan_route.py`, `pcb_route_apply.py`, `pcb_silk_place.py`, `pcb_drc_rules.py`, `pcb_drc.py`, `pcb_layout_review.py`, `pcb_return_path.py`, `bom_audit.py`, `export_fab.py` |
| 3 with 4+ layers, high-speed or differential pairs (USB HS, Ethernet, HDMI, MIPI, fast clocks) | `references/high-speed-rules.md` | `pcb_hs_check.py` |
| 4 Report, new rules | `references/workflow-report.md`; `references/rule-index.md` (generated) for which rules no script checks | `tools/rule_index.py` (in the repository) |
| Boards arrived | `references/bring-up.md` | |

Scripts are in this skill's `scripts/`. `scripts/...` is **relative to the folder that holds this SKILL.md**. From another working folder, prefix the skill folder's absolute path (e.g. `python3 <skill folder>/scripts/pcb_drc.py`). Scripts find `eda_exec.py` in their own folder, so they run from anywhere. If the user's project has copies with the same names (`scripts/`, `sim/`), those may be used instead. Check IDs carry a script prefix (RC-, LR-, HS-, PL-, SL-) so they never read as rule IDs.

## Always

These hold at every stage, even before the stage file is read:
- **Edit incrementally**: change only what needs changing; never wipe and redraw a whole sheet or board. Do not touch parts or routing the user drew; report findings on them. On a design the user edited, first read and record the current state.
- **Confirm by reading back** (netlist, DRC, check scripts), not by API success responses or screenshots.
- **Netlist diff on every schematic edit**: `sch_netlist_diff.py snap` before, `sch_netlist_diff.py diff --expect <pins or parts>` after. Any UNEXPECTED change is fixed before going on.
- **Pins have a source**: when choosing or checking a pin, write the datasheet (title, revision or URL) and page or table next to it in the pin table (`design-checklist.md` D1). A pin without a source is not checked.
- **No part without a lifecycle check**: before recommending a part, even in a plan, check at the manufacturer whether it is ending (PCN, EOL, NRND) and whether it is easy to buy; say it in the same message (`part-selection.md` "Lifecycle and supply").
- **Numbers have a basis**: trace widths from `trace_width.py`, part values from `design_calc.py`.
- **Routing apply**: always `pcb_route_apply.py ... --dry-run` first and read it; with hand-edited routing use `--nets` or `--add-only`, not `--replace-all`.
- **Judge a layout by position and purpose, not by counts** (vias, traces): run `pcb_layout_review.py`, improve, and only then show it. After each routing edit compare every net, supplies included, with the state before (`pcb_return_path.py --base`, W39); a better total can hide a worse net.
- **DRC**: audit the rules with `pcb_drc_rules.py` before trusting `pcb_drc.py`. What could not be checked is **not evaluated**, never a pass.
- **Do not order or upload** fabrication files.

## Token budget

Every line a tool prints and every image you open stays in the conversation and is paid for again on each later turn. Keep it small:
- **Ask for summaries, not dumps.** Check scripts print counts and the first items per group (`--limit N`, default 5–10; `--full` for all) and write cut lists to `.eda_out/<script>.json` (or `--save`). Read that file with `grep` for the nets or parts you care about, not whole.
- **`eda_exec.py` output is capped** at 3000 characters (`--max-chars`, `--full`, `--out FILE`); a longer result is saved to `.eda_out/eda_exec.json`. In the JS, return only the fields you need (`map(p => ({d: p.designator, x: p.x, y: p.y}))`, filter by net or designator) instead of whole primitives or `getAll` results.
- **Save big data to files and pass paths**: `pcb_route_check.py --save pcb_dump.json` once, then `--from pcb_dump.json` for re-checks; plans and route results stay in JSON files. Do not paste dumps, plans or netlists into the conversation.
- **Screenshots only where they decide something**: one placement review, one silk check per side, the final 3D view. Capture a zoomed region (`sch_snap.py <out> left,top,right,bottom`) or only the needed layers (`pcb_snap.py <out> 1,3,11,12`), not the whole screen. Snap scripts shrink images to 1280 px on the long side (`--max-px`). Do not screenshot to confirm an API call worked; read it back.
- **Read the rule files by section**: `grep -n "^## " references/pcb-rules.md` lists sections; read only the one you need (`sed -n '<start>,<end>p'`), or look up one rule with `grep -n "| W16 |" references/*.md`.
- **One query per job**: batch several reads into one `eda_exec.py` call or one script run instead of many small calls.
- **Long jobs in stages**: at the end of each stage (schematic, placement, routing, review), write a short status file (e.g. `review/status.md`: decisions, open items, file paths). A fresh conversation can continue from it instead of carrying the whole history.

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
python3 scripts/eda_exec.py --sessions
python3 scripts/eda_exec.py 'return await eda.dmt_Project.getCurrentProjectInfo();'
```
The scripts use the client's built-in CLI (`easyeda-pro`, client 4.1.70+) and need only the running client. With several editor windows, set `EASYEDA_SESSION`. If it does not connect, follow the "Connection" section of `api-pitfalls.md` (`easyeda-pro doctor`; on older clients, the bridge server).

## Workflow

0.3 Requirements table and block diagram → 0.5 part selection → 1 schematic and review → 2 simulation (where possible) → 3 PCB (sync, placement, trace width, planned routing, silkscreen, checks, BOM, fab files, bring-up table) → 4 records and report. The steps are in the stage files listed above; open the one for the step you are on.
