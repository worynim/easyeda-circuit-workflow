#!/usr/bin/env python3
"""EasyEDA 브릿지(/execute)에 JS 코드를 보내고 결과 JSON을 출력한다.

사용법:
  python3 scripts/eda_exec.py 'return await eda.dmt_Project.getCurrentProjectInfo();'
  python3 scripts/eda_exec.py -f snippet.js
"""
import json
import sys
import urllib.request

PORTS = range(49620, 49630)
# 회로도 API는 회로도 페이지가 활성 상태여야 동작한다 (PCB가 열려 있으면 실패하거나 빈 값)
OPEN_SCH = ("const __pg = (await eda.dmt_Schematic.getAllSchematicPagesInfo())[0];"
            "await eda.dmt_EditorControl.openDocument(__pg.uuid);")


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
    code = open(args[1]).read() if args[0] == "-f" else args[0]
    print(json.dumps(execute(code), ensure_ascii=False, indent=2))
