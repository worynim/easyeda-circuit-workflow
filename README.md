# easyeda-circuit-workflow

[Claude Code](https://claude.com/claude-code)가 **EasyEDA Pro**에서 회로도를 그리고, 검증하고, PCB 아트웍까지 하도록 돕는 스킬입니다.
AI가 그린 회로도·PCB를 사람이 리뷰하며 지적받은 내용을 규칙으로 쌓았습니다. 목표는 "연결만 맞는 설계"가 아니라 **사람이 읽기 쉽고 수치에 근거가 있는 설계**입니다.

> 스킬 문서는 한국어로 쓰여 있습니다. (Skill documents are written in Korean.)

| 배선 v2 (자동 라우터) | 배선 v4 (계획 배선 + 실크 정리 + GND 스티칭) |
|---|---|
| ![v2](examples/ai-chatbot-board/images/AI_ChatBot_Board_pcb_top_v2.png) | ![v4](examples/ai-chatbot-board/images/AI_ChatBot_Board_pcb_top_v4.png) |

## 무엇이 들어 있나

```
skills/easyeda-circuit-workflow/
  SKILL.md                      작업 순서: 부품 선정 → 회로도 → 검증 → 선폭 → 배치·배선 → 실크 → DRC → 제조 파일
  references/
    schematic-rules.md          회로도 배치 규칙 (블록, 전원 포트, 라벨 위치 등)
    pcb-rules.md                PCB 규칙: 전류 기반 선폭, 비아·핀 출구·핀 사이·2층 구성(신호 면 선택)·경로 비교·GND 스티칭, 실크
    pcb-artwork-research.md     반도체 회사 앱노트·유명 보드·실크 관례 조사 (출처 포함)
    api-pitfalls.md             EasyEDA API를 쓰며 막혔던 점과 우회법
    part-selection.md           부품 선정 규칙: JLCPCB 재고 → Basic → Preferred → 가격
    design-checklist.md         회로 검토 체크리스트 D1–D10 (디커플링, 풀업, 스트래핑, 로직 레벨 등)
  scripts/
    eda_exec.py                 브리지로 EasyEDA에 JS 실행
    sch_erc.py, sch_layout_check.py   회로도 ERC, 배치 규칙 검사
    easyeda_to_spice.py         EasyEDA 넷리스트 → SPICE (ngspice 실행)
    trace_width.py              IPC-2221 선폭 계산
    pcb_drc.py, pcb_snap.py     PCB DRC, 층별 스냅샷
    export_fab.py               Gerber/BOM/좌표 파일 출력
    jlc_part_lookup.py          JLCPCB 부품 검색 (재고·Basic·가격 순 정렬, jlcsearch API)
    sync_check.py               회로도 넷리스트 ↔ PCB 패드 넷 비교 (importChanges 전후)
    pcb_route_check.py          배선 요약과 PASS/FAIL 검사 (각도, 떠 있는 선, 나뉜 직선, 비아)
examples/ai-chatbot-board/      실제 보드(ESP32-C3 + 마이크 + 앰프 + OLED + 배터리) 적용 예
  pcb_build/                    계획 배선(plan_route.py), 실크 자동 배치(silk_run.py) 등
  trace_width.md                넷별 선폭 계산표
  images/                       회로도·PCB 스크린샷
```

## 필요한 것

- EasyEDA Pro (V4.x에서 확인)
- 공식 [easyeda-api-skill](https://github.com/easyeda/easyeda-api-skill)과 그 안의 브리지 서버, EasyEDA 확장 "Run API Gateway"
  (이 저장소에는 포함하지 않습니다. 해당 저장소의 설치 방법을 따르세요.)
- Python 3, (선택) ngspice, Pillow(실크 자동 배치용)

연결 순서: 브리지 서버를 먼저 켜고(`node <easyeda-api-skill>/scripts/bridge-server.mjs`) EasyEDA를 실행합니다. 자세한 내용은 `references/api-pitfalls.md`의 "연결" 절에 있습니다.

## 설치

```bash
git clone https://github.com/worynim/easyeda-circuit-workflow.git
cp -r easyeda-circuit-workflow/skills/easyeda-circuit-workflow ~/.claude/skills/
```

Claude Code에서 "회로 그려줘", "아트웍 해줘", "선폭 얼마로" 같은 요청을 하면 스킬이 쓰입니다.

## 예시 보드 다시 돌려 보기

`examples/ai-chatbot-board/pcb_build/`의 스크립트는 그 보드의 부품 위치에 맞춘 값(경로표, 금지 구역, 글자 시작 위치)을 담고 있습니다. 다른 보드에 쓸 때는 이 값들을 고칩니다.

```bash
cd examples/ai-chatbot-board/pcb_build
python3 ../../../skills/easyeda-circuit-workflow/scripts/eda_exec.py -f 05_pads_dump.js   # 패드 덤프 (result를 pads.json으로)
python3 plan_route.py          # 경로표 검사 → route_out.json (GND 스티칭 비아 포함)
python3 route_apply.py         # EasyEDA에 선·비아 적용
python3 ../../../skills/easyeda-circuit-workflow/scripts/eda_exec.py -f 30_gnd_pour.js   # GND 면
python3 silk_run.py            # 실크 정리
python3 ../../../skills/easyeda-circuit-workflow/scripts/pcb_drc.py
```

`plan_route.py`는 실크 그림(`silk_top.png`, `silk_bot.png`)이 있으면 스티칭 비아가 실크를 피하도록 합니다. 먼저 `silk_run.py`를 한 번 돌려 두면 됩니다.

## 주의

- 제조 파일은 만들기만 합니다. **PCB 주문·업로드는 사람이 직접** 합니다.
- 티어드롭은 EasyEDA API가 없어 Tools → Teardrop 메뉴로 넣습니다.
- 규칙 수치(JLCPCB 최소 선폭·간격 등)는 바뀔 수 있으니 주문 전에 제조사 사양을 다시 확인하세요.

## 라이선스

MIT
