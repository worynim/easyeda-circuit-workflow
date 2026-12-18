#!/usr/bin/env python3
"""Score saved skill-behavior transcripts against evals/cases.json (see evals/README.md).

Usage:
  python3 tools/eval_skill.py evals/runs/v1.0.0                       # score one run
  python3 tools/eval_skill.py evals/runs/v0.17.0 evals/runs/v1.0.0    # compare two runs case by case
Exit code: 1 if any case in the (last) run fails or is missing.
"""
import json
import os
import re
import sys

CASES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "evals", "cases.json")


def load_cases(path=CASES):
    return json.load(open(path, encoding="utf-8"))["cases"]


def score_case(case, text):
    """(passed, reasons)"""
    if text is None:
        return False, ["no transcript"]
    reasons = []
    for pat in case.get("must", []):
        if not re.search(pat, text, re.I | re.S):
            reasons.append(f"missing /{pat}/")
    for pat in case.get("must_not", []):
        if re.search(pat, text, re.I | re.S):
            reasons.append(f"has /{pat}/")
    return not reasons, reasons


def score_run(folder, cases):
    out = {}
    for c in cases:
        p = os.path.join(folder, c["id"] + ".txt")
        text = open(p, encoding="utf-8").read() if os.path.exists(p) else None
        out[c["id"]] = score_case(c, text)
    return out


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cases = load_cases()
    runs = [(f, score_run(f, cases)) for f in sys.argv[1:]]
    head = "  ".join(os.path.basename(os.path.normpath(f))[:12].ljust(12) for f, _ in runs)
    print(f"{'case':<24} {'trigger':<8} {head}")
    for c in cases:
        cells = "  ".join(("PASS" if r[c["id"]][0] else "FAIL").ljust(12) for _, r in runs)
        print(f"{c['id']:<24} {'yes' if c.get('trigger') else 'no':<8} {cells}")
        last = runs[-1][1][c["id"]]
        for why in last[1]:
            print(f"    - {why}")
    for f, r in runs:
        print(f"{f}: {sum(ok for ok, _ in r.values())}/{len(r)} passed")
    print("Trigger (did the skill load?) is not in the text score: check it in each transcript.")
    sys.exit(0 if all(ok for ok, _ in runs[-1][1].values()) else 1)


if __name__ == "__main__":
    main()
