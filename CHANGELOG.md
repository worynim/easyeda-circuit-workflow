# Changelog

Versions follow `MAJOR.MINOR.PATCH`: MINOR for new rules, checks or scripts; PATCH for fixes and wording; MAJOR when a
script's options or output change in a way that breaks existing use. Each release gets a git tag `vX.Y.Z`.
`tools/package_skill.py` reads the top version here into the package.

## 1.0.0 — unreleased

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
