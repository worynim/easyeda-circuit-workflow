// silk_out.json(silk_place.py 결과)을 적용 (먼저 기존 글자를 지움): 작은 부품 Designator는 옮기고, 모듈·보드 글자는 새로 만든다. 높이 40 mil(1 mm), 선 6 mil
const items=__ITEMS__, FS=40, LW=6; let n=0;
const old=(await eda.pcb_PrimitiveString.getAll()).map(s=>s.getState_PrimitiveId()); if(old.length) await eda.pcb_PrimitiveString.delete(old);
for(const o of items){ if(o.fail) continue;
  if(o.attr) await eda.pcb_PrimitiveAttribute.modify(o.attr,{x:o.x,y:o.y,rotation:o.rot,fontSize:FS,lineWidth:LW,alignMode:5,valueVisible:true});
  else await eda.pcb_PrimitiveString.create(o.layer,o.x,o.y,o.text,'default',FS,LW,5,o.rot,false,0,false,false);   // 아랫면 글자도 mirror=false: EasyEDA가 아랫면 층에서 스스로 뒤집는다
  n++; }
await eda.pcb_Document.save(); return n;
