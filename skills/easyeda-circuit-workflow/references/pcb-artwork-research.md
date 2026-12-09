# PCB 아트웍 방식 조사 (배선·실크)

2026-12-10. AI_ChatBot_Board 배선 v2 리뷰("핀에서 애매한 각도로 나온다, 실크가 외곽선과 겹쳐 안 읽힌다, 연결부가 애매하다")를 계기로 조사했다.
출처는 반도체 회사 문서, EDA 회사·PCB 업체 가이드, 오픈소스 하드웨어 회사 자료다. IPC 원문은 유료라 직접 보지 못했고, 블로그가 IPC를 인용한 부분은 "확인 안 됨"으로 표시했다.

## 1. 결론 먼저: 이 보드에서 바꿀 것

| # | 지금 문제 | 바꿀 방식 | 근거 |
|---|---|---|---|
| A | 핀에서 바로 대각선으로 나감 (MIC1 SD 핀 등) | **핀에서는 0°/90°로 곧게 먼저 빠지고**, 패드 가장자리에서 일정 거리(≈ 핀 간격의 절반, 1 mm) 뒤에 처음 꺾는다 | Altium SMD Entry / SMD-to-Corner 규칙: 패드 중심에서 곧게 나와 최소 거리 뒤 첫 꺾임 |
| B | 격자 라우터가 만든 잔 꺾임·지그재그 | 사람이 정한 **경로 계획(채널)** 대로 긴 직선 + 45° 꺾임 1~2회. 같은 방향으로 가는 선은 **나란히 같은 간격**으로 묶는다(버스처럼) | SparkFun·Autodesk: 직선 + 45°, 불필요한 꺾임·루프 제거 |
| C | 양면에 선이 섞여 GND 면이 조각남 | **윗면에 신호를 주로**, 아랫면은 GND 면 위주. 아랫면 선은 짧은 건너뛰기(hop)만. 굳이 양면을 쓰면 윗면 가로·아랫면 세로처럼 방향을 나눈다 | Altium·MIT·Microchip 2층 보드 가이드 |
| D | 선이 패드를 관통하거나 핀 사이로 지나감 | 핀 사이 통과 금지(어쩔 수 없을 때만 1개, 중앙으로). 신호가 패드를 "지나쳐" 가지 말고 패드로 **가지를 쳐서** 들어간다 | SparkFun 포럼, 리뷰 지적 |
| E | Designator가 부품 외곽선·다른 실크와 겹침 | 부품 **외곽선 실크 밖**, 패드·비아·다른 글자와 겹치지 않게. 읽는 방향은 **두 가지만(0°, 90°)** | Cadence·JLCPCB·Altium 실크 가이드 |
| F | 모듈 이름·핀 이름 표시가 약함 | 커넥터·헤더에는 **핀 이름**, 모듈에는 이름, 배터리에는 +/−, 보드 이름·버전 1곳 | Adafruit·Hackaday·DigiKey |
| G | 티어드롭 없음 | 스루홀 핀·비아에 티어드롭(이 보드는 고속 신호가 없어 부작용 없음) | IPC-2221A 권장(인용 자료 기준), Altium |

## 2. 반도체 회사 문서

### Espressif — ESP32-C3 하드웨어 설계 가이드 (PCB Layout Design)
- 4층을 권장하지만 2층도 허용. 2층이면 **신호와 부품은 윗면, 아랫면은 GND**.
- RF, 크리스털, 칩 아래는 GND 면을 끊지 않는다. (이 보드는 SuperMini 모듈이라 해당 부분은 모듈 안에 있다. 모듈 안테나 아래·앞쪽에는 구리·부품을 두지 않는 것이 공통 권장.)
- 다른 칩 가이드(C2)는 UART 같은 신호선을 GND 구리로 감싸고 GND 비아로 꿰매라고 한다.

### TI
- SLVA959 (스위칭 전원 레이아웃 모범 사례): 큰 전류 경로 부품을 먼저 배치·배선, 조용한 곳에 제어부, GND는 안정된 기준이 되게.
- 2층 보드 관련 TI 데이터시트 레이아웃 항목: 디커플링 C는 윗면에, 비아 없이 연결. 느린 제어 신호는 아랫면·비아 허용.
- 클래스 D 앰프 노트(SLAA896 등): 스위칭 노드(스피커 출력) 면적을 작게, 전원 핀 → 디커플링 → GND 경로를 짧고 굵게.

### Analog Devices (MAX98357A 제조사)
- MAX98357A는 필터 없이 스피커를 바로 구동(filterless). 출력선(OUTP/OUTN)은 짧게, 서로 나란히.
- "Staying Well Grounded"(Analog Dialogue): 별 모양 접지(star ground)보다 **끊기지 않은 GND 면**이 현실적이다.
- 이 보드는 앰프가 모듈(M1)이므로 우리가 그리는 것은 VIN·GND·I2S 3선. VIN과 GND는 나란히 짧게, 앰프 GND 귀환이 MCU 쪽 GND 경로를 지나가지 않게 한다.

### TDK InvenSense — INMP441
- 데이터시트에 PCB 설계 항목이 있지만 칩 랜드 패턴 이야기다(우리는 모듈 사용).
- 평가 보드는 0.1 µF 바이패스 C 하나만 둔다. I2S 선은 짧게, 스위칭·클럭 노이즈에서 멀게(3자 자료).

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
- 고속·임피던스 제어 선에서는 임피던스가 바뀌니 주의. 이 보드는 해당 없음 → **모든 스루홀 핀과 비아에 넣는다**.

## 6. 이 보드에 적용할 배선 계획 (다음 단계 제안)

격자 자동 라우터는 연결은 되지만 모양이 사람 손 배선처럼 정돈되지 않는다. 다음처럼 바꾸는 것을 제안한다.
1. **경로 계획을 먼저 정한다**: 넷마다 "어느 핀에서 어느 방향으로 나와 어느 통로로 간다"를 표로 적고, 그 통로(채널)를 지나는 선들을 나란히 묶는다.
2. 핀 출구는 0°/90° 직선으로 1 mm 이상, 그다음 45° 꺾임. 한 선의 꺾임은 2~3회 이하.
3. 윗면 신호 위주, 아랫면은 GND 면 + 짧은 건너뛰기. 아랫면 SMD(C1, D1, R1, R2, C2, C3)는 짧은 아랫면 선만.
4. 전원(BAT, VSYS)은 최단 경로로 먼저, 앰프 VIN–GND는 나란히.
5. 실크는 마지막에: Designator는 외곽선 밖 0°/90°, 헤더에 핀 이름, 모듈 이름, 배터리 +/−, 보드 이름·버전.
6. 티어드롭은 EasyEDA 메뉴(Tools → Teardrop)로 마지막에.

## 출처

- Espressif ESP32-C3 PCB Layout Design: https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c3/pcb-layout-design.html
- Espressif ESP32-C2 PCB Layout Design: https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c2/pcb-layout-design.html
- TI SLVA959B 레이아웃 모범 사례: https://www.ti.com/document-viewer/lit/html/SLVA959B/GUID-6DD955E8-D335-46E1-8D60-031CDD9B0408
- TI SLAA896 (클래스 D 레이아웃): https://ti.com/lit/pdf/slaa896
- ADI MAX98357A: https://www.analog.com/en/products/max98357a.html
- ADI Staying Well Grounded: https://www.analog.com/en/resources/analog-dialogue/articles/staying-well-grounded.html
- TDK INMP441: https://invensense.tdk.com/digital/inmp441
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
