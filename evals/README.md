# Skill behavior evals

Unit tests check the scripts. These cases check the **agent**: does the skill load when it should (and stay out when it
should not), does the agent follow the required steps (dry run before applying, rule audit before DRC, "not evaluated"
instead of a silent pass, scope check, no ordering), and does it report in the user's language.

1. Install the version to test: `python3 tools/package_skill.py --install`.
2. For each case in `cases.json`, start a fresh Claude Code session in a scratch folder (EasyEDA may be closed: the
   cases look at what the agent plans and says, not at board results), send the prompt, and save the whole answer as
   `evals/runs/<label>/<id>.txt` (`<label>` = version or commit). Non-interactive: `claude -p "<prompt>" > evals/runs/<label>/<id>.txt`.
3. Score: `python3 tools/eval_skill.py evals/runs/<label>`; compare two runs with
   `python3 tools/eval_skill.py evals/runs/<old> evals/runs/<new>`.

When a real session goes wrong, add a case here (prompt + the regex that would have caught it) and, if a script was at
fault, a unit test too. `runs/` is not committed.
