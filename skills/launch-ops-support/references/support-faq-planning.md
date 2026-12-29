# 비식별 지원 범주 집계와 한국어 FAQ 검토 계획

1인 개발자는 출시 이후 반복되는 문의를 바탕으로 실제 FAQ 또는
지원 문서의 어떤 부분을 검토할지 정할 수 있습니다. 이 도구는
앱·게임의 **한 버전과 한 타깃, 사용자가 지정한 날짜 범위**의
비식별 범주별 문의 집계와 사람이 선언한 FAQ 상태만 사용합니다.
출시 전 [운영 체크리스트](../../../docs/LAUNCH_CHECKLIST.md)나
[산출물 지문 기록](artifact-fingerprint.md)과 달리 출시 이후
지원 문의에 대한 **내부 검토와 FAQ 조사 초안**을 정리합니다.

실제 고객 메시지 및 티켓, 원문 로그, 이메일, 이용자·계정·거래
식별자, 개인 정보, 결제 정보, 비밀번호, 자유 텍스트 또는 파일
경로 목록은 입력하지 않습니다. 도구는 문의 수집·분류·중복 제거,
고객 답변 생성·발송, 실제 조회·정책 검증·게시를 하지 않습니다.

## 1. 사람의 준비

- 실제로 검토할 앱/버전/Android 또는 iOS 하나를 선택합니다.
  같은 기간의 문의를 한 범주씩 중복 없이 직접 분류하고,
  제공할 집계 문의 건수와 그중 미해결 건수를 기록합니다.
  도구는 unique 고객 수, 발생 빈도·비율, 실제 타깃이나
  미해결 상태의 진위, 누락 및 중복 제거를 검증하지 않습니다.
- 문의 범주를 지정하고, 현재 실제 FAQ 여부에 대해 사람의 상태 선언을
  남깁니다: unknown(미확인), missing(작성 필요), draft(초안 단계),
  published(공개되었다고 선언). 도구는 게시 여부, 내용의 정확성 또는
  실제 문의 해결과의 관계를 확인하지 않습니다.
- 모르는 범주 집계를 임의의 0으로 채우지 않습니다. 실제로 집계한
  범주에 문의 0건이 확인된 경우에만 0으로 선언합니다.
  제공하지 않은 범주는 결과에 별도 목록으로 나옵니다.

## 2. 합성 예제

저장소 루트에서 Python 3.11+ 표준 라이브러리를 사용합니다.
[검토 필요 가상 입력](../assets/support-faq-input.json)과
[검토 항목 없는 가상 입력](../assets/support-faq-no-review.json)은
실제 앱·고객·문의 이력 또는 공개 FAQ 증빙이 아닙니다.

```sh
python -B skills/launch-ops-support/scripts/plan_support_faq.py --input skills/launch-ops-support/assets/support-faq-input.json
python -B skills/launch-ops-support/scripts/plan_support_faq.py --input skills/launch-ops-support/assets/support-faq-input.json --output json
python -B skills/launch-ops-support/scripts/plan_support_faq.py --input skills/launch-ops-support/assets/support-faq-no-review.json --output json
```

실제 첫 예제 출력의 첫 세 줄:

```text
한국어 지원 FAQ 검토 계획: review_required
orbit-garden / ios / v0.1.0 | Asia/Seoul 2027-01-04 ~ 2027-01-10
제공 범주 7/12 (미제공 5) | 제공 문의 40 | 미해결 13 | 검토 항목 5
```

| 제공 범주 | 문의 | 미해결 | FAQ 선언 | 검토 큐 |
| --- | ---: | ---: | --- | --- |
| game-progress | 8 | 6 | published | 미해결 검토 |
| startup-crash | 12 | 4 | missing | FAQ 초안, 미해결 검토 |
| purchase-billing | 6 | 2 | unknown | FAQ 상태 확인, 미해결 검토 |
| privacy-request | 1 | 1 | draft | FAQ 초안 검토, 미해결 검토 |
| data-loss | 3 | 0 | draft | FAQ 초안 검토 |
| feature-howto | 10 | 0 | published | 이 조건의 검토 큐 없음 |
| accessibility | 0 | 0 | unknown | 관측 문의 없음, 미확인 상태 그대로 |

첫 다섯 행이 검토 큐에 이 순서로 놓입니다. 문의 미제공 범주에는
가짜 0이 생성되지 않습니다. 첫 예시는 종료 1, 두 번째 가상 예시는
제공 범주 2/12, 문의 5건, 미해결 0건, 검토 항목 0건으로 종료 0입니다.
두 경우 모두 실제 문의·FAQ·정책 검증이나 지원 완료 판단이 아닙니다.

## 3. 입력 계약

64 KiB 이하의 BOM 없는 UTF-8 JSON 정규 파일 하나를 명시합니다.
모든 객체의 정확한 키 집합만 허용합니다. 중복 JSON 키, 추가 필드,
음수·음의 0·소수·지수 숫자·NaN/Infinity 및 숫자 대신 불리언 또는
문자열은 거부합니다.

| 항목 | 규칙 |
| --- | --- |
| `schema_version` | 정수 1 |
| `release` | `app`, `target`, `version`만 |
| `release.app` | 비식별 로컬 앱 slug: 1~63자의 lowercase ASCII (문자로 시작, 영문·숫자·단일 하이픈) |
| `release.target` | `android` 또는 `ios` |
| `release.version` | X.Y.Z, 구성 요소마다 선행 0 없는 숫자 1~9자리(0 허용) |
| `window` | `timezone` = `Asia/Seoul`, `start_date`, `end_date` |
| 날짜 | 실제 YYYY-MM-DD (1900~9999년), 양 끝 포함 1~31일 |
| `rows` | 0~12개, 같은 범주 중복 없음 |
| `rows[].category` | 아래 고정 범주 ID 중 하나 |
| `rows[].inquiry_count` | 사용자가 비식별 집계한 정수 0~1,000,000,000 |
| `rows[].unresolved_count` | 같은 문의 집계 중 미해결 정수 0~inquiry_count |
| `rows[].faq_state` | `unknown`, `missing`, `draft`, `published` 중 하나 |

날짜는 한국 현지 날짜만 의미합니다. 시각 변환, 실제 오늘 날짜, 배포일,
앱 설치·서비스 이용 이력을 확인하지 않습니다. 기간·버전·타깃이 다른
자료를 사용자가 같은 입력으로 합치지 않습니다.

| 범주 | 내부 지원 주제 |
| --- | --- |
| `startup-crash` | 시작 실패, 갑작스러운 종료 |
| `performance` | 느린 동작, 응답 지연 |
| `sync` | 동기화/오프라인 표시 |
| `data-loss` | 저장 기록이 보이지 않음 |
| `game-progress` | 진행·저장·보상 표시 |
| `purchase-billing` | 결제·구매 표시·공식 절차 문의 |
| `account-access` | 계정 접근 안내 |
| `privacy-request` | 개인정보 관련 공식 경로 문의 |
| `accessibility` | 화면/동작 접근성 |
| `feature-howto` | 기능 사용 방법 |
| `bug-other` | 위에 분류되지 않은 동작 오류 |
| `other` | 그 외 아직 명확히 분류하지 않은 문의 |

이 범주는 내부 편집 분류에 불과하며 서비스 정책, 심각도, 사고 분류,
의무적 통지 또는 응답 기한(SLA)을 뜻하지 않습니다.

## 4. 검토 큐 및 내부 FAQ 조사 초안

제공 문의가 양수일 때만 FAQ 선언 상태에 따른 다음 이유를 추가합니다.

- unknown: `faq_status_unknown` (실제 상태를 사람이 확인)
- missing: `faq_draft_needed` (FAQ 조사/초안 필요)
- draft: `faq_draft_review_needed` (실제 안내 전 초안 검토)
- published: FAQ 부족을 자동으로 판정하지 않습니다.

미해결 건수가 양수이면 `unresolved_intake_review`를 별도로 추가합니다.
이유가 하나 이상이면 해당 범주가 내부 검토 큐에 들어갑니다.
정렬은 미해결 건수 내림차순, 제공 문의 건수 내림차순, 범주 ASCII
오름차순입니다. 이 순서는 사용자 선언 집계의 작업 정리용이며
심각도·긴급성·해결 가능성·승인·SLA 또는 실제 대응 우선순위를
판정하지 않습니다. 사람이 실제 상황을 확인하고 조정합니다.

큐의 각 항목에는 해당 범주의 고정 한국어 **내부 FAQ 질문**, 재현 및
안내에 필요한 최소 비식별 확인 항목, 사람이 답변 전에 확인할 사실,
요구하거나 실행하지 않아야 할 항목이 포함됩니다. 실제 고객 답변문,
개인별 진단, 기존 FAQ 내용 복제, 사용자 제공 텍스트 또는 외부 문의는
생성하지 않습니다.

`manual_sensitive_route`는 결제·계정·개인정보·데이터 분실의
사람 확인 범위를 알려 주는 고정 cue입니다. 큐 순서나 심각도에
영향을 주지 않으며 그 범주의 발생/해결/위반을 판단하지 않습니다.
해당 이슈를 실제로 다룰 때 권한 있는 사람이 확인할 공식 채널·정책,
영향/승인을 먼저 검토합니다. 실제 환불, 보상, 복구, 삭제, 제출,
계정 변경, 사용자 연락, 고객 답변 발송 및 확정 처리 기한 약속은
수행하지 않습니다. 입력으로 개인 정보, 비밀번호 및 인증 정보,
실제 거래/계정 ID, 개인 로그나 원본 스크린샷을 받지 않습니다.

## 5. 출력 계약

JSON의 `schema_version=1`, `scope=local_declared_support_faq_planning`,
`data_verified=false`, `publication_approved=false`,
`external_actions_performed=false`는 고정입니다.

- `release` 및 `window`: 사용자가 선언한 범위.
- `summary`: 지원 가능한 범주 수, 제공/미제공 범주 수,
  양수 문의가 있는 범주 수, 제공 문의/미해결의 정수 합계와 검토 큐 수.
  미제공 범위 밖의 실제 전체 문의 건수가 아닙니다.
- `provided_categories`: 제공된 범주만 ASCII ID 오름차순, 선언된
  문의/미해결 건수/FAQ 상태, `manual_sensitive_route`와
  `review_reasons` 목록. `unreported_categories`: 미제공 범주 ID만.
- `review_queue`: 위의 정렬 기준으로 검토 범주당 한 행, 동일
  범주 메타데이터와 `internal_intake_outline`(고정 question_ko,
  minimum_non_sensitive_context_ko, verify_before_answer_ko,
  do_not_collect_or_execute_ko). 입력에 없는 자유 텍스트나 원본 문의는
  추가하지 않습니다. 입력 순서에 관계없이 동일한 출력입니다.

| 종료 코드 | 의미 |
| --- | --- |
| 0 | 제공한 양수 문의가 있고 검토 조건의 큐 없음 (`no_declared_review_items`), 실제 지원 해결/준비 판단 아님 |
| 1 | `review_required` (검토 큐 있음), `no_records` (제공 범주 없음), `no_observed_inquiries` (제공 범주에서 명시된 문의 합 0); 지원 전체의 실제 0 또는 완료 보장 아님 |
| 2 | 잘못된 인수·입력·경로·읽기·출력 오류. 입력 오류는 stdout 없이 stderr 진단 |

기본 한국어 텍스트와 선택 JSON은 UTF-8·LF stdout만 제공하며
실제 출력 파일을 만들거나 기존 체크리스트·문구를 변경하지 않습니다.
보고서에는 사용자가 명시한 앱 slug·버전·기간과 집계 수치가 들어갑니다.
공개 전 확인하세요. 입력 경로, 잘못된 원문, 원본 파일 덤프는 출력하지
않습니다. 명시한 정규 파일 leaf만 읽고 링크/reparse leaf 및 특수
파일을 거부합니다. 변경되지 않는 신뢰할 수 있는 부모 경로를 전제로
하며 보안 샌드박스가 아닙니다. 네트워크, 파일 쓰기, 외부 계정, 티켓
검색, 고객 연락, 실제 FAQ 게시, 스토어 작업은 수행하지 않습니다.
OS 출력 오류 시 일부 전송이 일어났을 수 있으므로 종료 코드를 확인합니다.
