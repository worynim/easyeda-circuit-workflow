#!/usr/bin/env python3
"""pcb_plan_route.py가 만든 route_out.json의 선·비아를 EasyEDA PCB에 그린다.

사용법:
  python3 scripts/pcb_route_apply.py route_out.json             # 기존 배선을 지우고 계획으로 바꾼다
  python3 scripts/pcb_route_apply.py route_out.json --add-only  # 기존 배선은 두고 더하기만
  python3 scripts/pcb_route_apply.py route_out.json --nets VSYS,3V3   # 이 넷의 기존 선·비아만 지우고 바꾼다

- fails가 비어 있지 않으면 적용하지 않는다(--force로 무시할 수 있지만 쓰지 않는 것이 원칙).
- 지우는 것: 윗면·아랫면 선과 넷이 있는 비아. 넷 없는 비아(고정 구멍 등)와 부품, 붓기(구리 영역)는 그대로 둔다.
- 사용자가 손으로 고친 배선이 있으면 먼저 pcb_route_check.py --save로 덤프를 남겨 두고, --nets로 범위를 좁힌다.
- 새 비아는 연결 정보가 바로 갱신되지 않아 DRC가 끊김으로 볼 수 있어, 한 번 5 mil 움직였다 되돌린다(api-pitfalls.md).
- 적용 뒤에는 pcb_route_check.py와 pcb_drc.py로 다시 확인한다.
"""
import argparse
import json
import sys

from eda_exec import execute


def build_js(r, add_only=False, nets=None):
    js = []
    if not add_only:
        cond_l = "(x.getState_Layer()===1||x.getState_Layer()===2)"
        cond_v = "x.getState_Net()!==''"
        if nets:
            ns = json.dumps(sorted(nets))
            cond_l += f"&&{ns}.includes(x.getState_Net())"
            cond_v += f"&&{ns}.includes(x.getState_Net())"
        js += [f"const L=(await eda.pcb_PrimitiveLine.getAll()).filter(x=>{cond_l}); if(L.length) await eda.pcb_PrimitiveLine.delete(L.map(x=>x.getState_PrimitiveId()));",
               f"const V=(await eda.pcb_PrimitiveVia.getAll()).filter(x=>{cond_v}); if(V.length) await eda.pcb_PrimitiveVia.delete(V.map(x=>x.getState_PrimitiveId()));"]
    js.append("let n=0;")
    for t in r["tracks"]:
        js.append(f"await eda.pcb_PrimitiveLine.create({json.dumps(t['net'])},{t['layer']},{t['a'][0]},{t['a'][1]},"
                  f"{t['b'][0]},{t['b'][1]},{t['w']}); n++;")
    for v in r["vias"]:
        js.append(f"await eda.pcb_PrimitiveVia.create({json.dumps(v['net'])},{v['x']},{v['y']},{v.get('h', 12)},{v.get('d', 24)}); n++;")
    js.append("for(const v of (await eda.pcb_PrimitiveVia.getAll()).filter(v=>v.getState_Net()!=='')){"
              " const id=v.getState_PrimitiveId(), x=v.getState_X();"
              " await eda.pcb_PrimitiveVia.modify(id,{x:x+5}); await eda.pcb_PrimitiveVia.modify(id,{x}); }")
    js.append("await eda.pcb_Document.save(); return n;")
    return "\n".join(js)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("route_out")
    ap.add_argument("--add-only", action="store_true", help="기존 선·비아를 지우지 않는다")
    ap.add_argument("--nets", help="이 넷들의 기존 선·비아만 지운다 (쉼표 구분)")
    ap.add_argument("--force", action="store_true", help="fails가 있어도 적용 (권장하지 않음)")
    a = ap.parse_args()
    r = json.load(open(a.route_out))
    if r.get("fails") and not a.force:
        sys.exit(f"계획 검사 실패 {len(r['fails'])}건: 적용하지 않습니다. pcb_plan_route.py 결과를 먼저 고치세요.")
    nets = set(a.nets.split(",")) if a.nets else None
    res = execute(build_js(r, a.add_only, nets))
    if not res.get("success"):
        sys.exit(f"적용 실패: {str(res)[:500]}")
    print(f"{res['result']}개 만듦. 이제 pcb_route_check.py와 pcb_drc.py로 확인한다.")


if __name__ == "__main__":
    main()
