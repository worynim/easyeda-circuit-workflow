// GND 붓기: 윗면·아랫면 모두, 보드 외곽에서 0.38 mm(15 mil) 안쪽. 단위 mil
const x0=15, y0=433.07+15, x1=1181.1-15, y1=2401.57-15;
for(const p of await eda.pcb_PrimitivePour.getAll()) await eda.pcb_PrimitivePour.delete([p.getState_PrimitiveId()]);
const poly=eda.pcb_MathPolygon.createPolygon([x0,y0,'L',x1,y0,x1,y1,x0,y1,x0,y0]);
for(const L of [1,2]) await eda.pcb_PrimitivePour.create('GND',L,poly,undefined,false,'GND_'+L);
await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await eda.pcb_Document.save(); return (await eda.pcb_PrimitivePour.getAll()).length;
