#!/usr/bin/env python3
"""EasyEDA 브릿지(/execute)에 JS 코드를 보내고 결과 JSON을 출력한다.

사용법:
  python3 scripts/eda_exec.py 'return await eda.dmt_Project.getCurrentProjectInfo();'
  python3 scripts/eda_exec.py -f snippet.js
  python3 scripts/eda_exec.py --docs      # 회로도 시트·PCB 목록 (--page, --pcb 옵션에 쓸 번호와 이름)

여러 시트·여러 PCB: 회로도 스크립트는 --page(1부터 세는 번호 또는 시트 이름), PCB를 고르는 스크립트는
--pcb(번호 또는 이름)를 받는다. 주지 않으면 첫 번째다.
"""
import json
import sys
import urllib.request

PORTS = range(49620, 49630)


def _pick(var, items_js, sel, what):
    """items_js 배열에서 sel(None=첫째, 정수=1부터 번호, 문자열=이름)로 하나를 골라 var에 담는 JS."""
    if sel is None or str(sel) == "":
        cond = "0"
    elif str(sel).isdigit():
        cond = str(int(sel) - 1)
    else:
        cond = f"__l.findIndex(p => p.name === {json.dumps(str(sel))})"
    return (f"const {var} = await (async () => {{ const __l = {items_js}; const __i = {cond};"
            f" if (__i < 0 || __i >= __l.length) throw new Error({json.dumps(what + ' 없음: ' + str(sel), ensure_ascii=False)}"
            f" + ' (있는 것: ' + __l.map(p => p.name).join(', ') + ')'); return __l[__i]; }})();")


def open_sch_js(page=None):
    """회로도 시트를 열고 __pg에 그 시트 정보를 담는 JS. 회로도 API는 시트가 활성이어야 동작한다."""
    return (_pick("__pg", "await eda.dmt_Schematic.getAllSchematicPagesInfo()", page, "회로도 시트")
            + "await eda.dmt_EditorControl.openDocument(__pg.uuid);")


def open_pcb_js(pcb=None):
    """PCB를 열고 __pcb에 그 PCB 정보를 담는 JS."""
    return (_pick("__pcb", "await eda.dmt_Pcb.getAllPcbsInfo()", pcb, "PCB")
            + "await eda.dmt_EditorControl.openDocument(__pcb.uuid);")


# 회로도 API는 회로도 페이지가 활성 상태여야 동작한다 (PCB가 열려 있으면 실패하거나 빈 값)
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
    sys.exit("브릿지 서버를 찾지 못했습니다 (49620-49629).")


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
    except urllib.error.HTTPError as e:  # EDA 쪽 실행 오류도 JSON 본문으로 돌려준다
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
