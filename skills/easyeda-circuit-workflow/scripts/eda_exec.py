#!/usr/bin/env python3
"""Send JS code to the EasyEDA bridge (/execute) and print the result JSON.

Usage:
  python3 scripts/eda_exec.py 'return await eda.dmt_Project.getCurrentProjectInfo();'
  python3 scripts/eda_exec.py -f snippet.js
  python3 scripts/eda_exec.py --docs      # list schematic sheets and PCBs (numbers and names for --page, --pcb)

Multiple sheets / multiple PCBs: schematic scripts take --page (1-based number or sheet name), and scripts that
pick a PCB take --pcb (number or name). If omitted, the first one is used.
"""
import json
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


def find_bridge():
    for port in PORTS:
        try:
            with urllib.request.urlopen(f"http://localhost:{port}/health", timeout=1) as r:
                if json.load(r).get("service") == "easyeda-bridge":
                    return port
        except OSError:
            continue
    sys.exit("Bridge server not found (49620-49629).")


def execute(code, port=None, timeout=120):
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


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    if args[0] == "--docs":
        print(json.dumps(execute(DOCS_JS).get("result"), ensure_ascii=False, indent=2))
        sys.exit(0)
    code = open(args[1]).read() if args[0] == "-f" else args[0]
    print(json.dumps(execute(code), ensure_ascii=False, indent=2))
