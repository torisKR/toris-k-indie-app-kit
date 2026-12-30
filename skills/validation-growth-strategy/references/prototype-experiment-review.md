# 프로토타입 핵심 과업 비교 기록

1인 생산성 앱의 한 과업(예: 첫 기록 저장)이나 게임의 첫 코어루프를
기준(baseline)과 후보(candidate)에서 비교할 때, 사람이 먼저 정한 기준과
제공한 관측 숫자를 구분해 검토합니다. 캠페인 설치/결제/비용 집계와
별개이며, 누구에게 실험을 배정하거나 앱에 수집 도구를 넣지 않습니다.

이 도구는 **같은 관측창에서 사람이 사전에 정의했다고 선언한 과업,
시도 중복 제거 기준, 오류 신호의 의미 및 숫자**를 그대로 사용해야
합니다. 분모는 사용자가 아니라 구분된 과업 시도 수입니다. 동일한
사람이 여러 시도를 했을 수 있고 독립성이나 배정 방식, 과업 동등성,
표본 대표성, 계획 기록 시점은 확인하지 않습니다. 실제 사전등록,
통계적 유의성, 인과 효과, 수요·시장 성공이나 출시 결정의 검증 도구가
아닙니다. 사용자별 로그·식별자·설치 ID·IP·기기·개인정보·자유 문장
또는 실험 SDK/광고 자료를 입력하지 않습니다.

## 실행

저장소 루트에서 Python 3.11 이상, 표준 라이브러리만 필요합니다.

```sh
python -B skills/validation-growth-strategy/scripts/review_prototype_experiment.py --input skills/validation-growth-strategy/assets/prototype-experiment-met.json --output json
python -B skills/validation-growth-strategy/scripts/review_prototype_experiment.py --input skills/validation-growth-strategy/assets/prototype-experiment-unmet.json --output text
python -B skills/validation-growth-strategy/scripts/review_prototype_experiment.py --input skills/validation-growth-strategy/assets/prototype-experiment-insufficient.json --output text
```

세 개는 실제 앱의 실험이 아닌 합성 예제입니다.

| 예제 | 제공 관측 | 선언 기준 비교 |
| --- | --- | --- |
| [충족](../assets/prototype-experiment-met.json) | 기준 80/100 완료, 후보 90/100 완료·오류 신호 5/100 | 각각 최소 50 시도, 후보 완료율 최소 85%, 차이 최소 10%p, 후보 오류 신호율 최대 5% 충족. exit 0 |
| [미달](../assets/prototype-experiment-unmet.json) | 기준 80/100, 후보 86/100 완료·오류 신호 6/100 | 차이 6%p, 오류 신호율 6%로 두 기준 미달. exit 1 |
| [관측 부족](../assets/prototype-experiment-insufficient.json) | 기준 미제공, 후보 3 시도 중 2 완료 | 후보 관측 완료율 66.67% 표시만. 기준/차이는 N/A; 군별 최소 시도 미달로 비율 기준 미판정. exit 1 |

기준을 충족했어도 실제 앱 출시, 가격/기능 변경, 실험 성공 또는
자동 확대를 의미하지 않습니다. 사람에게 관측 설계와 실제 증거,
기능/접근성/안전성 등 별도 필요한 출시 확인을 남깁니다. 미달 값을
숨기거나 기준/자료를 사후에 허위로 변경하지 않습니다.
임의의 최소 시도 수가 통계적으로 충분하다는 뜻도 아닙니다.

| 코드 | 의미 |
| --- | --- |
| 0 | 두 군에 사용자 선언 최소 시도가 있고 모든 선언 기준 충족 |
| 1 | 관측 미제공/0 시도/최소 미달, 또는 충분한 시도에서 선언 기준 미달 |
| 2 | 인수·읽기·스키마 오류, stdout 보고서 없음 |

기본 text 또는 JSON stdout은 UTF-8 LF입니다. 입력 파일 외 자료를
읽거나 파일을 작성하지 않습니다. 종료 코드 2의 잘못된 입력은
진단만 출력합니다. 닫힌 stdout 쓰기 오류도 exit 2이며 소비자가 이미
읽은 일부 바이트는 되돌리지 못합니다.

## 정확한 입력 계약

- 입력은 BOM 없는 UTF-8 JSON, 최대 64 KiB. 지정한 일반 파일 한 개를
  읽습니다. 직접 지정한 링크/리파스·디렉터리·FIFO 등을 거부합니다.
  부모 디렉터리는 신뢰하고 검사 중 변경되지 않는 로컬 경로이어야
  하며 조상 경로 전체의 보안 격리 또는 적대적 동시 변경 증명이 아닙니다.
  알려지지 않은 필드, 중복 JSON 키, 실수/NaN, 음수 정수, 타입 오류는
  거부합니다.
- 루트 필드: schema_version 정수 1, experiment, window, plan,
  observations.
- experiment: id(익명 로컬 `experiment-` + ASCII 숫자 1~6개),
  app(익명 로컬 소문자 ASCII 슬러그 1~63자, 소문자로 시작하고
  소문자/숫자 단어를 단일 하이픈으로 연결), target(android/ios).
  실제 사용자의 식별자나 회사·개인의 개인정보를 넣지 않습니다.
- window: timezone Asia/Seoul, start_date, end_date, observed_as_of.
  날짜는 1900~9999년 실제 YYYY-MM-DD, 시작/종료 포함 1~31일.
  observed_as_of는 종료 당일 또는 이후인 사용자 선언 기준일입니다.
  실제 현재 시간과 대조하지 않으므로 날짜가 사실임을 입증하지 않습니다.
- plan: recorded_date(위와 같은 날짜, start_date보다 이전),
  min_attempts_each(1~1,000,000,000), min_candidate_completion_bp,
  min_completion_delta_bp, max_candidate_error_bp(각 0~10,000 정수 bp).
  1 bp는 0.01%p이며 비율 기준 8500 bp는 85%, 차이 기준 1000 bp는
  10%p입니다. 차이의 최소 기준은 0 이상(후보가 기준보다 낮은 완료율을
  허용하도록 추론하지 않습니다). 모든 수치는 사용자가 선언합니다.
- observations: baseline 및 candidate 두 필드를 반드시 제공합니다.
  각 필드는 null(관측 미제공) 또는 attempts, completed_attempts,
  error_signal_attempts를 포함한 객체입니다. 각 0~1,000,000,000 정수.
  완료 시도 및 오류 신호 시도 수는 각각 전체 시도 이하입니다.
  오류 신호는 사람이 같은 규칙으로 정의해 오류를 한 번 이상 관찰한
  시도 수를 기록하며 한 시도의 오류 건수 합계가 아닙니다.
  완료와 오류 신호는 서로 겹칠 수 있으며 두 수를 합산해 인원/시도
  수로 만들지 않습니다. 관측 미제공 null과 명시적인 0 시도를 구분합니다.

## 비교 방식

각 군의 observation_status는 missing, zero_attempts, below_minimum,
meets_minimum 중 하나입니다. 관측한 양수 분모가 있으면 최소 미달이어도
관측 비율을 표시하지만 모든 비율 기준의 판정은 양쪽 군이 최소 시도를
충족한 뒤에만 수행합니다. 0 분모 또는 미제공의 비율은 null/N/A입니다.
차이도 두 분모가 양수일 때에만 후보 완료율 - 기준 완료율을 표시합니다.

후보 완료율과 오류 신호율은 각각 분자/전체 시도. 완료율 차이는 정확히
`(후보 완료 × 기준 시도 - 기준 완료 × 후보 시도) / (기준 시도 × 후보 시도)`.
비율 기준은 다음 부등식으로 비교하며 표시 반올림 값을 사용하지 않습니다.

- 후보 완료 × 10000 ≥ 후보 시도 × 최소 완료율 bp.
- (후보 완료 × 기준 시도 - 기준 완료 × 후보 시도) × 10000 ≥
  (기준 시도 × 후보 시도) × 최소 차이 bp.
- 후보 오류 신호 × 10000 ≤ 후보 시도 × 최대 오류 신호율 bp.

경계값 일치는 기준 충족. 표시값은 0.01% 또는 0.01%p에 가장 가까운
값으로 정확히 반올림(정확히 반이면 0에서 멀어지는 방향, -0.00은 0.00).
표시가 같아도 교차곱 기준을 충족하지 않을 수 있습니다.
정확한 비율 분자·분모는 JSON에서 10진 정수 문자열로 보존하므로 큰
곱셈 값을 JavaScript 부동소수점으로 변환해 판정하지 않습니다.

JSON의 criteria는 두 군 min_attempts에 met/insufficient, 세 비율
기준에 met/unmet/양쪽 최소 시도 충족 전에는 not_evaluated를 표시합니다.
status는 insufficient_observations, declared_criteria_unmet,
declared_criteria_met입니다. data_verified, experiment_design_verified,
release_approved 및 external_actions_performed는 항상 false입니다.
실제 관측·계획·배정·독립성·통계적 충분성·인과·시장 성과의 증명은
포함하지 않으며 실제 실험·배포·광고·SDK 설치를 실행하지 않습니다.
