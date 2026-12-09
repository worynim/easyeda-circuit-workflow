// 현재 PCB의 모든 패드를 pads.json 형식으로 덤프한다 (배선 계획·검사 입력).
// 사용: python3 <skill>/scripts/eda_exec.py -f 05_pads_dump.js > pads.json
// 항목: d 부품, n 핀 번호, x/y(mil), r 회전, net, pad 모양, layer(1 윗면, 2 아랫면, 12 관통), hole
const out=[];
for(const c of await eda.pcb_PrimitiveComponent.getAll()){
  for(const p of await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId()))
    out.push({d:c.getState_Designator(), n:p.getState_PadNumber(), x:p.getState_X(), y:p.getState_Y(), r:p.getState_Rotation(),
              net:p.getState_Net(), pad:p.getState_Pad(), layer:p.getState_Layer(), hole:p.getState_Hole()});
}
return out;
