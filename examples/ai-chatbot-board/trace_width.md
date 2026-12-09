# AI_ChatBot_Board 선폭 계산표

기준: IPC-2221 외층, 1 oz, ΔT 10 °C, 설계 전류 = 예상 최대 전류 × 2 (`scripts/trace_width.py`).
하한: 신호 0.25 mm, 전원/GND 0.4 mm.

| 넷 | 예상 최대 전류 | 근거 | IPC 폭 | 설계 폭 |
|---|---|---|---|---|
| BAT+, BAT-, BAT_OUT, VSYS(SW1~C1), GND 주경로 | 1.5 A | 앰프 피크 약 1 A + C3 SuperMini Wi-Fi 피크 약 0.35 A + OLED·마이크 | 1.37 mm | 1.4 mm (GND는 면으로) |
| VSYS → J4 VIN (앰프) | 1.0 A | MAX98357A 4 Ω 스피커, 3.7 V에서 피크 | 0.78 mm | 0.8 mm |
| 5V (D1 → U1 5V) | 0.4 A | ESP32-C3 Wi-Fi TX 피크 약 0.35 A | 0.22 mm | 0.4 mm (하한) |
| 3V3 (U1 → 마이크, OLED) | 0.05 A | INMP441 1.4 mA + OLED 약 20 mA | 0.01 mm | 0.4 mm (하한) |
| I2S, I2C, MIC_SD, AMP_SD, BTN_TALK, VBAT_ADC | 0.01 A 이하 | 로직 신호, 분압 전류 21 µA | 0.001 mm | 0.25 mm (하한) |

- 충전 전류(USB → 배터리)는 모듈 U3 내부 경로라 보드 트랙에 흐르지 않는다. 단, B+/B-는 충전 1 A도 흐르므로 위 1.5 A 기준에 포함된다.
- 앰프 전류는 추정치다. 스피커 임피던스(4 Ω/8 Ω)가 정해지면 다시 계산한다. 8 Ω이면 약 절반이다.

## 실제 배선 적용 (route v2, 사용자 리뷰 반영)

v1의 1.0 mm는 근거가 약했다. 1.5 A는 앰프 피크 1 A + ESP32 Wi-Fi 피크 0.35 A + 기타를 **모두 더한 최악값**인데 여기에 ×2를 또 곱했다. 최악값이므로 ×1로 다시 계산했다 (`trace_width.py 1.5 --kind power --margin 1` → IPC 0.53 mm).

| 넷 | 전류(최악) | IPC 폭 | 적용 폭 |
|---|---|---|---|
| BAT+, BAT-, BAT_OUT, VSYS(SW1→C1) | 1.5 A | 0.53 mm | 0.6 mm |
| VSYS → 앰프(M1.7), C3 / 앰프 GND 귀환(U3.4→M1.6→C3) | 1.0 A | 0.30 mm | 0.5 mm |
| VSYS → D1, R1 / 5V / 3V3 / 나머지 GND | 0.4 A 이하 | 0.22 mm 이하 | 0.4 mm (하한) |
| 신호선 | 0.01 A 이하 | - | 0.25 mm (하한) |

- 비아는 패드 안이나 패드 가장자리 0.25 mm 안에 두지 않았다 (땜납이 비아로 빨려 들어가는 것 방지).
- 패드 출구는 0°/45°/90°만 쓰고, 같은 부품 이웃 핀 사이 통과는 벌점으로 피했다.
- 배선 도구: `pcb_build/route.py` → `route_apply.py`, GND 붓기 `30_gnd_pour.js`, 실크 `40_silk.js`, DRC `scripts/pcb_drc.py`.
