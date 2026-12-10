# PCB 아트웍 관례 조사 (배선·실크)

`pcb-rules.md`의 근거 자료다. 출처는 반도체 회사 문서, EDA 회사·PCB 업체 가이드, 오픈소스 하드웨어 회사 자료다. IPC 원문은 유료라 직접 보지 못했고, 블로그가 IPC를 인용한 부분은 "확인 안 됨"으로 표시했다.

## 1. 요약: 사람이 손으로 그린 것처럼 보이는 아트웍

| # | 흔한 문제 | 관례 | 근거 |
|---|---|---|---|
| A | 핀에서 바로 대각선으로 나감 | SMD 핀에서는 0°/90°로 곧게 먼저 빠지고, 패드 가장자리에서 약 1 mm 뒤에 처음 꺾는다(스루홀은 예외) | Altium SMD Entry / SMD-to-Corner 규칙 |
| B | 자동 라우터의 잔 꺾임·지그재그 | **경로 계획(채널)** 대로 긴 직선 + 45° 꺾임 1~2회. 같은 방향 선은 **나란히 같은 간격**으로 묶는다(버스처럼) | SparkFun·Autodesk |
| C | 양면에 선이 섞여 GND 면이 조각남 | 신호는 한 면에, 다른 면은 GND 면 위주. 반대면 선은 짧은 건너뛰기만. 굳이 양면을 쓰면 윗면 가로·아랫면 세로처럼 방향을 나눈다 | Altium·MIT·Microchip 2층 가이드 |
| D | 선이 패드를 스쳐 지나감 | 패드로 **가지를 쳐서** 들어간다. 핀 사이 통과는 간격이 충분할 때만 | SparkFun 포럼 |
| E | Designator가 외곽선·다른 실크와 겹침 | 부품 **외곽선 실크 밖**, 패드·비아·다른 글자와 겹치지 않게. 읽는 방향은 한두 가지(0°, 90°)로 | Cadence·JLCPCB·Altium |
| F | 모듈 이름·핀 이름 표시가 없음 | 커넥터·헤더에 **핀 이름**, 모듈에 이름, 전원에 +/−, 보드 이름·버전 1곳 | Adafruit·Hackaday·DigiKey |
| G | 티어드롭 없음 | 스루홀 핀·비아에 티어드롭(고속 신호가 없는 보드는 부작용 없음) | IPC-2221A 권장(인용 자료 기준), Altium |

## 2. 반도체 회사 문서

### Espressif — 무선 MCU 하드웨어 설계 가이드 (PCB Layout Design)
- 4층을 권장하지만 2층도 허용. 2층이면 **신호와 부품은 한 면, 다른 면은 GND**.
- RF, 크리스털, 칩 아래는 GND 면을 끊지 않는다. 모듈을 쓰면 이 부분은 모듈 안에 있다. 모듈 안테나 아래·앞쪽에는 구리·부품을 두지 않는 것이 공통 권장이다.
- UART 같은 신호선을 GND 구리로 감싸고 GND 비아로 꿰매라고 권한다.

### TI
- SLVA959 (스위칭 전원 레이아웃 모범 사례): 큰 전류 경로 부품을 먼저 배치·배선, 조용한 곳에 제어부, GND는 안정된 기준이 되게.
- 2층 보드 레이아웃 공통: 디커플링 C는 IC와 같은 면에, 비아 없이 연결. 느린 제어 신호는 반대면·비아 허용.
- 클래스 D 앰프(SLAA896 등): 스위칭 노드(스피커 출력) 면적을 작게, 전원 핀 → 디커플링 → GND 경로를 짧고 굵게.

### Analog Devices
- 필터 없는(filterless) 클래스 D 앰프 출력선은 짧게, +/− 두 선을 서로 나란히.
- "Staying Well Grounded"(Analog Dialogue): 별 모양 접지(star ground)보다 **끊기지 않은 GND 면**이 현실적이다.
- 앰프·모터 드라이버처럼 큰 전류를 쓰는 부하는 전원과 GND를 나란히 짧게 잇고, 그 GND 귀환 전류가 MCU·아날로그 쪽 GND 경로를 지나가지 않게 한다.

### 디지털 MEMS 마이크 (I2S/PDM)
- 평가 보드는 대개 0.1 µF 바이패스 C 하나만 둔다. 데이터·클럭 선은 짧게, 스위칭·클럭 노이즈에서 멀게.

## 3. 유명 보드·오픈소스 하드웨어 회사의 모양

- **SparkFun** (EAGLE 가이드, "According to Pete"): 선은 직선 + 45° 꺾임, 90° 금지, T 분기는 허용. 제조 최소값으로 설계하지 않는다. **배치가 아트웍 품질을 결정**한다. GND 면을 쓴다. 비아는 실크 글자 위에 두지 말고, 비아는 솔더마스크로 덮는다(tenting).
- **Adafruit Feather 계열**: 헤더 옆에 **핀 이름을 실크로** 크게, 양쪽 면 모두. 극성·1번 핀은 삼각형 표시. 보드 이름 로고. 작은 부품 Designator는 생략하거나 작게 두고, 사람이 읽어야 하는 정보(핀 이름, 극성)를 우선한다.
- **Hackaday "도움이 되는 PCB 만들기"**: 모든 커넥터에 핀 배치를 실크로, 접근하는 모든 면에. 보드 버전 번호를 1곳에.
- 공통 모양: 같은 방향으로 가는 신호는 **평행한 다발**로 나란히, 꺾이는 곳도 함께 45°로 꺾는다. 핀 열에서 나오는 선은 **핀과 직각으로 짧게 나온 뒤** 다발에 합류한다.

## 4. 실크 배치 관례

| 항목 | 권장 | 출처 |
|---|---|---|
| 위치 | 부품 가까이, **부품 몸체 아래·외곽선 위가 아닌 곳**. 납땜 후에도 보이게 | Cadence 체크리스트, JLCPCB, Flux |
| 겹침 | 패드·솔더 영역과 절대 겹치지 않게. 비아 위도 피함(0.4 mm 넘는 열린 비아는 잉크가 빠짐) | DigiKey, Hackaday.io, SparkFun |
| 읽는 방향 | **두 방향만**: 왼→오(0°), 아래→위(90°). 뒤집힘·거울 금지(아랫면은 제조 후 바르게 읽히도록 거울로 그림) | JLCPCB, AtlasPCB(IPC-7351 인용, 확인 안 됨) |
| 크기 | 높이 ≥ 1.0 mm (0.035 inch 이상, 권장 0.05 inch), 선 굵기 ≥ 0.15 mm | Hackaday.io, VSE |
| 시점 | 배치·배선이 끝난 뒤 마지막에 정리 | Hackaday.io |
| 내용 | Designator, 극성·1번 핀, 커넥터 핀 이름, 보드 이름·버전 | DigiKey, Adafruit, Hackaday |

## 5. 티어드롭

- 패드·비아와 선이 만나는 곳을 넓혀 드릴 어긋남(breakout) 때 연결이 끊기지 않게 한다. 기계적 응력에도 강해진다.
- IPC-2221A가 신뢰성 방법으로 권한다(Altium·PCBWay 인용).
- 고속·임피던스 제어 선에서는 임피던스가 바뀌니 주의. 고속 신호가 없는 보드는 **모든 스루홀 핀과 비아에 넣는다**.

## 출처

- Espressif PCB Layout Design (ESP32-C3 예): https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c3/pcb-layout-design.html
- Espressif PCB Layout Design (ESP32-C2 예): https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c2/pcb-layout-design.html
- TI SLVA959B 레이아웃 모범 사례: https://www.ti.com/document-viewer/lit/html/SLVA959B/GUID-6DD955E8-D335-46E1-8D60-031CDD9B0408
- TI SLAA896 (클래스 D 레이아웃): https://ti.com/lit/pdf/slaa896
- ADI Staying Well Grounded: https://www.analog.com/en/resources/analog-dialogue/articles/staying-well-grounded.html
- Altium SMD Entry 규칙: https://altium.com/documentation/altium-designer/pcb-smt-rule-smd-entry
- Altium 2층 GND 면: https://resources.altium.com/p/understanding-ground-planes-your-two-layer-pcb
- MIT PCB 수업 자료: https://pcb.mit.edu/lectures/recitations/IAP2026PCBClassRecitation05.pdf
- Microchip 2층 보드: https://onlinedocs.microchip.com/oxy/GUID-52972CAB-8C1D-44E1-99A1-4899C2769960-en-US-2/GUID-FCA6F4C8-473A-497F-A0AE-42F4DEE9B54F.html
- SparkFun According to Pete: https://sparkfun.com/news/1248
- SparkFun Better PCBs in Eagle: https://sparkfun.com/tutorials/115
- DigiKey PCB Best Practices: https://www.digikey.com/en/resources/design-tools/pcb-best-practices
- Adafruit Feather RP2040 핀 배치: https://learn.adafruit.com/adafruit-feather-rp2040/pinouts
- Hackaday 도움이 되는 PCB: https://hackaday.com/2023/05/09/share-your-projects-making-helpful-pcbs
- Cadence 실크 가이드: https://resources.pcb.cadence.com/blog/2022-essential-pcb-silkscreen-guidelines-for-layout
- JLCPCB 레퍼런스 디자이네이터: https://jlcpcb.com/blog/pcb-reference-designators
- Altium 실크 가이드: https://resources.altium.com/p/your-guide-pcb-silkscreen
- Altium 티어드롭: https://resources.altium.com/p/how-to-increase-design-yield-quality-with-teardrops
- Altium 배선과 납땜 접합: https://resources.altium.com/p/pcb-cad-design-for-manufacturing-guidelines-how-trace-routing-can-affect-solder-joints
