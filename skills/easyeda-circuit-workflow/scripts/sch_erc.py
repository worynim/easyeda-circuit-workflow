#!/usr/bin/env python3
"""현재 열린 EasyEDA 회로도를 저장하고 DRC(ERC)를 실행해 결과를 출력한다.

사용법: python3 scripts/sch_erc.py [--page N|이름]   (회로도가 여럿이면 그 시트가 속한 회로도)
종료 코드: 오류/경고가 없으면 0, 있으면 1
"""
import json
import sys

from eda_exec import execute, open_sch_js

page = sys.argv[sys.argv.index("--page") + 1] if "--page" in sys.argv else None
res = execute(open_sch_js(page) + "await eda.sch_Document.save(); return await eda.sch_Drc.check(true, false, true);")
if not res.get("success"):
    sys.exit(f"DRC 실행 실패: {res}")
errors = res["result"]
for e in errors:
    ids = ", ".join(p.get("name", "") for p in e.get("primitives", []))
    print(f"[{e.get('type')}] {e.get('rule')} net={e.get('net', '')} {ids}")
print(json.dumps({"count": len(errors)}))
sys.exit(1 if errors else 0)
