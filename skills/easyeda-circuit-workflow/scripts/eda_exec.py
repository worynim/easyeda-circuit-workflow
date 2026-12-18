#!/usr/bin/env python3
"""Send JS code to the EasyEDA bridge (/execute) and print the result JSON.

Usage:
  python3 scripts/eda_exec.py 'return await eda.dmt_Project.getCurrentProjectInfo();'
  python3 scripts/eda_exec.py -f snippet.js
  python3 scripts/eda_exec.py --docs      # list schematic sheets and PCBs (numbers and names for --page, --pcb)

Output is compact JSON. A result longer than --max-chars (default 3000) is cut: the full result goes to
.eda_out/eda_exec.json (or --out FILE) and only the head is printed. Return only the fields you need from the JS
(map to {designator, x, y}, filter by net) instead of whole primitives; use --full only when you need it all.
  python3 scripts/eda_exec.py --max-chars 8000 '...'   |   --full '...'   |   --out dump.json '...'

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
    if rest[0] == "--docs":
        _emit(execute(DOCS_JS).get("result"), max_chars, out)
        return
    code = open(rest[1]).read() if rest[0] == "-f" else rest[0]
    _emit(execute(code), max_chars, out)


if __name__ == "__main__":
    main(sys.argv[1:])
