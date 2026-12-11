# 부품 선정

사용자가 정한 규칙이다. 부품 데이터는 바뀌므로 **그때그때 검색**하고, 큰 부품 DB를 내려받아 두지 않는다.

## 규칙

1. **JLCPCB에 재고가 있는 부품**을 우선한다. 재고가 0이면 조립 주문이 막히거나 위탁 부품이 된다.
2. 후보가 여럿이면 **Basic → Preferred Extended → Extended** 순으로 고른다.
3. 같은 스펙이면 **더 싼 것**을 고른다.
4. 고른 부품의 **LCSC 번호(C 번호)를 회로도 부품 속성에 넣는다.** 부품을 놓거나 고친 뒤 속성이 남아 있는지 다시 읽는다(`api-pitfalls.md`).
5. 손으로 납땜하는 모듈(MCU 개발 보드, 충전·전원 모듈, 센서 브레이크아웃 등)은 이 규칙에서 빼고, 보고서에 "모듈, 직접 구매"로 적는다.

근거: JLCPCB 조립에서 Basic 부품은 기계에 미리 걸려 있어 추가 비용이 없다. Extended 부품은 작업자가 피더를 걸어야 해서 **부품 종류마다 로딩비 $3**가 붙는다. Preferred Extended는 Economic 조립에서 로딩비가 면제된다. 금액은 바뀌니 주문 화면에서 다시 확인한다.

## 검색 절차

```bash
python3 scripts/jlc_part_lookup.py "10k 0402"                 # 키워드
python3 scripts/jlc_part_lookup.py --category resistors --package 0402 --resistance 10k
```

1. 스크립트가 jlcsearch 공개 API(설치·키 없음)로 후보를 가져와 `재고>0 → Basic → Preferred → 가격` 순으로 정렬한다.
2. 고른 C 번호로 EasyEDA 라이브러리에서 부품을 찾는다: `eda.lib_Device.getByLcscIds(["C25744"])`.
3. 놓은 뒤 속성(`Supplier Part` 등)에 C 번호가 남았는지 다시 읽는다.
4. jlcsearch에 접속이 안 되면 JLCPCB 부품 페이지에서 재고·분류·가격을 직접 확인한다.
5. 회로도가 끝나면 `python3 scripts/bom_audit.py --pcb`로 전체를 한 번에 점검한다: C 번호 누락, 사용자 부품 번호(C99…, 모듈), 재고 0, Basic/Preferred/Extended 수와 예상 로딩비, SMD 양면 여부.

## 기본 선택 관례

- 수동 소자 크기: 기계 조립이면 0402·0603, 손납땜이면 0805 이상. 한 보드 안에서는 한 가지로 맞추면 Basic 부품을 고르기 쉽다.
- C 정격 전압은 걸리는 전압의 2배 이상(세라믹은 DC 바이어스로 용량이 준다), X5R/X7R을 쓴다. Y5V는 피한다.
- 레귤레이터·충전 IC는 데이터시트의 권장 회로와 부품 값을 그대로 쓰고, 바꾸면 이유를 적는다.
- 커넥터는 짝(케이블·상대 커넥터)이 쉽게 구해지는 표준 품목(JST PH/XH, 2.54 mm 헤더, USB-C 16핀 전원용)을 먼저 본다.

## 메모

- 부품 값은 살 수 있는 값으로: 저항은 E24, C는 E12 값을 먼저. 저항·C는 JLC Basic 목록에 흔한 값이 많아서, 위 규칙을 따르면 대개 자동으로 지켜진다.
- JLC 조립을 맡길 때만: 부품은 한 면에(Economic 조립은 한 면만 가능). 피두셜은 지름 1 mm 노출 구리, 마스크 열림 2 mm, 3개, 가장자리에서 3.35 mm 이상. 주문 전 JLCDFM이나 EasyEDA DFM으로 한 번 검사한다.
- **양면 조립·Standard 조립**: 양면에 SMD가 있거나, Economic에서 안 되는 부품(큰 BGA, 일부 커넥터)이 있으면 Standard 조립이 된다. 이때는 보드 가장자리에 **에지 레일**(보통 위아래 5 mm, 패널 공정용)과 레일 위 피두셜이 필요하다. 비용이 늘어나므로 먼저 한 면 배치로 되는지 본다(`bom_audit.py`의 한 면 조립 확인). 최신 조건은 JLCPCB 안내에서 확인한다.

## 출처

- JLCPCB PCBA FAQ (Basic/Extended/Preferred): https://jlcpcb.com/help/article/pcb-assembly-faqs
- JLCPCB 에지 레일·피두셜: https://jlcpcb.com/help/article/how-to-add-edge-rails-fiducials-for-pcb-assembly-order
- jlcsearch API: https://docs.tscircuit.com/web-apis/jlcsearch-api
