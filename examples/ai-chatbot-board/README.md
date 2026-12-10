# 예시: AI_ChatBot_Board

ESP32-C3 SuperMini(아랫면 소켓), INMP441 마이크 모듈, MAX98357A 앰프 모듈, 0.96" I2C OLED, TP4056 USB-C 충전 모듈(윗면에 납작하게 납땜), 1S LiPo 배터리로 된 30 × 50 mm 2층 보드입니다.

## 파일

| 파일 | 역할 |
|---|---|
| `pcb_build/05_pads_dump.js` | 현재 PCB 패드를 `pads.json` 형식으로 덤프 |
| `pcb_build/pads.json` | 이 보드의 패드 위치·넷 |
| `pcb_build/plan_route.py` | **계획 배선**: 넷별 꺾는 점 표(ROUTES)·비아(VIAS)를 검사하고 GND 스티칭 비아를 더해 `route_out.json`으로 |
| `pcb_build/route.py` | 구리 모델·간격 계산(라이브러리). 예전 격자 자동 라우터도 들어 있지만 결과가 정돈되지 않아 쓰지 않음 |
| `pcb_build/route_apply.py` | `route_out.json`을 EasyEDA에 그림 (기존 선·비아 삭제 후) |
| `pcb_build/30_gnd_pour.js` | 양면 GND 면 |
| `pcb_build/silk_run.py` | 실크 정리: `41_silk_prep.js` → 실크층 스냅샷 → `silk_place.py` → `42_silk_apply.js` |
| `trace_width.md` | 넷별 전류 → 선폭 계산표 |

## 보드마다 고칠 값

- `route.py`: `BOARD`(외곽), `KEEPOUT_TOP`(윗면 배선 금지 구역: 모듈 몸체 아래 등)
- `plan_route.py`: `ROUTES`, `VIAS` (넷별 경로), 선폭 상수
- `silk_run.py`: `TEXTS`, `silk_place.py`: `FIXED`(모듈 이름 글자와 시작 위치), `SMALL`(작은 부품 목록)

단위는 mil, y는 위쪽이 +입니다. 층 번호: 1 윗면, 2 아랫면, 3 윗면 실크, 4 아랫면 실크, 11 보드 외곽, 12 관통.

## v8 변경 (v7 리뷰 반영)

- 신호선을 부품이 많은 아랫면에 모으고 윗면은 GND 면으로 남겼다. 엇갈림은 비아로 짧게 넘는다.
- 배선 순서가 엇갈리지 않도록 U1 GPIO 배정을 바꿨다: WS GPIO5, BCLK GPIO6, AMP_DIN GPIO3, MIC_SD GPIO0, BTN GPIO1. 스트래핑 핀 GPIO2·8(GPIO8은 보드 LED)은 비웠다. 펌웨어 핀도 같이 바꿔야 한다.
- 소형 부품(D1, C1, C3, R1, R2, C2)을 옮겼다. `pads.json`은 이 배치다.
- 실크 글자를 모두 0°로, 아랫면 글자는 mirror=false로 만든다(`42_silk_apply.js`).
- `plan_route.py`가 사각 패드 45° 진입과 모듈 몸체 아래 비아를 검사한다.

이 v8 배선 뒤에 사용자가 손으로 고친 판이 더 짧고(총 길이 −14 %, 신호 비아 9 → 6, 윗면 구리 144 → 83 mm) 실크도 맞았다. 그 비교에서 나온 규칙(W13 완화, W16, W17 예외, W23, S2·S4·S5 개정)은 `pcb-rules.md`에 있다. 이 폴더의 스크립트는 v8 그대로다.
