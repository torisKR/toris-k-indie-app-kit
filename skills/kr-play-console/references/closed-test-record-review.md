# Google Play 비공개 테스트 기록 검토 / Closed-test record review

**테스트를 실제로 수행한 인디 개발자의 기록 정리용.** 신규 개인 계정의
프로덕션 신청 전에, 이미 보유한 테스트 의견과 실제 빌드/변경/재검증
기록을 한 곳에서 검토합니다. 테스트 모집 서비스나 자동 신청 도구가
아닙니다. 앱당 관측 범위 하나만 처리합니다.

**For developers running real tests:** organize existing feedback, changed builds
and observed retests before the manual production-access application. Not a
tester recruitment service, approval predictor, or submission tool.

## 5분 데모 / Five-minute demo

저장소 루트에서 Python 3.11+ (표준 라이브러리만)로 실행합니다. Windows에서는
터미널 환경에 맞게 `python` 대신 `py -3` 등을 사용할 수 있습니다.

```sh
python -B skills/kr-play-console/scripts/review_closed_test.py --input skills/kr-play-console/assets/closed-test-demo.json
python -B skills/kr-play-console/scripts/review_closed_test.py --input skills/kr-play-console/assets/closed-test-demo.json --output json
```

[합성 데모 / Synthetic demo](../assets/closed-test-demo.json)에는 가상 퍼즐
기능 3개와 의견 주제 3개가 있습니다. 종료 코드 **1**, 검토 항목 **5개**:
설치 추정/출시 준비 메모 부족, 사용 여부 미확인, 예상과 다른 사용,
변경 대기. 한 주제는 빌드 101 의견 → 102 수정 → 102 재검증 성공을
가상으로 선언합니다. 다른 주제의 성공까지 뜻하지 않습니다. 모든 수치,
날짜, 변경 및 재검증은 합성입니다. 실제 기록이나 제출에 재사용하지 마세요.

Both sample commands exit **1**: five review items, including missing notes,
unknown feature use, a usage difference and a pending change. The demo also
contains one *synthetic* fully linked changed-build/recheck trace. It is not
evidence about any app, tester, or real build; never relabel it as actual data.

## 첫 실제 보고서 목표 10분 / Target: first real report in 10 minutes

시간은 이미 보유한 기록의 정리 **목표**이지 실측 사용자 성과가 아닙니다.
아직 테스트가 없다면 기록을 만들지 말고 `unknown`을 사용합니다.

| 시간 목표 | 실제 작업 / Task using existing records |
| --- | --- |
| 0–2분 | Console의 비공개 테스트 상태와 피드백, 자기 작업 메모 확인. / Open the real Console and your own feedback/build notes. |
| 2–5분 | [빈 양식](../assets/closed-test-blank.json)을 Git 바깥의 비공개 작업 폴더로 복사. 앱 비식별 이름, 관측일 범위, 실제 메모 유무 및 사용된 기능 범주만 입력. / Copy the blank template outside Git; fill only known anonymous labels, dates and note states. |
| 5–8분 | 의견을 사람 단위가 아닌 주제 단위로 요약 분류하고, 실제 확인된 날짜/빌드/변경/재검증 상태를 연결. / Group actual feedback by theme, link the recorded date/build/change/recheck. |
| 8–10분 | 아래 명령 후 보고서 검토 큐부터 확인. 본인 자료에서 사실을 확인한 뒤 필요한 부분만 직접 보완. / Run the report and review gaps against your own records. |

```sh
python -B skills/kr-play-console/scripts/review_closed_test.py --input /path/to/private/closed-test.json
```

파일 경로는 자신의 복사본으로 바꾸세요. 공백이 있으면 인용부호로 둘러싸세요.
빈 양식은 자체 신고 모드지만 어떠한 실제 사례도 들어 있지 않으며 초기
검토 항목 10개를 반환합니다. 데모를 복사해서 실제 기록이라고 표시하지
마세요. 현재 보유한 실제 정보로만 빈 양식을 작성합니다.

The blank form makes no observations and initially returns ten review items.
Use a private path, quoted if it contains spaces. Start from the blank form,
not the demo. Keep source feedback and change descriptions in your existing
private notes; this CLI does not collect them. It outputs a local review map,
not answers ready to paste into a store form.

## Google 공식 질문과 연결 / Mapping to official questions

2026-12-30 (KST) 확인한 [신규 개인 개발자 계정 테스트 안내 (한국어)](https://support.google.com/googleplay/android-developer/answer/14151465?hl=ko) /
[Google official guidance (English)](https://support.google.com/googleplay/android-developer/answer/14151465?hl=en).
다음은 설명의 요약이며 실제 계정/앱의 최신 질문과 조건을 직접 확인해야 합니다.

| 공식 질문 영역 / Official section | 로컬 기록 / Local mapping | 직접 확인 / Manual follow-up |
| --- | --- | --- |
| 비공개 테스트 / Closed test | 모집 메모 상태, 기능 사용 여부/예상과 다른 사용, 의견 수집 채널·주제 | 모집이 얼마나 쉬웠는지, 사용 범위와 예상 이용과의 차이, 실제 받은 의견과 수집 방식을 자신의 원자료에서 설명. / Explain recruitment, observed use and genuine feedback from your own records. |
| 앱·게임 정보 / App or game | 대상, 제공 가치/독창성, 첫해 설치 **추정** 메모 상태 | 대상 사용자와 가치, 게임의 차별점 및 가정에 따른 설치 범위 추정을 직접 작성. 실측 설치 수와 혼동 금지. / Describe audience/value or game uniqueness, plus a genuine estimate, not measured installs. |
| 출시 준비 / Production readiness | 실제 의견→변경→재검증 연결, 준비 근거 메모 상태 | 무엇을 바꿨고 왜 준비됐다고 판단하는지 실제 근거로 설명; 미해결 문제를 감추지 않음. / Explain real changes and readiness reasoning; disclose unresolved issues. |

공식 안내상 해당 신규 개인 계정에는 실제 비공개 테스트에 12명 이상이
직전 14일 연속 참여해야 하는 조건이 있지만, **이 프로그램은 인원이나
연속 참여를 입력·계산·검증하지 않습니다.** 실사용 및 피드백 부족 시
추가 테스트가 필요할 수 있고, 로컬 기록에 검토 항목이 없더라도 자격이나
심사가 확인된 것이 아닙니다. 계정 적용 여부와 실제 Console 상태는
본인이 공식 경로에서 확인하고 신청합니다.

Google's guidance specifies a tester participation requirement (12 testers,
14 consecutive days for covered new personal accounts). This tool does not
capture tester identities, count testers or derive a continuous participation
claim from aggregates. It cannot confirm actual use, eligibility, compliance,
production access or approval. Only current official requirements and the
account's Console state determine next steps. No account action is performed.

## 입력 계약 / Input contract

UTF-8 JSON, BOM 없음, 최대 64 KiB, 명시한 정규 파일 1개. 알려진 필드만
허용하고 중복 키·잘못된 타입·비정상 날짜·지원하지 않는 버전을 거부합니다.
개인정보, 사용자별 ID, 이메일 주소, 원본 의견, URL, 스크린샷, 로그,
인증 정보, 증명서, 구매 정보 및 경로를 JSON에 넣지 마세요. 앱/기능/주제
라벨은 사람 식별자가 아닌 로컬 기능명 (길이 1–40, ASCII 소문자·숫자·하이픈,
소문자로 시작)으로 정합니다. 라벨의 실제 익명성/내용은 사람이 확인해야
합니다. 이 도구는 개인정보 제거기가 아닙니다. 알려진 정보가 없으면
`unknown`, `null`, 또는 명시된 빈 배열로 표현합니다.

The strict schema accepts a single explicit regular UTF-8 JSON file of at most
64 KiB. No raw feedback, addresses, tester IDs, screenshots, URLs, credentials
or evidence file paths. Use only non-personal labels for app, feature and
feedback topics; the tool cannot certify anonymization. It does not read any
referenced source records, scan folders, access networks, write files, or attach
to Console. Use a trusted, stationary directory; not a filesystem sandbox.

| 필드 / Field | 입력 및 의미 / Values and meaning |
| --- | --- |
| `schema_version` | 정수 / integer `1` |
| `source_status` | 가상 / `synthetic_demo`; 본인 기록 입력 / `self_reported` (not verified) |
| `app` | 비식별 앱 라벨 / anonymous app label |
| `window.start_date`, `window.end_date` | 관측 범위 실제 날짜 / inclusive observation dates `YYYY-MM-DD` or `null`; not opt-in period |
| `notes` | `recruitment`, `target_audience`, `app_value`, `first_year_install_estimate`, `readiness_basis` each `recorded` (own notes exist), `missing` or `unknown` |
| `features` (0–32) | each `feature` unique, `usage`: `observed`, `not_observed`, `unknown`; `behavior`: `matches`, `differs`, `unknown` (only observed use may declare match/difference) |
| `feedback_collection` | `status`: `observed`, `none_observed` (checked but no feedback), `unknown`; `channels`: distinct from `play-feedback`, `email`, `conversation`, `other`. Empty means no channel specified. |
| `feedback` (0–64 themes) | each unique `theme`, existing `feature` or `null` for general feedback; `kind`: `bug`, `usability`, `request`, `praise`, `other`; `channel`: one collected channel or `unknown`; `date` + `build` (or null); `change` and `recheck` stage or null. |

각 feedback 주제의 change/recheck는 다음 규칙을 따릅니다. 날짜는
실제 관측/결정일, build는 자신이 이미 기록한 양의 정수 빌드 번호
(최대 2,147,483,647은 입력 상한일 뿐 Play 허용 기준이 아님)입니다.
빌드·날짜를 모르면 `null`로 두고 추정하지 않습니다. 하루 내 여러 단계는
허용되며 툴은 시간 순서를 추가로 알아내지 못합니다.

| 단계 / Stage | 상태 / Status | 날짜·빌드 / Date and build |
| --- | --- | --- |
| `change: null` | 변경 기록 없음 / no change record | - |
| `change` | `changed`, `not_needed`, `pending`, `unknown` | exactly `status`, `date`, `build`; only `changed` may have build; `unknown` date null |
| `recheck: null` | 재검증 기록 없음 / no recheck record | - |
| `recheck` | `passed`, `failed`, `not_run`, `unknown` | exactly `status`, `date`, `build`; unrun/unknown both null |

예를 들어 의견 build 101, 변경 build 102, 실제 재검증 build 102로 연결될
때 내부적으로 일관된 기록이 됩니다. 변경 번호는 의견 번호보다 커야
하며 이 버전의 재검증은 **똑같은 변경 빌드**로 한정합니다. 더 최신 빌드로
재검증했다고 선언한 경우에도 동일 빌드 재검증 여부를 사람에게 확인할
항목으로 남깁니다. 번호나 날짜가 없는 경우 확인 항목입니다. 실제로
수정하지 않기로 판단했다면 `not_needed`를 사용하되 칭찬 외 주제는 결정
근거를 다시 검토하도록 표시합니다. 이후 오류가 발견됐다면 실제
`failed`를 사용합니다. 원자료 없이 누락된 날짜나 수정/재검증 성공을
만들어내지 않습니다.

Build numbers are compared as declared integer labels (not store validation).
The changed build must be later than the feedback build. Recheck is scoped to
that same changed build; a different later build needs human review rather
than silently treated as verification. Missing dates/builds are findings.
Equal calendar dates are permitted; timestamps and account eligibility are
not inferred. A documented no-change decision on non-praise topics stays in
the review queue so the owner can inspect the rationale.

## 결과 계약 / Results

- Exit 0: 제공한 선언의 검토 항목 없음 / no declared review items. **Not approval.**
- Exit 1: 미확인·누락·상충·범위 밖 날짜·변경 대기·재검증 불일치/실패 등 검토 항목. / review needed, including unknown/missing/conflicting observations.
- Exit 2: 일관된 입력 형식 위반 또는 읽기 오류; 보고서 없음. / malformed or unreadable input; no report.

Text is a Korean/English review map with actions and an explicit demo/unverified
label; JSON exposes deterministic codes, the supplied anonymous observations,
and always-false verification flags. Notes declared `recorded` identify the
owner's note status only, never proof of its content. Review codes such as
`behavior_differs` are a prompt to inspect, not a judgment that the app is
broken. `themes_with_declared_change_and_pass` counts internally consistent,
supplied themes only; it is neither a tester count nor a completion rate.
Other missing notes and themes remain visible even if a linked trace exists.

개인별 이력·실측 참여를 생성하거나 시험 요건을 회피하지 않습니다.
자동 가입·옵트인·설치·테스트·테스터 교환·생산 신청·앱 이전·게시를
수행하지 않으며 Google 승인/실제 자격을 판단하거나 보장하지 않습니다.
입력/출력을 공개 저장소에 저장하지 말고 본인이 보유한 원자료로 검토합니다.
