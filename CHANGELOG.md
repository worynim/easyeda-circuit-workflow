# Changelog

Versions follow `MAJOR.MINOR.PATCH`: MINOR for new rules, checks or scripts; PATCH for fixes and wording; MAJOR when a
script's options or output change in a way that breaks existing use. Each release gets a git tag `vX.Y.Z`.
`tools/package_skill.py` reads the top version here into the package.

## 1.5.1 — 2026-12-25

Documentation check against the scripts, the merge history and the cited sources.

- Wrong sources: the ripple-measurement note is ADI AN-1144, not TI SLVA630; TI SLVA959 is about motor drivers, so W25 now cites
  SLYT614 for switching regulators.
- Ethernet: no copper under a discrete transformer on any layer (said "at least two layers", which the source gives for other parts).
- Stale text: section name in `workflow-pcb.md`, output of `pcb_drc.py`, W18 grid (now W35), RC-K on round outlines (fixed in 1.4.1),
  "from the bridge" in script help, undefined rule ID R8 (`sch_layout_check.py` now prints L9).
- `pcb-artwork-research.md` says that `pcb-rules.md` applies where the two differ.
- Versions 1.0.0–1.5.0 carried "unreleased" although they were merged; they now have their merge dates.
- README: verified version table filled in as far as it was recorded.

## 1.5.0 — 2026-12-25

Gaps found by comparing the rules with a 24-minute PCB design lecture (그라운드 임베디드, https://www.youtube.com/watch?v=ce-t4BoXpBs).
Most of it was already covered; only what was missing is added, checked against vendor guides where there is one.

- New P25 (the return current of large loads stays out of the MCU's and sensors' GND) and W40 (shunt sense lines as a Kelvin pair).
- W4: clearance by voltage above 15 V. W6: the decoupling loop counts, with numbers. W30: fills on both sides from about 5 A.
  P14: how to route and ground a TVS. P15: parts that meet the case are compared with its openings before routing.
- D13: pin order of transistors per manufacturer part, connector mating direction. D9: ESD rating of the chosen part.
- `workflow-pcb.md` 9: 1:1 paper print, order options (finish, thickness, copper, quantity).
- Not taken over: horizontal/vertical layer directions on 2 layers, because it cuts the GND side (W16).
- Fix: W39 stood in the "Common mistakes" table of `pcb-rules.md`; it is now in the routing rules.

## 1.4.1 — 2026-12-25

First run of the layout checks on real boards (2 and 4 layers). Results of 1.3.0 and 1.4.0 on real dumps were wrong in three places:

- Unused inner layers are in EasyEDA's layer list (status 0). LR-J, LR-K and `pcb_return_path.py` took every board for a multilayer
  board and did not run; `pcb_plan_route.py` and `pcb_route_apply.py` accepted routes on layers the board does not have.
- Arcs in fill outlines were read as straight lines, so most of the GND of a round board was missing. Now followed as chords.
- Round and oval through-hole pads come with their width in mm and height in mil. Read correctly now (LR-D, RC-B, RC-E).
- `pcb_layout_review.py` limits set by a board finished by hand: return via 3 mm (was 2), loose plane 8 mm (was 6), LR-H 2 mm (was 2.5)
  and only a note that `--strict` ignores. LR-C skips switches and connectors. LR-F counts the pieces of one pad once and leaves out
  pads with no GND on any other layer around them (antenna keepouts). LR-E counts vias of one net side by side once. W18 and W35 say the same.

## 1.4.0 — 2026-12-24

Parts that can still be bought: lifecycle and supply are checked while choosing a part, not after the board is drawn.

- `part-selection.md`: new section "Lifecycle and supply". Manufacturer page and PCN/EOL search before a part is proposed,
  a dated record per part in `review/lifecycle.json`, ending parts only when the user accepts them. `SKILL.md` "Always",
  `workflow-design.md` 0.5 and D16 point to it.
- `bom_audit.py`: `--lifecycle <file>` reports parts without a record, ending, unknown or old ones; `--boards N` reports stock
  too low for the order. Without `--lifecycle` it prints NOT EVALUATED.
- `jlc_part_lookup.py` reminds that stock is not lifecycle.

## 1.3.0 — 2026-12-24

Layout quality release: a board is no longer "done" at DRC 0. The rules now judge placement and vias by position and purpose.

- New `scripts/pcb_layout_review.py` (LR-A–LR-K): detours, supply caps as stubs (and which parts sit on each side of a cap),
  traces under small parts, traces wider than their pad, missing return and pad vias, loose GND plane areas, GND vias with no
  job, related nets that run apart, signal crossings without a return path, long plane cuts tied on one side only. `--ref <dump>` compares with a board the user finished by hand.
- New `scripts/pcb_return_path.py`: extra length each net's return current walks around GND cuts, through the GND of both
  sides. `--base <dump before the edit>` lists the nets that got worse and better, supplies included.
- `pcb_ratsnest.py`: also counts crossings and length of multi-pin signal nets and power nets (before, shared clocks, buses
  and supplies were left out), and `--chain J1 SW1 U2 ...` shows where the power path turns back. The two-pin line and
  `--max` are unchanged, except that VBAT, VSYS, VLED, VOUT and names such as MIC_3V3 now count as power.
- `pcb_plan_route.py` stitching: places GND vias beside layer changes and GND pads, at signal crossings and across long cuts, then ties the planes on a grid; a blocked
  grid point moves to the nearest free spot. **Default change**: `grid_mm` 4 → 8, `along_mm` 4 → 0 (new `along_nets`,
  `near_pads`, `crossings`, `cuts`). Plans that set these values keep them.
- `pcb_route_compare.py`: "Layout quality" and "Return path per net" tables for both versions ahead of the counts.
- `pcb_route_check.py` RC-K: takes the pour outline's line width into account, so pieces that touch through it are no longer
  reported as floating. Needs a new dump (`--save`).
- Rules: new P23 (power path laid out first), P24 (small parts beside a pin row stand parallel), W35 (vias by job), W36 (no
  trace between the pads of a small part or under a small power IC), W37 (self-review before showing), W38 (an unbroken GND first, then GND vias where the return current flows), W39 (every trace has a reason; check all nets after each edit; stop when what remains has a sound reason). P18, W7, W16, W18 changed: no
  "fewer vias" goal, no fixed 4 mm stitching.
- Tests: `tests/test_layout_review.py`, `tests/test_return_path.py`.
- Not yet run on a real board through EasyEDA: `pcb_layout_review.py`, `pcb_return_path.py`, the pour line width in the dump.

## 1.2.0 — 2026-12-19

Built-in CLI release: the scripts reach EasyEDA Pro through the client's own CLI instead of a bridge server.

- `eda_exec.py`: new CLI backend (`easyeda-pro invoke --code-file -`, client 4.1.70+), used by every script. Picks the
  executable from `EASYEDA_CLI`, `PATH` (`easyeda-pro`, `lceda-pro`) or the default install path; the editor window from
  `EASYEDA_SESSION` or the only live session. Results keep the bridge's `{success, result | error}` shape, so no other
  script changed. `EASYEDA_BACKEND=bridge` keeps the old bridge; `auto` (default) falls back to it when no CLI is found.
  New `--sessions` lists editor windows.
- New `scripts/sch_netlist_diff.py`: `snap` the netlist before a schematic edit, `diff --expect <pins or parts>` after.
  Compares which pins share a net (auto net renames are not changes) and marks every other change UNEXPECTED (exit 1).
- Pins need a source: the pin table records the datasheet (title, revision or URL) and page or table for each chosen
  pin (`design-checklist.md` D1, `workflow-design.md` step 1.5, `SKILL.md` "Always").
- `api-pitfalls.md` "Connection": CLI setup, sessions, headless projects, help discovery, MCP mode; bridge kept for
  older clients.
- Tests: `tests/test_cli.py`.
- Checked on EasyEDA Pro 4.1.128 (macOS): ERC, sync check, netlist diff, SPICE export and ngspice run, PCB DRC, route
  check and snapshot through the CLI on a headless session.

## 1.1.0 — 2026-12-18

Token-use release: the agent reads and prints less per step.

- `SKILL.md` cut from about 25 KB to 9 KB: principles, a stage table (which file to read and which scripts to run per
  stage), the rules that always hold, and a "Token budget" section. The step details moved unchanged to
  `references/workflow-design.md` (0.3–2), `references/workflow-pcb.md` (3) and `references/workflow-report.md` (4).
- New `scripts/outcap.py`: `--limit N` / `--full` for check output, cut lists saved to `.eda_out/<script>.json`.
- `pcb_drc.py`, `sch_erc.py`: count per rule and the first 5 violations of each (`--limit`, `--full`, `--save`).
  **Output change**: text output is grouped by rule instead of one line per violation; `--json` is unchanged.
- `pcb_route_check.py`: per-net table only for ≤ 15 nets or with `--net-table`; issue lists capped at 10 per check
  (was 20). `pcb_hs_check.py`, `sch_layout_check.py`: issue lists capped the same way.
- `eda_exec.py`: compact JSON; results over 3000 characters are cut and saved whole (`--max-chars`, `--full`, `--out`).
- `pcb_snap.py`, `sch_snap.py`: images shrunk to 1280 px on the long side when Pillow is installed (`--max-px`, 0 keeps).
- Tests: `tests/test_output.py`.

## 1.0.0 — 2026-12-18

Safety and verification release (issue list of 2026-12-18).

- **Breaking**: `pcb_route_apply.py` needs a mode: `--replace-all`, `--nets`, `--add-only` or `--restore`. Without one it
  only prints the preview. New `--dry-run`, automatic backup to `route_backups/<time>/` and `--restore`. Erases by ID,
  on top/bottom plus the inner layers the plan draws on, and stops if inner traces in scope would lose their vias.
  Only the vias it created are moved for the connection refresh.
- `pcb_plan_route.py`: layer check PL-L (non-copper layer, or a layer the PCB does not have).
- **Breaking**: `export_fab.py` writes to `fab/<name>_<rev>/`, refuses to overwrite without `--overwrite`, writes
  `manifest.json` (SHA-256 per file), checks Gerber layers and BOM / pick-and-place / PCB designators, and exits 1 on
  any failure, including a file EasyEDA failed to generate. `--check` re-checks a saved folder.
- `trace_width.py`: voltage-drop width (`--length-mm`, `--drop-mv` / `--drop-pct --rail`), trace resistance, via current
  and count (`--vias`).
- New `pcb_drc_rules.py`: audits the design-rule configuration against fab limits and skill targets before DRC.
- Part selection: electrical fit gate (function, derating, lifecycle, footprint) before stock, tier and total cost.
- Scope and specialist areas stated in README and SKILL.md, checked at the requirements step.
- Reports follow the user's language; triggers limited to EasyEDA work; English summary in README.
- Check IDs printed with script prefixes (RC-, HS-, PL-); generated `references/rule-index.md` maps every rule to its
  checks, scripts and tests (`tools/rule_index.py`).
- Unit tests for the new code: route apply planning and stages, fab checks, rule audit, trace-width drop/vias, tools.
- CI on pull requests and pushes (Python 3.9 and 3.13), `tools/package_skill.py` for packages, installs and drift checks.
- Behavior evals: `evals/cases.json` (11 prompts) scored by `tools/eval_skill.py`.

Earlier changes were not tagged. The numbers below were assigned afterwards, by merged pull request.

## 0.17.0 — 2026-12-18

Bring-up procedure, derating and lifecycle (D16), design calculators (`design_calc.py`). PR #17.

## 0.16.0 — 2026-12-18

Power-routing lessons: in-path caps, branch distribution, grouped decoupling (W24, W32, W33). PR #16.

## 0.15.0 — 2026-12-15

Placement lessons P20–P22 and antenna-location check. PR #15.

## 0.14.0 — 2026-12-12

Routing-review lessons: GND side by signal count, W16 numbers, `pcb_route_compare.py`. PR #14.
Placement crossing count `pcb_ratsnest.py` (PR #13) and placement-first rules (PR #11).
Skill rules and script messages rewritten in English (PR #10).

## 0.9.0 — 2026-12-11

4-layer stackup, high-speed and differential-pair rules and `pcb_hs_check.py` (PR #9). Lessons from teaching material:
requirements, thermal, footprints, test design, floating copper (PR #8). Planned routing, silk placement, BOM audit,
rotated pads, multiple sheets (PR #7). DRC exit codes and offline tests (PR #6). Skill made board-independent (PR #5).

## 0.4.0 — 2026-12-10

Routing rules (GND continuity, caps in the path, 90° bend check, through-hole exception), silk rules, part selection,
design checklist, sync and routing checks (PRs #1–#4).
