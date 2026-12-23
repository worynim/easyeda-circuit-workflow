# Workflow: records and report

Step 4 of the workflow in `SKILL.md`. Read this file before writing the final report or adding a new rule.

## 4. Records and report

- Keep screenshots (`<name>_vN.jpg`, `<name>_pcb_vN.jpg`) in the project's `review/` folder, and accumulate decisions and lessons learned this time as tables in a lessons document.
- Include in the report:
  - Board size
  - Per-net trace-width table: net / expected current / margin (×1·×2) / IPC width / floor / applied width; power rails also length / allowed drop / expected drop / vias per layer change
  - ERC, DRC, and layout check results (DRC as a list of violations, routing check as a PASS/FAIL table), with the design-rule audit table from `pcb_drc_rules.py` (rule name, values used, WARN / NOT EVALUATED items)
  - Layout review (`pcb_layout_review.py`): where the layout is still weaker than the reference board, then each remaining LR finding with its reason. Do not present via or trace counts as a merit
  - For every routing edit: the candidates compared, the reason for the choice, and the nets (supplies included) whose return path got worse (`pcb_return_path.py --base`), worse ones first. Never only the total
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
