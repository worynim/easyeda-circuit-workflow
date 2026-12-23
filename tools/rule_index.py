#!/usr/bin/env python3
"""Build the rule traceability table: every rule ID in the skill's references, where it is written, which script check
covers it, which tests exercise that script, and whether a person has to check it.

Usage:
  python3 tools/rule_index.py           # rewrite skills/easyeda-circuit-workflow/references/rule-index.md
  python3 tools/rule_index.py --check   # exit 1 if the file is out of date, or rule/check IDs collide (CI runs this)

Sources:
- Rules: table rows "| <ID> | ..." in references/*.md (IDs like W16, P8, M2, DP3, D16, L13, R3, S2, H5).
- Checks: the "Checks" section of a script docstring, one line per check letter, with the rule IDs it covers in
  parentheses. Check IDs carry a script prefix (RC- pcb_route_check, LR- pcb_layout_review, HS- pcb_hs_check, PL- pcb_plan_route) so they
  never look like rule IDs. sch_layout_check.py lists rule IDs inline.
- Partial support: any other script that names the rule ID (calculators, audits): the script helps, a person judges.
- Tests: test files that import the script.
Status: auto (a check flags violations), partial (a script helps), manual (a person checks).
"""
import argparse
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "easyeda-circuit-workflow")
OUT = os.path.join(ROOT, "references", "rule-index.md")
RULE_ROW = re.compile(r"^\|\s*\*{0,2}([A-Z]{1,2}\d+[a-z]?)\*{0,2}\s*\|\s*(.+?)\s*\|")
RULE_ID = re.compile(r"\b((?:DP|[DHLMPRSW])\d+)\b")
CHECK_SCRIPTS = {"pcb_route_check.py": "RC", "pcb_layout_review.py": "LR", "pcb_hs_check.py": "HS", "pcb_plan_route.py": "PL"}


def rules():
    out, dup = {}, []
    for f in sorted(os.listdir(os.path.join(ROOT, "references"))):
        if not f.endswith(".md") or f == "rule-index.md":
            continue
        for line in open(os.path.join(ROOT, "references", f), encoding="utf-8"):
            m = RULE_ROW.match(line)
            if not m or m.group(1) in ("ID",):
                continue
            rid, text = m.group(1), re.sub(r"\*\*|`", "", m.group(2))
            if rid in out:
                dup.append(f"{rid} in {out[rid][0]} and {f}")
                continue
            short = text if len(text) <= 90 else text[:87].rsplit(" ", 1)[0] + "…"
            out[rid] = (f, short.replace("|", "/"))
    return out, dup


def docstring(path):
    s = open(path, encoding="utf-8").read()
    m = re.search(r'"""(.*?)"""', s, re.S)
    return m.group(1) if m else ""


def checks():
    """{check id: (script, name, [rule ids])}"""
    out = {}
    for script, prefix in CHECK_SCRIPTS.items():
        doc = docstring(os.path.join(ROOT, "scripts", script))
        sec = doc.split("Checks", 1)[1] if "Checks" in doc else ""
        cur = None
        for line in sec.splitlines():
            m = re.match(r"^  ([A-Z]) (\S.*)$", line)
            if m:
                if prefix == "PL" and m.group(1) not in ("K", "L"):
                    continue
                cur = f"{prefix}-{m.group(1)}"
                name = re.split(r"\s{2,}", m.group(2).strip())[0]
                out[cur] = [script, name, []]
            elif cur and line.startswith("    "):
                pass
            elif line and not line.startswith(" "):
                cur = None
            if cur and (m or line.startswith("    ")):
                out[cur][2] += [r for r in RULE_ID.findall(line) if r not in out[cur][2]]
    doc = docstring(os.path.join(ROOT, "scripts", "sch_layout_check.py"))
    sec = doc.split("Checks:", 1)[1].split("Coordinate", 1)[0] if "Checks:" in doc else ""
    for i, part in enumerate(re.findall(r"([^,(]+)\(([^)]+)\)", sec)):
        out[f"SL-{i + 1}"] = ["sch_layout_check.py", part[0].strip(" ,\n"), RULE_ID.findall(part[1])]
    return out


def partial(check_rules):
    """{rule: [scripts]} for scripts outside the checks that name the rule."""
    out = defaultdict(list)
    sd = os.path.join(ROOT, "scripts")
    for f in sorted(os.listdir(sd)):
        if not f.endswith(".py"):
            continue
        text = open(os.path.join(sd, f), encoding="utf-8").read()
        found = set()
        for g in re.findall(r"\(([^()\n]{1,120})\)", text):  # rule IDs are cited in parentheses: (W3), (D7 ..., D16 ...)
            if "→" in g or "->" in g:  # examples of designators (D1 → DLED1), not citations
                continue
            for part in re.split(r",", g):
                m = re.match(r"\s*(?:[\w./-]+\.md\s+)?((?:DP|[DHLMPRSW])\d+)\b", part)
                if m:
                    found.add(m.group(1))
        for r in sorted(found):
            if f not in check_rules.get(r, set()):
                out[r].append(f)
    return out


def tests_for():
    out = defaultdict(list)
    td = os.path.join(ROOT, "tests")
    for f in sorted(os.listdir(td)):
        if f.endswith(".py"):
            s = open(os.path.join(td, f), encoding="utf-8").read()
            for m in re.findall(r"^import (\w+)|^from (\w+) import", s, re.M):
                out[(m[0] or m[1]) + ".py"].append(f)
    return out


def build():
    rs, dup = rules()
    cs = checks()
    problems = list(dup)
    for cid in cs:
        if cid in rs:
            problems.append(f"check ID {cid} collides with a rule ID")
    by_rule = defaultdict(list)
    check_rules = defaultdict(set)
    for cid, (script, name, rids) in cs.items():
        for r in rids:
            by_rule[r].append(cid)
            check_rules[r].add(script)
            if r not in rs:
                problems.append(f"{cid} names rule {r}, which no reference defines")
    part = partial(check_rules)
    tests = tests_for()
    lines = ["# Rule index", "",
             "Generated by `tools/rule_index.py` — do not edit by hand. After adding or renumbering a rule or a check, run it",
             "again (CI fails when this file is out of date).", "",
             "Status: **auto** = a check script flags violations · **partial** = a script computes or lists, a person judges ·",
             "**manual** = a person checks it (in the report, write pass / not applicable / not evaluated, never an unchecked pass).",
             "Check IDs carry a script prefix: RC- `pcb_route_check.py`, LR- `pcb_layout_review.py`, HS- `pcb_hs_check.py`, PL- `pcb_plan_route.py`,",
             "SL- `sch_layout_check.py` (numbered in docstring order). JSON output keeps the bare letters.", "",
             "## Rules", "", "| Rule | Where | Rule (short) | Status | Checks | Scripts (partial) | Tests |", "|---|---|---|---|---|---|---|"]
    order = lambda r: (re.match(r"[A-Z]+", r).group(), int(re.search(r"\d+", r).group()))  # noqa: E731
    counts = defaultdict(int)
    for r in sorted(rs, key=order):
        f, text = rs[r]
        cids = by_rule.get(r, [])
        scripts = sorted({cs[c][0] for c in cids}) + part.get(r, [])
        status = "auto" if cids else "partial" if part.get(r) else "manual"
        counts[status] += 1
        t = sorted({x for s in scripts for x in tests.get(s, [])})
        lines.append(f"| {r} | {f} | {text} | {status} | {', '.join(cids)} | {', '.join(part.get(r, []))} | {', '.join(t)} |")
    lines += ["", f"{len(rs)} rules: {counts['auto']} auto, {counts['partial']} partial, {counts['manual']} manual.", "",
              "## Checks", "", "| Check | Script | What it flags | Rules | Tests |", "|---|---|---|---|---|"]
    for cid, (script, name, rids) in cs.items():
        lines.append(f"| {cid} | {script} | {name.replace('|', '/')} | {', '.join(rids)} | {', '.join(tests.get(script, []))} |")
    return "\n".join(lines) + "\n", problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text, problems = build()
    for p in problems:
        print(f"PROBLEM: {p}")
    if a.check:
        cur = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if cur != text:
            print(f"{os.path.relpath(OUT)} is out of date: run python3 tools/rule_index.py")
            sys.exit(1)
        sys.exit(1 if problems else 0)
    open(OUT, "w", encoding="utf-8").write(text)
    print(f"wrote {os.path.relpath(OUT)}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
