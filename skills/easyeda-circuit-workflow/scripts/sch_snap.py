#!/usr/bin/env python3
"""지금 활성인 편집기(회로도 또는 PCB) 화면을 PNG로 저장한다. 영역을 주면 그 영역으로 확대한 뒤 찍는다.

사용법:
  python3 scripts/sch_snap.py review/sch.png                    # 현재 화면 그대로
  python3 scripts/sch_snap.py review/u1.png 100,400,500,100     # 왼쪽,위,오른쪽,아래 (문서 좌표)
  python3 scripts/sch_snap.py review/sch.png --sch              # 회로도 첫 페이지를 열고 찍는다

화면 제어 도구(app_zoom) 없이 확대 그림을 얻을 때 쓴다. 찍은 뒤 그림을 열어 글자를 하나씩 읽어 확인한다.
PCB 층별 그림은 pcb_snap.py를 쓴다.
"""
import argparse
import base64
import sys

from eda_exec import execute, open_sch_js

CAPTURE = """const b = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(); if(!b) return {err:'no image'};
const buf = new Uint8Array(await b.arrayBuffer()); let s=''; for (let i=0;i<buf.length;i+=8192) s+=String.fromCharCode(...buf.subarray(i,i+8192));
return {data:btoa(s)};"""


def build_js(region=None, open_sch=False, page=None):
    js = open_sch_js(page) if open_sch or page else ""
    if region:
        x1, y1, x2, y2 = region
        js += (f"await eda.dmt_EditorControl.zoomToRegion({x1},{x2},{y1},{y2});"
               " await new Promise(r=>setTimeout(r,800));")
    return js + CAPTURE


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", help="저장할 PNG 경로")
    ap.add_argument("region", nargs="?", help="왼쪽,위,오른쪽,아래")
    ap.add_argument("--sch", action="store_true", help="회로도 첫 페이지를 활성화한 뒤 찍는다")
    ap.add_argument("--page", help="이 회로도 시트(번호 또는 이름)를 열고 찍는다")
    a = ap.parse_args()
    region = [float(v) for v in a.region.split(",")] if a.region else None
    if region and len(region) != 4:
        sys.exit("영역은 왼쪽,위,오른쪽,아래 네 값이다.")
    r = execute(build_js(region, a.sch, a.page))
    if not r.get("success") or "err" in (r.get("result") or {}):
        sys.exit(str(r)[:500])
    open(a.out, "wb").write(base64.b64decode(r["result"]["data"]))
    print(a.out)


if __name__ == "__main__":
    main()
