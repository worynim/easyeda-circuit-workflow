#!/usr/bin/env python3
"""Run JS code in the EasyEDA Pro editor and print the result JSON.

Usage:
  python3 scripts/eda_exec.py 'return await eda.dmt_Project.getCurrentProjectInfo();'
  python3 scripts/eda_exec.py -f snippet.js
  python3 scripts/eda_exec.py --docs      # list schematic sheets and PCBs (numbers and names for --page, --pcb)
  python3 scripts/eda_exec.py --sessions  # list editor windows (sessions) of the built-in CLI

Backend (EASYEDA_BACKEND=auto|cli|bridge, default auto):
  cli     the client's built-in CLI (`easyeda-pro invoke`, client 4.1.70+). Nothing to start besides the client.
          Executable: EASYEDA_CLI, else easyeda-pro / lceda-pro on PATH, else the default install path.
          Session (editor window): EASYEDA_SESSION, else the only live one; with several, set EASYEDA_SESSION.
  bridge  the easyeda-api-skill bridge server + "Run API Gateway" extension (ports 49620-49629), for older clients.
  auto    cli when the executable is found, otherwise bridge.

Output is compact JSON. A result longer than --max-chars (default 3000) is cut: the full result goes to
.eda_out/eda_exec.json (or --out FILE) and only the head is printed. Return only the fields you need from the JS
(map to {designator, x, y}, filter by net) instead of whole primitives; use --full only when you need it all.
  python3 scripts/eda_exec.py --max-chars 8000 '...'   |   --full '...'   |   --out dump.json '...'

Multiple sheets / multiple PCBs: schematic scripts take --page (1-based number or sheet name), and scripts that
pick a PCB take --pcb (number or name). If omitted, the first one is used.
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.request

PORTS = range(49620, 49630)


def _pick(var, items_js, sel, what):
    """JS that picks one item from the items_js array by sel (None=first, int=1-based number, str=name) into var."""
    if sel is None or str(sel) == "":
        cond = "0"
    elif str(sel).isdigit():
        cond = str(int(sel) - 1)
    else:
        cond = f"__l.findIndex(p => p.name === {json.dumps(str(sel))})"
    return (f"const {var} = await (async () => {{ const __l = {items_js}; const __i = {cond};"
            f" if (__i < 0 || __i >= __l.length) throw new Error({json.dumps(what + ' not found: ' + str(sel), ensure_ascii=False)}"
            f" + ' (available: ' + __l.map(p => p.name).join(', ') + ')'); return __l[__i]; }})();")


def open_sch_js(page=None):
    """JS that opens a schematic sheet and stores its info in __pg. The schematic API works only with an active sheet."""
    return (_pick("__pg", "await eda.dmt_Schematic.getAllSchematicPagesInfo()", page, "Schematic sheet")
            + "await eda.dmt_EditorControl.openDocument(__pg.uuid);")


def open_pcb_js(pcb=None):
    """JS that opens a PCB and stores its info in __pcb."""
    return (_pick("__pcb", "await eda.dmt_Pcb.getAllPcbsInfo()", pcb, "PCB")
            + "await eda.dmt_EditorControl.openDocument(__pcb.uuid);")


# The schematic API works only when a schematic page is active (with a PCB open it fails or returns empty values)
OPEN_SCH = open_sch_js()
DOCS_JS = """return { pages: (await eda.dmt_Schematic.getAllSchematicPagesInfo()).map((p, i) => ({ n: i + 1, name: p.name,
  schematic: p.parentSchematicUuid, showTitleBlock: p.showTitleBlock })),
  pcbs: (await eda.dmt_Pcb.getAllPcbsInfo()).map((p, i) => ({ n: i + 1, name: p.name })) };"""


CLI_NAMES = ("easyeda-pro", "lceda-pro")
CLI_PATHS = ("/Applications/EasyEDA-Pro.app/Contents/MacOS/EasyEDA-Pro",
             "/Applications/LCEDA-Pro.app/Contents/MacOS/LCEDA-Pro",
             r"C:\Program Files\EasyEDA-Pro\easyeda-pro.exe",
             r"C:\Program Files\LCEDA-Pro\lceda-pro.exe",
             "/opt/easyeda-pro/easyeda-pro", "/opt/lceda-pro/lceda-pro")


def find_cli():
    """Path of the built-in CLI executable, or None."""
    env = os.environ.get("EASYEDA_CLI")
    if env:
        return env
    for name in CLI_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return next((p for p in CLI_PATHS if os.path.isfile(p)), None)


def cli_call(args, stdin=None, timeout=120):
    """Run one CLI command and return its JSON envelope {ok, value | error}."""
    try:
        r = subprocess.run([find_cli()] + args, input=stdin, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": {"code": "TIMEOUT", "message": f"no answer in {timeout} s"}}
    line = next((x for x in r.stdout.splitlines() if x.startswith("{")), "")
    try:
        return json.loads(line)
    except ValueError:
        return {"ok": False, "error": {"code": "NO_JSON", "message": (r.stdout + r.stderr).strip()[:500]}}


def list_sessions():
    r = cli_call(["session", "list"], timeout=30)
    if not r.get("ok"):
        sys.exit(f"CLI not answering: {r.get('error')}. Start the EasyEDA Pro client, then run `easyeda-pro doctor`.")
    return [s for s in r["value"] if s.get("status") == "alive"]


def pick_session():
    """EASYEDA_SESSION, else the only live session."""
    env = os.environ.get("EASYEDA_SESSION")
    if env:
        return env
    alive = list_sessions()
    if len(alive) == 1:
        return alive[0]["sessionId"]
    if not alive:
        sys.exit("No editor window. Open the project in EasyEDA Pro, or `easyeda-pro open --path <project>`.")
    rows = "; ".join(f"{s['sessionId']} ({s.get('origin')}, {s.get('path') or s.get('title')})" for s in alive)
    sys.exit(f"Several editor windows: {rows}. Set EASYEDA_SESSION to one of them.")


def use_cli():
    mode = os.environ.get("EASYEDA_BACKEND", "auto")
    if mode == "bridge":
        return False
    if find_cli():
        return True
    if mode == "cli":
        sys.exit("EasyEDA Pro CLI not found. Set EASYEDA_CLI to the client executable.")
    return False


def execute_cli(code, timeout=120):
    """Run code with `invoke` and return it in the bridge's shape {success, result | error}."""
    args = ["invoke", "--session", pick_session(), "--code-file", "-", "--timeout", str(timeout * 1000)]
    r = cli_call(args, stdin=code, timeout=timeout + 15)
    if r.get("ok"):
        return {"success": True, "result": r.get("value")}
    err = r.get("error") or {}
    return {"success": False, "error": f"{err.get('code')}: {err.get('message')}"}


def find_bridge():
    for port in PORTS:
        try:
            with urllib.request.urlopen(f"http://localhost:{port}/health", timeout=1) as r:
                if json.load(r).get("service") == "easyeda-bridge":
                    return port
        except OSError:
            continue
    sys.exit("Neither the EasyEDA Pro CLI nor the bridge server (49620-49629) was found.")


def execute(code, port=None, timeout=120):
    """Run code in the editor. Returns {success, result} or {success: False, error}."""
    if port is None and use_cli():
        return execute_cli(code, timeout)
    port = port or find_bridge()
    req = urllib.request.Request(
        f"http://localhost:{port}/execute",
        data=json.dumps({"code": code}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:  # execution errors on the EDA side also come back as a JSON body
        return json.loads(e.read() or b"{}") | {"http_status": e.code}


def _emit(obj, max_chars=3000, out=None):
    """Print obj as compact JSON; if it is long, save it whole and print only the head."""
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    if out or (max_chars and len(text) > max_chars):
        from outcap import save_full
        path = save_full(obj, "eda_exec", out)
        if not max_chars or len(text) <= max_chars:
            print(text)
        else:
            print(text[:max_chars])
            print(f"... cut at {max_chars} of {len(text)} chars. Full result: {path}. "
                  "Return fewer fields from the JS, or read the file with grep.")
        if out:
            print(f"(saved: {path})")
    else:
        print(text)


def main(argv):
    max_chars, out, rest = 3000, None, []
    it = iter(argv)
    for x in it:
        if x == "--full":
            max_chars = 0
        elif x == "--max-chars":
            max_chars = int(next(it))
        elif x == "--out":
            out = next(it)
        else:
            rest.append(x)
    if not rest:
        sys.exit(__doc__)
    if rest[0] == "--sessions":
        _emit(list_sessions(), max_chars, out)
        return
    if rest[0] == "--docs":
        _emit(execute(DOCS_JS).get("result"), max_chars, out)
        return
    code = open(rest[1]).read() if rest[0] == "-f" else rest[0]
    _emit(execute(code), max_chars, out)


if __name__ == "__main__":
    main(sys.argv[1:])
