# Google Play 월별 수익 보고서: 세 열만 검토하기

이미 본인이 내려받은 Earnings 보고서의 **제공 행을 종류와 통화별로**
검토하는 수동 Excel/로컬 스프레드시트 실습입니다. 원본을 AI에 전달할 필요가
없습니다. 한 번만 확인한다면 피벗 테이블이 가장 간단합니다. 월별로 같은
양식을 사용해도 실제 지급 예정액, 세무, 정산 적정성은 계산하지 않습니다.
새 자동 수집·CSV 처리 프로그램이나 계정 연결은 제공하지 않습니다.

## 1. 출처 확인

2026-12-30 (KST) 확인한 Google 공식 [월별 보고서 안내(한국어)](https://support.google.com/googleplay/android-developer/answer/6135870?hl=ko),
[영문 열 설명](https://support.google.com/googleplay/android-developer/answer/6135870?hl=en),
[수익 보고서 사용 안내](https://support.google.com/googleplay/android-developer/answer/2482017?hl=ko)를
참고합니다. 실제 계정에서 현재 보고서의 종류와 적용 범위를 먼저 확인하세요.

- Earnings는 이전 달의 거래 유형별 원래 금액과 변환된 금액을 제공하며,
  한 거래에 여러 종류의 행이 있을 수 있습니다. 명세서 월과 행의 거래 날짜가
  다를 수 있고 Google이 별도의 조정 파일을 제공할 수도 있습니다. 월별 원본과
  조정 전용 원본을 구분하고 거래 날짜만으로 보고서 월을 만들지 않습니다.
- Estimated sales는 세금·Google 수수료를 차감하기 전 구매자 통화 금액으로,
  지급 통화로 변환되지 않은 분석 자료입니다. Google의 Invoice billing,
  Korean Play balance funded 보고서 역시 별도입니다. 이 문서는 판매자 통화
  금액을 포함하는 Earnings만 대상으로 합니다.
- 재무 보고서는 여러 앱을 포함할 수 있습니다. 선택한 실제 보고서 범위만
  비교하며, 동일 금액 행을 같은 주문이라고 추정하거나 중복으로 제거하지
  않습니다. 행 개수는 주문·구매자 수가 아닙니다.
- Google은 CSV 열 구성이 바뀔 수 있음을 안내합니다. 아래 영문 이름을
  실제 보고서에서 직접 확인하고, 다른 열 이름을 임의로 연결하지 않습니다.

## 2. 실제 원본 대신 열 세 개만 준비

1. 원본은 본인이 권한을 가진 비공개 로컬 위치에 그대로 보존합니다. 실제
   보고서의 종류, 보고서 월, 선택한 범위는 개인 기록에 따로 남깁니다. 여러
   파일을 임의로 병합하지 않습니다.
2. Excel 등 로컬 스프레드시트에서 새 비공개 시트를 만들고 다음 세 열의
   **값만** 복사합니다. 열 이름은 영문 원래 이름 그대로 둡니다.

| 영문 열 이름 | 수동 검토 범위 |
| --- | --- |
| `Transaction Type` | 보고서에 실제 기록된 거래 유형 |
| `Merchant Currency` | 해당 행의 판매자 통화 코드 |
| `Amount (Merchant Currency)` | 해당 행에 기록된 판매자 통화 금액(부호와 소수 그대로) |

3. 원본의 `Description`에는 주문 ID가 포함될 수 있습니다. 그 열과 앱·상품
   식별자, 구매자 위치, 계정·프로모션 정보, 구매자 통화·환율, 날짜/시간 등
   나머지 모든 열을 **복사하지 않습니다**. 새 시트에는 다른 원본 시트,
   숨은 열, 링크, 수식, 원본 파일을 첨부하지 않습니다. 더 필요한 정보는
   비공개 원자료에서 사람이 확인합니다.
4. 세 열 사본도 실제 재무 정보입니다. 공개 저장소·채팅에 원본이나 실제
   투영 파일을 올리지 마세요. AI/회계 담당자에게 전달해야 한다면 승인된
   범위 내에서 필요한 집계만 검토해 공유합니다. 진위를 확인하는 도구는
   아닙니다. 단발 검사라면 로컬 피벗에서 바로 확인하고 별도 CSV 저장이
   필요 없습니다. 반복 작업에서만 같은 세 열로 새 비공개 UTF-8 CSV를
   보관할 수 있습니다.

열 이름 중복/누락, 추가 열, 빈 셀, 복사 범위 누락, 해석하기 어려운 금액이
있다면 중단하고 실제 출처를 확인합니다. 예를 들어 `Description`이 추가된
파일은 원본으로 취급해 공유하지 않습니다. `1,000`, `20,50`, `1e3`, `NaN`
등을 예시의 소수 표기로 임의 변환하지 않습니다. 실제 지역 설정이나 원본
표기와 대조하며, 잘 모르겠으면 수치를 비워 둔 미해결 상태로 기록하고 집계
완료라고 보고하지 않습니다. 0으로 바꾸거나 반올림해서 맞추지 않습니다.
Excel 숫자의 정밀도는 유효숫자 15자리까지입니다.
[Microsoft 정밀도 안내](https://support.microsoft.com/en-us/excel/change-formula-recalculation-iteration-or-precision-in-excel)에
따라 원래 금액을 텍스트로 보존해 숫자 변환 후 모든 자리·소수·부호를 대조하세요.
'표시된 정밀도' 옵션은 저장 값을 영구적으로 바꾸므로 사용하지 않습니다.
개별 값이나 합계의 정확한 정밀도가 확인되지 않으면 원본 보존 후 미해결로
남기며, 피벗에서 보이는 숫자를 실제 금액으로 확정하거나 추정하지 않습니다.

## 3. 피벗 테이블: 유형과 통화 분리

- 피벗 필드의 행 영역에 `Merchant Currency`와 `Transaction Type`을 놓고,
  값 영역에 `Transaction Type`의 개수(Count)와
  `Amount (Merchant Currency)`의 합계(Sum)를 놓습니다. 원본 금액이 정확히
  숫자로 인식됐는지(특히 소수점과 부호) 확인한 후 집계합니다.
- 각 통화의 유형별 행만 표시합니다. 혼합 통화 합산과 유형을 합친 순액
  오해를 피하도록 자동 총합계와 소계를 모두 끕니다. 환율 적용, 순수익이나
  지급액, 수수료율·세금 계산은 하지 않습니다.
- 영문 Earnings 열 설명에 제시된 유형은 `Charge`, `Google fee`, `Tax`,
  `Charge refund`, `Google fee refund`, `Charge rebill`, `Tax rebill`,
  `Google fee rebill`, `Adjustment`입니다. 실제 보고서에 다른 값이 있으면
  누락하거나 이미 아는 이름으로 바꾸지 않습니다. 실제 값을 본인 원자료에
  보존하고 통화별로 해당 행 수와 금액을 따로 검토합니다. 아래 표의
  `UNKNOWN_REVIEW`는 합성 미확인 집계에만 쓰는 표시이며 Google의 유형
  이름이 아닙니다. 실제 파일의 행 이름을 강제로 변경하지 않습니다.
- 보고서에 없는 유형을 실제 0으로 기록하지 말고, 빠진 유형과 실제 0인
  제공 행을 구분합니다. 파일을 처음 보는 사람에게는 해석 불가/미확인 행이
  남았는지 명확히 알립니다.

## 4. 합성 실습: 16행 → 11개 집계 항목

[다운로드해서 로컬에서 열 수 있는 합성 CSV](../assets/play-earnings-projection-demo.csv)는
공식 열 이름만 빌린 **가상 데이터**입니다. 실제 보고서, 결제, 세금 또는
개발자 수익이 아닙니다. KRW와 USD를 의도적으로 섞고, 같은 금액의 반복
행, 0 금액, 소수와 미확인 유형을 넣었습니다. 아래는 각 유형과 통화의
개별 합산 결과입니다. 원래 부호는 그대로이고 어떤 통화도 환산하지 않습니다.

| 통화 | 유형 또는 검토 표시 | 제공 행 수 | 제공 금액 합계 |
| --- | --- | ---: | ---: |
| KRW | Charge | 2 | 20000.00 |
| KRW | Charge refund | 2 | -2500.00 |
| KRW | Google fee | 2 | -3000.00 |
| KRW | Google fee refund | 1 | 300.00 |
| KRW | Tax | 1 | -100.00 |
| KRW | Charge rebill | 1 | 2000.00 |
| KRW | Tax rebill | 1 | 0.00 |
| KRW | Adjustment | 2 | 10.00 |
| KRW | UNKNOWN_REVIEW | 1 | -25.50 |
| USD | Charge | 2 | 18.00 |
| USD | Charge refund | 1 | -2.34 |

합성 파일의 실제 미확인 라벨은 알려진 유형이 아닌 `Unknown synthetic type`입니다.
이를 버리지 않고 위처럼 검토 항목 1개/금액 -25.50으로 표시합니다.
KRW 조정의 20.50과 -10.50은 임의 원 단위 반올림 없이 10.00입니다.
KRW Tax rebill은 실제 0 값이 제공된 행 1개인 반면, Google fee rebill은
합성 파일에 제공 행이 없어 표에 만들지 않았습니다. 16행이 모두 위
11개 집계 항목에 포함되지만 이를 결제 건수나 정산 검증이라고 부르지 않습니다.

## 5. 정산 명세서와 입금은 별도 대조

이 표에서 기존 [정산 대조 도구](payout-reconciliation.md)의
`expected_net_krw`를 자동 생성하지 않습니다. 해당 도구 입력에는 실제 지급
명세서에서 사람이 직접 골라 확인한 양수 원 단위 KRW 비교 기대액과, 실제로
관측하여 연결한 입금 금액만 기록합니다. 수익 보고서의 유형별 금액을 더한
값, 혼합 통화, 조정 또는 추정 금액을 곧바로 지급 기대액에 넣지 마세요.
필요한 시간대/자료 범위 및 정산·회계 검토는 사람이 실제 자료에서 확인합니다.

**English:** This is a manual, local three-column worksheet for reviewing one
explicit Earnings report scope. Group supplied signed amounts by exact
transaction kind and merchant currency; retain unknowns for review. The
synthetic CSV and expected table are not a store report, a payment statement
or financial advice. No account access, automatic file import, exchange-rate,
fee-rate, tax, payout calculation, or external action is performed.
