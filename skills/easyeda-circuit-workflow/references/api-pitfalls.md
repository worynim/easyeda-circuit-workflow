# EasyEDA Pro API 사용법과 함정 (V4.1.128 확인)

전체 API 레퍼런스는 easyeda-api-skill에 있다. 이 문서는 실제로 막혔던 것과 동작이 확인된 호출만 모았다.

## 연결

- 브리지 서버: 사용자가 직접 띄운다. 자동 모드에서 백그라운드 실행이 거부될 수 있다.
  ```
  node ~/.claude/skills/easyeda-api-skill/scripts/bridge-server.mjs
  ```
  포트 49620–49629, `POST /execute`.
- 브리지에는 인증이 없다. 작업이 끝나면 꺼 두라고 사용자에게 알린다.
- 확장 `run-api-gateway` 설정:
  - Extension Manager → Installed에서 Enable한다. 회색 "Disabled" 글자는 버튼이 아니라 상태 표시다.
  - Enable한 뒤에야 Config 탭이 보인다. 거기서 "Allow interactive with external"과 "Show at header menu"를 켠다.
  - 그러면 Help 오른쪽에 API Gateway 메뉴가 생기고, 그 안에 Reconnect가 있다.
  - 확장은 시작할 때 브리지 연결을 5번만 시도한다. 브리지를 나중에 띄웠다면 Reconnect를 누른다.
- 실행: `python3 scripts/eda_exec.py 'return await ...'` 또는 `-f file.js`. HTTP 오류가 나도 응답 본문을 보여준다.

## 결과 확인

- **API의 "성공" 응답이나 스스로 내린 "완료" 판단을 믿지 않는다.** 작업 뒤에는 다시 읽어서 확인한다: 회로도는 넷리스트로 부품·핀·넷 수, PCB는 `sync_check.py`와 `pcb_drc.py`. 같은 브리지를 쓴 JLCPCB 사례와 LLM 배선 실험 모두에서 "완료"라는 보고가 실제와 달랐다.
- 많은 메서드가 실패하면 예외 대신 `null`을 돌려준다. 반환값을 확인한다.
- 레이어 같은 값은 가능하면 enum(`EPCB_LayerId.TOP`)으로 쓴다. 시그니처는 추측하지 말고 easyeda-api-skill의 `references/`에서 확인한다. 문서에 없으면 없는 것이다.
- 호출은 30초에 끊긴다. 큰 작업은 나눈다.

## 회로도

**회로도 API는 회로도 페이지가 활성 상태여야 동작한다.** PCB가 열려 있으면 실패하거나("请先调用 dmt_EditorControl.openDocument…") 빈 값이 돌아온다. 스크립트들은 `eda_exec.OPEN_SCH`를 앞에 붙여 첫 회로도 페이지를 먼저 연다.

| 할 일 | 호출 / 함정 |
|---|---|
| 부품 찾기 | `eda.lib_Device.getByLcscIds([...])`. 키워드 검색은 `lib_Device.search(key)`, 속성 검색은 `searchByProperties`. 재고·Basic 여부는 이 API로 안 나오니 `jlc_part_lookup.py`로 고른 뒤 C 번호로 찾는다 |
| 공급사 속성 | **부품을 놓거나 이름·값을 고친 뒤 LCSC 번호(`Supplier Part` 등) 속성이 남아 있는지 다시 읽는다.** 같은 브리지를 쓴 JLCPCB 사례에서 API로 놓은 부품이 속성을 잃었고, 이름만 바꾸는 수정이 속성을 다시 지웠다 |
| 부품 놓기·수정 | `sch_PrimitiveComponent.create / modify(id, {x, y, rotation, mirror, designator, addIntoPcb})` |
| 전원/GND 플래그 | `sch_PrimitiveComponent.createNetFlag('Power'|'Ground', net, x, y)`. **플래그는 modify가 안 된다**("仅当器件类型为元件时…" 오류). 지우고 다시 만든다. 오류가 나면 그 전까지 한 작업이 반쯤 반영된 상태로 남으니 상태를 다시 읽는다 |
| 핀 좌표 | `sch_PrimitiveComponent.getAllPinsByPrimitiveId(id)` |
| 와이어 | `sch_PrimitiveWire.create([x1,y1,x2,y2,...], net?)`. 플래그가 붙은 넷의 와이어에 net 이름을 또 주면 ERC ONENETNAME 경고가 난다. 이름은 플래그가 없는 넷에만 준다 |
| 넷 이름 붙이기 | `sch_PrimitiveWire.modify(id, {net:"LED_A"})`. 라벨이 자동으로 생기는데 부품 몸체와 겹칠 수 있다. `sch_PrimitiveAttribute.getAll(wireId)`에서 Name 속성을 찾아 `modify(attrId, {x, y, rotation:0})`으로 옮긴다 |
| 라벨(Designator/Value) | `sch_PrimitiveAttribute.getAll(componentId)` → `modify(attrId, {x, y})`. 텍스트 기준점은 왼쪽 아래다 |
| bbox | `eda.sch_Primitive.getPrimitivesBBox([ids])`. `sch_Document`에는 없다(HTTP 500) |
| ERC | `sch_Drc.check(true,false,true)`. 저장 직후에는 이전 결과가 나올 수 있으니 한 번 더 돌린다 |
| 넷리스트 | `sch_Netlist.getNetlist("JLCEDA")`(JSON). **PCB 문서가 열려 있으면 빈 문자열**이 온다. 먼저 회로도 페이지를 연다: `dmt_EditorControl.openDocument(pageUuid)` |
| SPICE | EasyEDA Pro는 SPICE를 내보내지 않는다. `easyeda_to_spice.py`로 변환한다(R/C/L/D/LED만 지원, 나머지는 주석 처리) |
| 화면 이동 | `dmt_EditorControl.zoomToRegion(x1, y1, x2, y2)` |
| PCB에서 빼기 | `sch_PrimitiveComponent.modify(id, {addIntoPcb:false})`. 참고용 회로가 PCB 넷리스트와 어긋나는 것을 막는다 |

## PCB

단위는 mil이고 y는 위쪽이 +다. 레이어: 1 Top, 2 Bottom, 3 Top Silk, 11 Board Outline, 12 Multi.

| 할 일 | 호출 / 함정 |
|---|---|
| 회로도 반영 | **먼저 `scripts/sync_check.py`로 회로도 넷리스트와 PCB 패드 넷을 비교한다.** 그다음 `pcb_Document.importChanges()`를 부르면 **확인 창이 뜬다**. computer-use로 화면을 보고 항목을 확인한 다음 Apply Changes를 누른다. 확인 창에 예상 밖의 항목이 있으면 멈추고 사용자에게 묻는다. 반영 뒤 `sync_check.py`를 다시 돌려 차이가 0인지 본다. 같은 Designator가 "PCB에 없음"과 "PCB에만 있음"에 함께 나오면 회로도와 PCB의 Unique ID가 달라서 importChanges가 그 부품을 **아무 말 없이 건너뛴 것**이다(easyeda-mcp 저장소에서 확인된 함정) |
| 외곽 | `pcb_MathPolygon.createPolygon(['R', x, y, w, h, rot, round])`로 둥근 사각형을 만들고 `pcb_PrimitivePolyline.create('', 11, poly, 10)` |
| 부품 | `pcb_PrimitiveComponent.modify(id, {x, y, rotation})`. **180° 돌리면 Designator도 뒤집힌다** → 아래 Designator 행 |
| Designator | `pcb_PrimitiveAttribute.modify(id, {x, y, rotation:0})`. 기준점은 왼쪽 아래(alignMode 3) |
| 트랙 | `pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, widthMil)`. 45° 꺾임은 대각선 세그먼트로 직접 만든다 |
| GND 폴리곤 | `pcb_PrimitivePour.create("GND", 2, poly)` → `rebuildAllCopperRegions()` |
| 층 수·내층 | `pcb_Layer.setTheNumberOfCopperLayers(4)`(BETA). 층 ID는 1 윗면, 2 아랫면, 내층 n = 14 + n(4층이면 15·16). 내층 형식은 `pcb_Layer.getAllLayers()`의 `type`: `SIGNAL`(일반 구리, 채우기로 GND 면을 만든다) 또는 `PLANE`(음화 plane 층). PLANE 층은 분할이 채우기 조각으로 안 읽혀서 `pcb_hs_check.py`의 기준면 검사가 "평가 안 됨"이 된다. 검사하려면 내층을 SIGNAL로 두고 GND pour를 깐다. 스택업(prepreg 두께)은 `pcb_Layer.getStackup()`으로 읽고, 제조사 스택업과 같은지 확인한다 |
| 차동 쌍·등길이 | `pcb_Drc.createDifferentialPair(이름, P넷, N넷)`, `getAllDifferentialPairs()`(→ `{name, positiveNet, negativeNet}`), `createEqualLengthNetGroup(이름, [넷], 색)`, `createNetClass`. 모두 BETA다. 만든 뒤 다시 읽어 확인한다. 쌍 배선 자체(간격 유지)는 EasyEDA의 차동 쌍 배선 도구(Route → Differential Pair)로 하거나 계획 배선으로 두 선을 평행하게 만든다 |
| 채우기 조각 | 채운 결과는 `pcb_PrimitivePoured.getAll()` → `getState_PourFills()`(조각마다 `fill`, `path.getSource()`)로 읽는다. 섬 유지 옵션은 pour의 `getState_PreserveSilos()`. `pcb_route_check.py` 검사 K가 이것으로 떠 있는 구리를 찾는다(W28). 이 덤프는 easyeda-api-skill 레퍼런스대로 작성했고, 실제 보드에서 처음 돌릴 때 조각 수가 화면과 맞는지 한 번 확인한다 |
| DRC | `pcb_Drc.check(true,false,true)`. 세 번째 인자가 true면 개수가 아니라 **위반 목록**이 온다. `pcb_drc.py`가 목록을 한 줄씩 출력하니 보고서에는 이 목록을 표로 넣는다 |
| 자동 배선 | 내장 API `pcb_Document.autoRouting(props)`, 백그라운드용 `startAutoRouting`이 있다(easyeda-api-skill 레퍼런스). 기본 절차에는 쓰지 않는다(`pcb-rules.md` 메모) |
| 넷 이름 | `pcb_Net.getAllNetsName()`. `$`로 시작하는 이름은 회로도에서 이름을 붙이지 않은 넷이다 |
| 출력 | `pcb_ManufactureData.getGerberFile / getBomFile / getPickAndPlaceFile`은 File 객체를 돌려준다. 확장자가 붙지 않아서 `export_fab.py`가 붙인다. BOM과 좌표 파일은 UTF-16 탭 구분이다 |

## computer-use

- 대상 앱 bundle id는 `com.easyeda.pro`다. 체크박스는 좌표 클릭이 안 먹을 때가 있으니 `app_ax_find`로 찾은 element_index로 클릭한다.
- 작업이 끝나면 `app_release`로 잠금을 푼다.
- 스크린샷은 `app_zoom`으로 회로 영역만 확대해 저장한다(blob 경로를 cp). 화면 제어 도구가 없으면 `scripts/sch_snap.py`(회로도·PCB 영역 확대 저장)와 `scripts/pcb_snap.py`를 쓰고, 클릭이 꼭 필요한 GUI 조작은 사용자에게 무엇을 눌러 달라고 구체적으로 요청한다.

## PCB 배선·실크 스크립트를 짤 때

- 새로 만든 비아는 DRC에서 연결 안 됨으로 나올 때가 있다. 비아를 5 mil 움직였다 되돌리면 연결 정보가 갱신된다.
- 배선 적용 스크립트는 넷마다 꺾는 점 목록(계획 배선, `pcb-rules.md` W15)을 받아 `pcb_PrimitiveLine.create`로 만든다. `scripts/pcb_plan_route.py`(검사)와 `scripts/pcb_route_apply.py`(적용)가 이것을 한다. 적용 전에 각도(0/45/90)·다른 넷과의 간격·외곽·몸체 금지 구역·비아-패드 간격을 스크립트로 검사한다. 패드 중심까지 잇는 마지막 선도 간격 검사에 넣는다. 안 하면 Track-to-Track 간격 오류가 난다.
- 격자 라우터를 직접 쓴다면 넷 순서에 따라 갇히는 연결이 생긴다. 실패한 연결을 앞으로 옮겨 다시 배선하는 반복으로 풀 수 있다. 다만 결과 모양은 W15에 맞게 다시 정리해야 한다.
- 티어드롭 생성 API는 없다. Tools → Teardrop 메뉴(UI)로 넣는다. EasyEDA 상단 메뉴는 웹 메뉴라 `app_menu`에 없고 배경 클릭으로도 열리지 않는다. 전체 화면 제어나 사용자가 직접 한다.
- Designator 이동: `pcb_PrimitiveAttribute.modify(id,{x,y,rotation,fontSize,lineWidth,alignMode})`. 겹침 검사: `pcb_Primitive.getPrimitivesBBox`. 보드 글자: `pcb_PrimitiveString.create(layer 3|4, x, y, text, 'default', 40, 6, 5, 0, false, 0, false, false)`. 아랫면(4) 글자도 mirror 인자는 false로 둔다. EasyEDA가 아랫면 층에서 스스로 뒤집으므로 true로 주면 두 번 뒤집힌다.
- 층별 스냅샷: `pcb_Layer.setLayerVisible([층...], true)` 후 `getCurrentRenderedAreaImage`. 두 번째 인자는 "켜기"가 아니라 **"지정하지 않은 층 숨기기"**다. 끝나면 인자 없이 `setLayerVisible()`로 모든 층을 다시 보이게 한다. `scripts/pcb_snap.py`가 이것을 한다.
- 부품 외곽선 실크는 API로 좌표를 얻을 수 없다. 실크 겹침을 검사하려면 Designator를 잠시 숨긴(또는 보드 밖으로 치운) 상태에서 **실크층만 찍은 그림**(윗면 3+11, 아랫면 4+11)을 만들고, 보드 외곽선으로 mil 좌표와 픽셀을 맞춘 뒤 글자 후보 위치를 픽셀로 검사한다. 패드·비아·선·다른 글자도 장애물로 넣는다. `scripts/pcb_silk_place.py`가 준비·촬영·자리 찾기·적용을 한 번에 하고, 자리를 못 찾은 글자는 원래 자리로 되돌린다.
- 모듈 이름 글자는 해당 부품 가까이(약 4 mm 안)에서만 자리를 찾는다. 멀리 가면 다른 부품 이름처럼 보인다.
