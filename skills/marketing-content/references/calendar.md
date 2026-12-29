# 한국어 출시·홍보 콘텐츠 초안 달력

앱이나 게임의 한 가지 실제 기능을 같은 날 여러 채널에서 다시 활용하면
1인 개발자가 영상·화면 캡처·문구 제작을 반복하는 비용을 줄일 수 있습니다.
이 실행기는 **사람이 명시한 날짜·채널·초안용 주장**으로만 로컬 계획과
한국어 검토용 문구를 만듭니다. 마케팅 성과를 예측하거나 실제 게시물을
예약·게시·발송하는 기능은 아닙니다. 플랫폼별 최신 규칙·가격·유료 기능
경계·협찬/AI 표시·계정 권한은 사실과 현재 공식 조건을 따로 확인하세요.

## 시작

저장소 루트에서 Python 3.11+ 표준 라이브러리만 사용합니다.
[가상의 생산성 앱 입력](../assets/calendar-input.json)은 실제 제품의
기능·매출·가격·고객·게시 이력을 나타내지 않습니다.

```sh
python -B skills/marketing-content/scripts/generate_calendar.py --input skills/marketing-content/assets/calendar-input.json
python -B skills/marketing-content/scripts/generate_calendar.py --input skills/marketing-content/assets/calendar-input.json --output json
```

기본은 한국어 텍스트, 선택적으로 JSON입니다. 두 출력은 UTF-8 및 LF로
stdout에만 제공합니다. 파일로 저장하고 싶다면 사용자가 새로운 출력 위치를
직접 지정합니다. 이 프로그램은 출력 파일을 만들거나 변경하지 않습니다.

실제 합성 예시의 첫 다섯 줄:

```text
한국어 마케팅 초안 달력: drafts_available
Asia/Seoul 날짜 기준: 2027-01-04 ~ 2027-01-10
앱: 모래별 노트 (가상 예시) (productivity) | 대상: 짧은 할 일을 직접 기록하는 1인 제작자 | 목표: awareness
게시 후보 8개 / 초안 8개 / 활동 날짜 3일 | 초안 허용 선언 2건 / 추가 검토 1건
실제 예약·게시·성과 검증 없음. 발행 승인: false.
```

실제 달력에서 같은 날짜의 모든 채널이 같은 claim을 사용합니다.

| 날짜 (한국 현지 날짜) | 채널 | 초안용 claim ID |
| --- | --- | --- |
| 2027-01-04 (월) | x, threads | c01-manual |
| 2027-01-06 (수) | x, threads, instagram | c02-filter |
| 2027-01-09 (토) | x, instagram, youtube | c01-manual |

총 8개 게시 **후보**이며 게시 완료 수가 아닙니다. 예시의 세 번째 계획
주장은 needs_review라서 **ID와 원문을 모두 출력하지 않습니다**.
CTA는 미정이며 스토어 링크/가격/AI 기능을 자동 작성하지 않습니다.

## 입력 계약

최대 64 KiB BOM 없는 UTF-8 JSON, 실제 정규 파일을 명시합니다. 모든 객체의
키 집합은 정확해야 하고 중복 JSON 키·추가 필드를 거부합니다.

| 필드 | 규칙 |
| --- | --- |
| `schema_version` | 정수 1 |
| `app` | `name` (1~120자), `kind` (`productivity`/`game`), `audience` (1~160자) |
| `campaign` | `start_date`, `end_date` (YYYY-MM-DD, 양 끝 포함 최대 31일, 1900~9999년 실제 날짜), `objective` (`awareness`/`waitlist`/`launch`/`retention`), `cta` (공개 초안에 포함할 사용자 문구 1~300자 또는 null) |
| `channels` | 1~6개 객체, 각 `channel`과 `weekdays`만. `x`, `threads`, `instagram`, `youtube`, `blog`, `newsletter` 중 서로 다른 채널 |
| `weekdays` | 채널별 1~7개 고유 ISO weekday 정수: 월1, 화2, 수3, 목4, 금5, 토6, 일7 |
| `claims` | 0~24개 객체, 각 `id`, `text`, `state`만. 고유 lowercase ASCII slug (문자로 시작, 영문·숫자·단일 하이픈, 1~63자); 문구 1~300자 |
| `state` | `draft_allowed`: 사용자가 실제 초안에 사용할 수 있다고 선언한 문구, `needs_review`: 초안에 재사용하지 않음 |

`name`, `audience`, CTA, claim 문구는 한 줄의 비어 있지 않은 문자열이며
선행/후행 공백, 제어/서식 문자, lone surrogate, 줄/문단 구분 문자를
거부합니다. 줄바꿈이나 임의 형식 입력을 해석하지 않습니다. 문자 수는
Python 문자열 길이 제한이며 플랫폼 글자 수나 표시 폭을 검증하지
않습니다. 실 데이터가 없거나 사용자가 승인하지 않았다면 사실처럼
재구성하지 말고 needs_review로 두거나 claims를 비웁니다.

날짜는 **Asia/Seoul의 날짜만** 사용합니다. 시간·시각 예약·타 채널 시차·
실제 배포 상태는 계산하지 않습니다. 채널 ID는 단순 계획용 분류이며
해당 채널의 접근성, 게시 가능 여부나 최신 정책을 뜻하지 않습니다.

## 배정과 결과 해석

- 전체 날짜를 오름차순으로 순회하고, 해당 ISO 요일을 선택한 채널만
  날짜 슬롯으로 만듭니다. 같은 날의 채널은 위 표의 고정 채널 순서입니다.
- `draft_allowed` claim을 ID 순으로 정렬하여 **배정된 활동 날짜**마다
  하나씩 순환합니다. 활동이 없는 날짜는 claim을 소비하지 않습니다.
  같은 날짜에 여러 채널을 골라도 동일 claim을 사용합니다.
- 제목은 명시한 앱 이름 + 콜론 + claim 문구, 본문은 원문 그대로,
  CTA는 사용자가 직접 제공한 문구(또는 미정)입니다. 채널별 편집 형식과
  실제 자료 검토 제안만 고정 안내로 제공합니다. 콘텐츠 자체에 새로운
  가격·기능·수치·다운로드 링크·사용 후기·보장 또는 경쟁사 문구를
  덧붙이지 않습니다. 실제 화면/영상/음원은 생성하지 않습니다.
- 앱 이름, 대상, 초안 허용 claim ID/원문 및 사용자가 지정한 CTA는
  검토용 결과에 표시됩니다. **이 항목에는 사용자가 공개 초안에
  사용하려는 자료만 입력**합니다. needs_review claim의 원문·ID,
  로컬 입력 파일 절대 경로·파일 내용 덤프·숨은 필드는 출력하지
  않습니다. 공개하기 전 초안을 별도로 검토해야 합니다.
- `draft_allowed`는 사용자가 주장을 초안 재료로 쓰도록 선언했다는
  뜻이지 사실 확인·권리 확인·계정 접근·최종 발행 승인이 아닙니다.
  `draft_review_required` 상태의 제목/본문도 반드시 확인합니다.

| 종료 코드 | 의미 |
| --- | --- |
| 0 | 선택한 모든 채널에 날짜가 있고 초안 허용 주장으로 초안 생성. 발행 승인 아님. |
| 1 | 계획은 유효하나 초안 허용 주장 없음 또는 선택 채널에 해당 날짜 없음. 일부 날짜/초안은 그대로 보고, 없는 주장을 채우지 않음. |
| 2 | 잘못된 입력·경로·읽기·인수 또는 출력 오류. 입력 거부 시 stderr 진단만 출력. |

JSON의 scope는 `local_date_only_draft_calendar`이며
`publication_approved`와 `external_actions_performed`는 항상 false입니다.
`status`는 `drafts_available` 또는 `needs_input`입니다.
`summary`의 days, channels, active_dates, slots, drafts는 그 입력의
계획 수로 실제 노출/성과가 아닙니다. `draft_allowed_claims`와
`needs_review_claims`는 사용자가 선언한 입력 수입니다.
`channel_counts`는 채널별 ISO 요일과 날짜 슬롯 수입니다.

`findings`의 `no_draft_allowed_claim`은 문구 생성 불가,
`channel_has_no_dates`는 해당 채널이 날짜 범위와 겹치지 않는 경우입니다.
`items`의 각 날짜/채널에 `claim_id`, 상태, 콘텐츠 형식, 자료 검토
브리프, draft 및 manual_review를 제공합니다. 초안용 주장이 없으면
claim_id/draft는 null이고 상태는 claim_review_required입니다.

## 출시 전 체크

1. 실제 앱에 제공된 기능, 베타/출시 상태, 무료·유료 범위 및
   문구 증거를 검토합니다. 근거가 없다면 초안용 주장을 승인하지 않습니다.
2. 앱에 맞는 원본 화면·스프라이트·이미지·영상과 이용권을 확인합니다.
   음악·이미지 저작권, 필요 표시와 접근성 자막을 검토합니다.
3. 실제 CTA와 링크 및 적용 가능한 최신 채널 요구사항을 검토합니다.
   뉴스레터는 수신 동의·해지·발송 책임을 별도 확인합니다.
4. 정확한 최종 문구·파일·채널·공개 범위에 대해 사람의 별도 승인을 얻기
   전 게시·발송·실제 예약·광고 집행을 하지 않습니다.
5. 결과는 실제 측정된 지표와 기간·분모를 별도 기록합니다. 이 도구는
   조회수·팔로워·수익·리뷰를 수집하거나 생성하지 않습니다.

## 읽기 전용 경계와 검증

선택한 신뢰할 수 있고 실행 중 변경되지 않는 폴더의 입력 JSON만 읽습니다.
최종 입력 경로 링크/reparse point, FIFO, 디렉터리 등 비정규 파일을
거부하고 실제 열린 정규 파일과 파일 크기를 다시 확인합니다. 상위
디렉터리는 호출자의 신뢰 경계이며 경쟁 조건을 막는 완전한 샌드박스가
아닙니다. 출력은 stdout만, 파일 쓰기·폴더 탐색·네트워크·API·비밀 수집·
게시·발송·광고/결제·URL 열기·경쟁 자료 수집이 없습니다.
유효한 입력은 순서에 상관없이 동일 보고서를 생성합니다. 프로그램이
stdout에 이미 전달한 일부 바이트를 출력 장치 오류 이후 취소할 수는
없지만 입력 오류에는 보고서가 없습니다.

```sh
python -B -m unittest discover -s tests -p test_marketing_calendar.py -v
```

실제 합성 CLI에서 날짜/채널 배정, 최대 범위, 순환, 상태와 출력 수,
pending 비노출, UTF-8, 입력 순서, 원자적 입력 거부, 읽기 전용 범위 및
닫힌 stdout를 검사합니다. 사람의 사실 검토·게시 또는 성과 검증 테스트가
아닙니다.
