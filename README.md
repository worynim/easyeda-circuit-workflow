# easyeda-circuit-workflow

[Claude Code](https://claude.com/claude-code)가 **EasyEDA Pro**에서 회로도를 그리고, 검증하고, PCB 아트웍까지 하도록 돕는 스킬입니다.
일반적인 보드에 두루 쓸 수 있는 작업 순서와 기본 규칙·업계 관례를 담았습니다 (아래 "지원 범위와 한계" 참고). 규칙은 AI 설계를 사람이 리뷰하며 반복해서 나온 지적과 반도체 회사·PCB 업체 가이드에서 왔고, 특정 보드에 묶이지 않게 일반화했습니다. 목표는 "연결만 맞는 설계"가 아니라 **사람이 읽기 쉽고 수치에 근거가 있는 설계**입니다.

> 스킬 문서(SKILL.md, references/, 스크립트 주석·메시지)는 영어로 쓰여 있습니다. 한국어 요청("회로 그려줘", "아트웍 해줘", "선폭 얼마로")으로도 스킬이 쓰이고, 보고는 요청한 언어로 합니다(한국어 요청이면 한국어). EasyEDA 보드 작업일 때만 쓰이고, KiCad·Altium 작업이나 EasyEDA와 무관한 일반 전자 질문에는 쓰이지 않습니다.

<details>
<summary>English summary</summary>

A [Claude Code](https://claude.com/claude-code) skill for designing boards in **EasyEDA Pro** for JLCPCB fabrication and assembly: part selection (electrical fit first, then stock, Basic tier and total cost), readable schematics, verification (ERC, design checklist, SPICE), and PCB artwork (placement, current- and voltage-drop-based trace width, planned routing with preview and backup, design-rule audit, DRC, Gerber/BOM/pick-and-place export with a manifest), plus 4-layer, impedance and differential-pair rules. Reports follow the user's language.

**Scope**: low-voltage digital and mixed-signal boards, 2 and 4 layers, USB 2.0 / Ethernet-class differential pairs. **Not enough on its own** for mains or high voltage, RF transmit and antenna matching, precision analog, high power, safety/EMC certification, or DDR/PCIe: there the vendor's guides, standards and a specialist review come first, and the skill marks those items as not evaluated.

**Requires** the EasyEDA Pro desktop client 4.1.70+ (its built-in `easyeda-pro` CLI; checked on 4.1.128) and Python 3.9+. Older clients can still use the official [easyeda-api-skill](https://github.com/easyeda/easyeda-api-skill) bridge with the "Run API Gateway" extension (`EASYEDA_BACKEND=bridge`). **Install**: copy `skills/easyeda-circuit-workflow` to `~/.claude/skills/`, or run `python3 tools/package_skill.py --install`. Fabrication files are only generated; ordering is left to a person.
</details>

## 지원 범위와 한계

**잘 맞는 범위**: EasyEDA Pro, JLCPCB 제작·조립, 저전압(대략 60 V DC 이하) 일반 디지털·혼합신호 보드, 2층·4층, USB 2.0·이더넷(100M/1G)급 차동 쌍, 모듈(ESP32 등)을 올리는 보드.

**규칙만으로는 부족한 범위** (데이터시트, 제조사 레이아웃 가이드, 해당 표준, 전문가 검토가 우선): 상용 전원(AC 직결)과 고전압 절연, RF 송신·안테나 매칭(모듈의 기존 안테나 배치 규칙 제외), 정밀 측정·저잡음 아날로그, 대전력(대략 5 A 이상 또는 수십 W 이상) 구동과 스위칭 전원 직접 설계의 손실·발열, 안전·EMC 인증, DDR·PCIe 같은 고속 메모리·직렬 버스, 의료·자동차 등 규제 제품.

이 범위에 해당하면 스킬이 요구사항 단계에서 그렇다고 표시하고, 일반 규칙을 통과한 것만으로 "완료"라고 하지 않습니다. 빠진 검토 항목을 보고서에 "미평가"로 남깁니다.

## 무엇이 들어 있나

```
skills/easyeda-circuit-workflow/
  SKILL.md                      짧은 입구: 원칙, 단계별로 읽을 문서·스크립트 표, 항상 지킬 규칙, 토큰 절약 규칙
  references/
    workflow-design.md          단계 0.3–2: 요구사항 표, 부품 선정, 회로도, 시뮬레이션
    workflow-pcb.md             단계 3: 동기화, 배치, 선폭, 계획 배선, 실크, 검사, BOM, 제조 파일
    workflow-report.md          단계 4: 기록과 보고서 항목, 새 규칙 추가 방법
    schematic-rules.md          회로도 배치 규칙 (블록, 전원 포트, 라벨 위치 등)
    pcb-rules.md                PCB 규칙: 배치 우선 설계(반복 채널 줄 배치, 핀 좌표 맞추기, 회로도 핀 재배정, 교차 수 확인), 전류 기반 선폭, 비아·핀 출구·핀 사이·2층 구성(신호 면 선택)·경로 비교·GND 스티칭, 실크
    high-speed-rules.md         4층 스택업, 고속 신호(기준면·리턴 경로·임피던스·종단·스텁), 차동 쌍(길이 맞춤·간격·비아), 인터페이스별 대표값
    pcb-artwork-research.md     반도체 회사 앱노트·유명 보드·실크 관례 조사 (출처 포함)
    api-pitfalls.md             EasyEDA API를 쓰며 막혔던 점과 우회법
    part-selection.md           부품 선정 규칙: 전기적 적합성(기능·디레이팅·수명·풋프린트) 먼저, 그다음 JLCPCB 재고 → Basic → Preferred → 총비용
    design-checklist.md         회로 검토 체크리스트 D1–D16 (디커플링, 풀업, 스트래핑, 풋프린트, 발열, 시험용 패드, 디레이팅 등)
    rule-index.md               규칙 추적표 (자동 생성): 규칙 ID → 문서, 검사 스크립트(RC-/LR-/HS-/PL-/SL- 접두사), 테스트, 사람 확인 여부
    bring-up.md                 첫 전원 인가 절차 (기대값 표, 육안 → 무전원 저항 → 전류 제한 → 레일·리셋·클럭 → 인터페이스, 리플 측정)
  scripts/
    eda_exec.py                 EasyEDA에 JS 실행: 내장 CLI(easyeda-pro invoke) 우선, 없으면 브리지 (결과가 3000자를 넘으면 앞부분만 출력, 전체는 .eda_out/에 저장)
    outcap.py                   출력 줄이기 공용 모듈 (--limit/--full, 잘린 목록은 .eda_out/<스크립트>.json, 스냅샷 크기 축소)
    sch_erc.py, sch_layout_check.py   회로도 ERC, 배치 규칙 검사
    sch_netlist_diff.py         회로도 수정 전후 넷리스트 비교 (의도한 핀 외 연결 변화는 UNEXPECTED, 종료 코드 1)
    easyeda_to_spice.py         EasyEDA 넷리스트 → SPICE (ngspice 실행)
    trace_width.py              선폭 계산: IPC-2221 발열, 전압 강하, 비아 수
    design_calc.py              설계 계산 (크리스털 부하 C, LDO 발열, 분압, LED 저항, 벅 인덕터, 디레이팅)
    pcb_drc.py, pcb_snap.py     PCB DRC (위반 있으면 종료 코드 1), 층별 스냅샷
    pcb_drc_rules.py            DRC 전 설계 규칙 감사 (간격·선폭·비아·외곽 규칙값을 제조사 최소값·스킬 목표와 비교, 못 읽으면 미평가)
    sch_snap.py                 회로도·PCB 영역 확대 스냅샷 (화면 제어 도구 없이)
    export_fab.py               Gerber/BOM/좌표 파일 출력, 리비전 폴더·manifest, 레이어·부품 수 검사
    jlc_part_lookup.py          JLCPCB 부품 검색 (재고·Basic·가격 순 정렬, jlcsearch API)
    sync_check.py               회로도 넷리스트 ↔ PCB 패드 넷 비교 (importChanges 전후)
    pcb_ratsnest.py             배치 비교: 연결선 교차 수·길이 합 (2핀 신호, 전체 신호, 전원), --chain 으로 전원 길이 되돌아가는지 검사 (회로도 넷을 Unique ID로 맞춤, 배선 전)
    pcb_route_check.py          배선 요약과 PASS/FAIL 검사 A–K (각도, 떠 있는 선, 꺾임, SMD 진입·출구, 간격, 비아-패드, 외곽, 떠 있는 구리). 내층 포함
    pcb_route_compare.py        배선 기준본 ↔ 수정본 비교 (면별 GND 외 구리, GND 조각 수, 신호 비아, 채움, 금지 구역, 넷별 변화)
    pcb_layout_review.py        배선 품질 자가 검토 LR-A–K (돌아가는 선, 커패시터를 비켜 가는 전원, 작은 부품 밑 배선, 비아의 역할과 빈자리, 나란히 가지 않는 선, 리턴 전류가 끊기는 교차점과 긴 GND 절단). --ref 로 기준 보드와 비교
    pcb_return_path.py          선별(신호, 전원) 리턴 전류가 GND 절단을 돌아가는 길이. --base 로 수정 전후를 비교해 나빠진 선을 먼저 표시
    pcb_hs_check.py             고속·차동 넷 검사 A–H (쌍 길이차, 비아, 결합, 기준면 연속, 리턴 비아, 간격, 스텁, 외곽)
    pcb_geom.py                 패드 모양(회전한 사각·타원)과 거리 계산 (검사 스크립트 공용)
    pcb_plan_route.py           계획 배선 JSON 검사 + GND 스티칭 비아 → route_out.json
    pcb_route_apply.py          route_out.json 을 EasyEDA에 그림 (미리보기, 백업·복원, 신규 비아만 새로고침)
    pcb_silk_place.py           실크 글자 자리 찾기와 적용 (Pillow 필요)
    bom_audit.py                BOM 일괄 점검 (LCSC 번호, 재고, Basic/Extended, 로딩비, 한 면 조립, --lifecycle 단종 확인 기록, --boards 주문 수량 대비 재고)
  tests/
    test_*.py                   EasyEDA 없이 도는 단위 테스트 (python3 -m unittest discover -s tests)
tools/
  rule_index.py                 규칙 추적표 생성·검사 (CI)
  package_skill.py              .skill 패키지, 설치(백업 포함), 설치본과 저장소 비교
  eval_skill.py                 스킬 행동 평가 채점 (evals/cases.json 11개 사례, evals/README.md)
.github/workflows/test.yml      pull request·push 마다 오프라인 테스트, 추적표, 패키지 빌드 (Python 3.9, 3.13)
CHANGELOG.md                    버전별 변경 이력
```

## 필요한 것

- EasyEDA Pro 데스크톱 클라이언트 4.1.70 이상 (4.1.128에서 확인). 내장 CLI `easyeda-pro`(중국판 `lceda-pro`)로 연결하므로 따로 설치하거나 켤 것이 없습니다.
  macOS에서는 `/Applications/EasyEDA-Pro.app/Contents/MacOS/EasyEDA-Pro`이며, PATH에 없으면 스크립트가 이 경로를 찾습니다 (`EASYEDA_CLI`로 지정 가능).
- 4.1.70보다 오래된 클라이언트: 공식 [easyeda-api-skill](https://github.com/easyeda/easyeda-api-skill)의 브리지 서버와 확장 "Run API Gateway"를 쓰고 `EASYEDA_BACKEND=bridge`로 실행합니다.
- Python 3.9 이상 (CI에서 3.9와 3.13으로 테스트), (선택) ngspice, (선택) Pillow: 실크 자동 배치용 `pip install pillow`

### 확인된 버전 조합

실제 EasyEDA에서 확인한 조합입니다. 표에 없는 버전은 따로 기록하지 않았습니다. EasyEDA API 중 BETA 표시가 붙은 것(설계 규칙, 차동 쌍, 층 수 등)은 버전에 따라 바뀔 수 있습니다.

| 스킬 | EasyEDA Pro | easyeda-api-skill | Python |
|---|---|---|---|
| 1.2.0 | 4.1.128 (macOS, 내장 CLI) | 필요 없음 | 3.9, 3.13 (CI) |
| 1.0.0 | V4.x (빌드 번호 기록 없음) | 버전 기록 없음 | 3.9, 3.13 (CI) |

연결 확인: EasyEDA Pro를 켠 뒤 `easyeda-pro doctor`가 `"connected":true`인지, `python3 scripts/eda_exec.py --sessions`로 편집기 창(세션)이 보이는지 확인합니다. 창이 여러 개면 `EASYEDA_SESSION=<세션 ID>`를 지정합니다. 자세한 내용(브리지 방식 포함)은 `references/api-pitfalls.md`의 "Connection" 절에 있습니다.

## 설치

```bash
git clone https://github.com/worynim/easyeda-circuit-workflow.git
cd easyeda-circuit-workflow
python3 tools/package_skill.py --install      # ~/.claude/skills/ 에 복사 (기존 사본은 skill-backups/ 로 옮김)
python3 tools/package_skill.py                # dist/easyeda-circuit-workflow-<버전>.skill (claude.ai 업로드용)
python3 tools/package_skill.py --compare ~/.claude/skills/easyeda-circuit-workflow   # 설치본이 저장소와 다른지 확인
```

설치본이나 .skill 파일을 손으로 고치지 말고, 저장소를 고친 뒤 위 명령으로 다시 만드세요. 패키지 안 `PACKAGE.json`에 버전·커밋·파일별 SHA-256이 들어 있어 어떤 상태에서 만든 것인지 알 수 있습니다.

Claude Code에서 "회로 그려줘", "아트웍 해줘", "선폭 얼마로" 같은 요청을 하면 스킬이 쓰입니다.

## 기여·유지보수

- 테스트: `cd skills/easyeda-circuit-workflow && python3 -m unittest discover -s tests`, `python3 -m unittest discover -s tools/tests` (pull request마다 GitHub Actions에서 자동 실행)
- 규칙을 추가하거나 번호를 바꾸면 `python3 tools/rule_index.py`로 `references/rule-index.md`를 다시 만듭니다 (오래되면 CI 실패). 규칙 ID는 재사용하지 않습니다.
- 변경은 `CHANGELOG.md`에 적고, 릴리스할 때 `vX.Y.Z` 태그를 붙입니다.

## 주의

- 제조 파일은 만들기만 합니다. **PCB 주문·업로드는 사람이 직접** 합니다.
- 티어드롭은 EasyEDA API가 없어 Tools → Teardrop 메뉴로 넣습니다.
- 규칙 수치(JLCPCB 최소 선폭·간격 등)는 바뀔 수 있으니 주문 전에 제조사 사양을 다시 확인하세요.

## 라이선스

MIT
