# 회로 검토 체크리스트

ERC는 연결만 본다. 아래는 **회로가 전기적으로 맞는지** 보는 항목이다. 회로도를 그린 뒤, PCB로 넘기기 전에 돈다.
검토는 두 단계다.
1. **규칙 검사**: ERC 0건, 아래 D1–D12을 하나씩 확인한다.
2. **의미 검토**: 넷리스트를 사람이 읽듯 다시 읽는다. TX/RX가 바뀌지 않았는지, 핀이 그 기능을 실제로 지원하는지, 신호 방향과 Enable 극성이 맞는지 본다. 규칙 검사만으로는 이런 실수를 못 잡는다(CircuitLM 실험에서 ERC를 통과한 회로의 상당수가 이 단계에서 걸렸다).

보고에는 항목마다 **통과 / 해당 없음 / 사용자 결정 필요 / 평가 안 됨** 중 하나를 적는다. 확인하지 못한 것을 통과로 적지 않는다.

| # | 체크 항목 |
|---|---|
| D1 | 심볼 핀 번호·이름·패키지를 데이터시트(또는 모듈 핀 배치표)와 대조했다 |
| D2 | IC 전원 핀마다 디커플링(보통 0.1 µF), 전원 입구에 벌크 C(10 µF 이상) |
| D3 | 오픈 드레인 버스(I2C 등)에 풀업이 있다. 모듈에 이미 풀업이 있으면 중복 여부를 확인했다 |
| D4 | Reset·Enable·스트래핑 핀 상태가 정해져 있다. 떠 있는 입력이 없다 |
| D5 | 각 입력 핀 전압이 받는 쪽 정격 안이다(3V3 ↔ 5V). 필요하면 레벨 변환·분압을 넣었다 |
| D6 | UART TX↔RX가 교차되어 있다. Enable 극성(High/Low)이 맞다 |
| D7 | LED 전류제한 저항, 분압 저항을 계산했고 근거를 회로도 주석으로 남겼다 |
| D8 | 외부 전원 입력(배터리, 어댑터)의 역전압 보호·퓨즈·TVS 필요 여부를 판단하고 결정을 적었다 |
| D9 | 보드 밖으로 나가는 데이터선의 ESD 보호 필요 여부를 판단했다 |
| D10 | 전원 레일마다 측정할 수 있는 지점(테스트 포인트나 노출 패드)이 있다 |
| D11 | 전원 예산: 레일마다 부하의 최대 전류 합이 레귤레이터·충전기·커넥터 정격 안이다. 모터·스피커·무선 송신 같은 피크 부하를 넣었다 |
| D12 | 유도성 부하(모터, 릴레이, 솔레노이드)에 환류 다이오드 또는 드라이버 내장 보호가 있다. 모터 노이즈가 MCU 전원으로 들어가지 않게 전원을 분리하거나 C를 두었다 |

## 메모: 자주 쓰는 값

모듈을 쓰면 대부분 모듈 안에 들어 있다. 칩을 직접 올릴 때 확인한다.

- **MCU 칩을 직접 올릴 때**: 제조사의 하드웨어 설계 가이드·회로도 체크리스트(예: Espressif, RP2040/RP2350, STM32 AN)를 먼저 찾아 따른다. 공통 항목은 전원 핀마다 0.1 µF와 입구 벌크 C, 무선 칩이면 송신 피크 전류에 맞춘 전원(수백 mA), Reset/EN 핀 RC(예: 10 kΩ + 1 µF, 띄우지 않음), 스트래핑·부트 핀 풀업/풀다운과 그 핀에 큰 C 금지, USB D+/D−에 22–33 Ω 직렬(칩 가까이), ADC 핀에 작은 C.
- **MCU 개발 보드·모듈을 쓸 때**: 위 항목은 대부분 모듈 안에 있다. 대신 모듈 핀 배치표에서 보드 LED·버튼이 달린 핀, 부트 핀, 입력 전용 핀을 확인하고 그 핀은 피한다.
- **I2C 풀업** (TI SLVA689): Rp(min) = (VDD − 0.4 V) / 3 mA, Rp(max) = tr / (0.8473 × Cb). tr은 표준 1000 ns, 고속 300 ns. 소형 보드는 보통 2.2–4.7 kΩ.
- **USB-C로 전원 받기**: CC1, CC2에 **각각** 5.1 kΩ 풀다운. 둘을 묶어 하나로 쓰면 e-marker 케이블에서 전원이 안 들어온다(Raspberry Pi 4의 실수).
- **세라믹 C**는 DC 바이어스로 용량이 줄어든다. 정격 전압에 여유를 둔다.
- **역전압 보호** 선택지: 쇼트키 다이오드(간단, 전압 강하) → P-MOSFET(손실 작음) → 이상 다이오드 컨트롤러(손실 최소, 부품 많음). TI SLVAE57.

## 출처

- Espressif 회로도 체크리스트(예): https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c3/schematic-checklist.html
- TI SLVA689 I2C 풀업: https://ti.com/document-viewer/lit/html/slva689
- TI SLVAE57 역전압 보호: https://ti.com/document-viewer/lit/html/SLVAE57
- USB-C Sink 설계: https://people.kernel.org/bleung/how-to-design-a-proper-usb-c-power-sink-hint-not-the-way-raspberry-pi-4
- azonenberg 회로도 체크리스트: https://github.com/azonenberg/pcb-checklist/blob/master/schematic-checklist.md
- Altium 회로도 리뷰 체크리스트: https://resources.altium.com/p/schematic-review-checklist
- CircuitLM 논문: https://arxiv.org/html/2601.04505v2
