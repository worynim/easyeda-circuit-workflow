// 실크 배치 준비: 내가 만든 글자를 지우고, 모듈 Designator는 숨기고(모듈 이름 글자에 합침), 작은 부품 Designator는 보드 밖으로 잠시 치운다.
// 그다음 글자 크기를 잰다. 반환: 부품별 층·패드 묶음, 글자 크기(0°)
const MODULES=['OLED1','U1','U3','M1','MIC1','J1'], FS=40, LW=6;
const old=(await eda.pcb_PrimitiveString.getAll()).map(s=>s.getState_PrimitiveId()); if(old.length) await eda.pcb_PrimitiveString.delete(old);
const comps={};
for(const c of await eda.pcb_PrimitiveComponent.getAll()){ const d=c.getState_Designator();
  const ids=await eda.pcb_PrimitiveAttribute.getAllPrimitiveId(c.getState_PrimitiveId());
  const a=(await eda.pcb_PrimitiveAttribute.get(ids)).find(x=>x.getState_Key()==='Designator');
  const bb=await eda.pcb_Primitive.getPrimitivesBBox([c.getState_PrimitiveId()]);
  comps[d]={layer:c.getState_Layer(), bbox:[bb.minX,bb.minY,bb.maxX,bb.maxY], attr:a.getState_PrimitiveId()};
  if(MODULES.includes(d)) await eda.pcb_PrimitiveAttribute.modify(a.getState_PrimitiveId(),{valueVisible:false});
  else await eda.pcb_PrimitiveAttribute.modify(a.getState_PrimitiveId(),{x:-3000,y:0,rotation:0,fontSize:FS,lineWidth:LW,alignMode:5,valueVisible:true}); }
const texts=__TEXTS__, size={};
for(const t of texts){ const s=await eda.pcb_PrimitiveString.create(3,-3000,-3000,t,'default',FS,LW,5,0,false,0,false,false);
  const b=await eda.pcb_Primitive.getPrimitivesBBox([s.getState_PrimitiveId()]); size[t]=[b.maxX-b.minX,b.maxY-b.minY]; await eda.pcb_PrimitiveString.delete([s.getState_PrimitiveId()]); }
await eda.pcb_Document.save(); return {comps,size};
