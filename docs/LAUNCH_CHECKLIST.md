# 한 릴리스의 운영 근거 체크리스트 / Release operations checklist

`launch-checklist`는 한국 1인 앱·게임 개발자가 **특정 앱·버전·타깃 하나**에
대해 출시 전 운영 문서의 준비 상태를 기록하고 다음 검토를 정리하도록 돕는
선택적 읽기 전용 CLI입니다. 기존 [check/plan](PIPELINE.md)은 앱 에셋
출처·테스트 선언과 명시 경로를 확인합니다. 이 명령은 해당 앱/타깃의
기존 검사를 재사용하고, 별도 운영 체크리스트 manifest의 일곱 가지
기록과 지정 근거 파일의 존재 여부를 추가로 보고합니다.

The operational checklist is a local planning convention, not a set of store
requirements. The command does not read evidence contents, verify the truth of
declarations, approve a release, run a build/test, use a store API, publish,
transfer, configure analytics/support, or roll back an app. No store account,
credentials, customer records or private business figures are needed.

## 빠른 시작

Python 3.11 이상, 저장소 루트에서 실행합니다. 표준 라이브러리만 사용하며
`-B`는 바이트코드 캐시 생성을 방지합니다.

```sh
python -B -m kindie_kit launch-checklist --workspace examples/workspace --manifest manifest.json --checklist launch-checklist.json
python -B -m kindie_kit launch-checklist --workspace examples/workspace --manifest manifest.json --checklist launch-checklist.json --output json
```

합성 [앱 manifest](../examples/workspace/manifest.json)와
[운영 체크리스트](../examples/workspace/launch-checklist.json)에서
`orbit-puzzle / ios / 0.1.0` 한 대상만 선택합니다. 실제 출력 첫 네 줄:

```text
K-Indie App Kit launch-checklist: findings
Release: orbit-puzzle / ios (game, v0.1.0)
Local findings: 2 | Operational findings: 7
Operational declarations: 0/7 recorded with path present | Pending: 7 | Blocked: 0 | Recorded without present path: 0 | Operational path checks: 0
```

종료 코드 **1**이 정상입니다. 이 예시는 에셋 검토와 iOS 테스트가
미완료이며 운영 근거도 모두 대기 중입니다. 다른 앱의 검토와 Android
테스트는 선택한 릴리스의 로컬 finding으로 포함되지 않습니다.
실제 운영 근거 없이 상태를 recorded로 바꾸거나 빈 파일을 만들어 경고를
숨기지 마세요.

## 입력 계약

- `--workspace`: 명시적으로 선택한 신뢰할 수 있는 기존 workspace.
- `--manifest`: workspace 기준 기존 앱 manifest 상대 경로.
- `--checklist`: workspace 기준 별도 UTF-8 JSON 파일 상대 경로.
- `--output`: 선택적 `text`(기본값) 또는 `json`. 인자 생략형 및 같은
  옵션 반복은 이 명령에서 허용하지 않습니다. 기존 `check`, `plan`,
  `scaffold`로 시작하는 호출의 출력·인수 오류 계약은 그대로이며
  최상위 도움말/최상위 인수 오류의 명령 목록에는 새 명령을 추가합니다.
- 기존 앱 manifest v1 전체의 구문·선언 구조를 먼저 검증합니다. 새
  필드를 기존 manifest에 추가할 필요가 없습니다. 운영 manifest의
  앱 slug·정규 버전·타깃은 앱 manifest와 **정확히 일치**해야 합니다.
  내부 계획 버전은 실제 Android/iOS 빌드 번호의 유효성을 보장하지 않습니다.
- 운영 manifest도 최대 1 MiB, 정확한 키 집합, 정수 `schema_version: 1`,
  중복 JSON 키·비표준 수·UTF-8 BOM·잘못된 타입·알 수 없는 과제 거부.
  `tasks`에는 아래 일곱 키를 모두 한 번씩 두고 값의 정확한 키는
  `state`, `evidence`입니다.

| 과제 키 | 사람이 검토할 운영 기록 (스토어 공식 필수 항목 목록 아님) |
| --- | --- |
| `privacy_review` | 실제 데이터 흐름·SDK/제3자 구성 요소 및 적용되는 고지 비교 |
| `release_notes` | 해당 버전의 실제 변경과 알려진 사용자 영향/제한 |
| `support_contact` | 실제 지원 경로, 책임, 안전한 정보 요청 |
| `monitoring_plan` | 초기 지표, 관찰 위치·시각, 검토 책임 |
| `incident_triage` | 장애 영향·심각도·증거와 문의/에스컬레이션 계획 |
| `rollback_plan` | 가능한 완화·복구와 데이터/사용자 영향 및 별도 승인 |
| `release_candidate_review` | 정확한 버전·타깃·범위의 사람 검토 의견 |

각 과제에는 다음처럼 개발자가 실제로 작성한 검토 자료의 상대 경로
또는 null만 사용합니다. 전체 실습 예시는 위 JSON 파일을 참고하세요.

```json
{
  "state": "pending",
  "evidence": null
}
```

| 선언 상태 | 실제 의미 | 로컬 finding |
| --- | --- | --- |
| `pending` | 아직 운영 검토 기록이 준비되지 않음 | `task_not_recorded` |
| `blocked` | 사람이 확인한 해결되지 않은 장애/보류 | `task_not_recorded` |
| `recorded` | 사람이 해당 기록의 작성 사실을 선언 | 근거 경로를 선언하지 않았거나 지정 파일이 없으면 `task_evidence_missing` |

`evidence`는 해당 앱의 `source_root` 기준 상대 파일 경로 또는 null입니다.
모든 상태에서 지정된 파일은 존재 여부를 확인하며, 경로를 선언했는데
파일이 없으면 `task_evidence_missing`도 추가됩니다. 여러 과제에서
같은 파일을 명시할 수 있지만 그 기록이 각각의 내용을 실제로 다루는지
사람이 검토해야 합니다. 파일 존재는 내용/진위/적절성/최신성/권리 확인
또는 승인으로 간주하지 않습니다. 배포 준비와 실제 승인 판단은 분리합니다.

## 결과 계약

| 종료 코드 | 의미 |
| --- | --- |
| 0 | 선택한 앱/타깃의 로컬 check와 운영 선언·경로에서 finding 없음. 출시 승인 아님. |
| 1 | 선택 로컬 선언 또는 운영 기록 미완료/finding. 보고서는 제공. |
| 2 | 입력·선택·경로·파일시스템 종류가 잘못되었거나 읽기/출력 오류. 입력 실패는 stderr 진단만, stdout 보고서 없음. |

JSON 결과의 `schema_version=1`, `command=launch-checklist`,
`status=clean|findings`, `scope=selected_release_declarations_and_explicit_path_metadata_only`
및 **항상 `release_approved=false`**는 이 명령의 계약입니다.
`release`는 선택한 slug·kind·version·target입니다. `local_check`는
선택한 앱(모든 에셋)과 선택 타깃 하나로 제한한 기존 `check`의
보고서와 구조가 같습니다. 전체 앱/타깃을 검사하는 check/plan은
기존대로 별도 실행합니다.

- `summary.tasks`는 7이며 `recorded_path_present`,
  `recorded_without_present_path`, `declared_pending`, `declared_blocked`
  네 수의 합은 7입니다. 첫 수는 기록 상태의 선언과 지정 파일 존재만
  뜻하며 완성률·심사 승인 확률은 아닙니다.
- `summary.operational_path_checks`는 실제 시도한 운영 근거 경로
  검사 횟수(중복 경로는 과제별로 셈)입니다. `local_findings` 및
  `operational_findings`는 각각의 finding 수입니다. 이것은 실제
  테스트 실행 수 또는 읽은 파일 수가 아닙니다.
- `operational_tasks`는 위 표 순서이며 각 항목은 과제 ID, 선언 상태,
  evidence_path_state, 고정된 검토 행동/중단 기준을 제공합니다.
  `evidence_path_state`는 `not_declared`, `present`, `missing`,
  `not_checked_source_root_missing` 중 하나입니다. 선택 앱 소스
  디렉터리가 없다면 로컬 `source_root_missing` finding만으로도
  exit 1이며 하위 경로를 검사하지 않습니다. 이때 선언된 운영 근거의
  상태는 `not_checked_source_root_missing`이지 파일 부재 확정이
  아닙니다.
- `operational_findings`는 과제 ID와 코드 순으로 정렬되며,
  앱/증거 입력 순서와 무관합니다. 운영 근거 경로/내용은 출력하지 않고
  로컬 check에는 기존대로 상대 에셋 경로가 포함될 수 있습니다.
- `manual_gates`의 `store_readiness`, `publication`, `transfer`는
  **항상 `manual_required`**입니다. 운영 기록이 모두 recorded이고
  경로가 존재해도 이 도구는 사람의 승인 및 공식 정책 확인을 대신하지
  않습니다.

## 읽기 전용·실제 사용 절차

1. 실제 앱에 맞는 앱 manifest를 확인하고, 해당 버전/타깃을 새
   운영 checklist에 적습니다. Android와 iOS는 별도 파일/실행으로
   관리하세요. 버전이 다르면 입력 실패로 처리되며 오래된 선언을
   자동으로 다른 버전에 연결하지 않습니다.
2. 선택 앱의 실제 검토 기록을 직접 작성하고 상태와 경로를 입력합니다.
   현재 적용되는 공식 정책·계정 요건은 해당 플랫폼의 공식 문서와
   실제 Console 상태를 확인하세요. 이 저장소의 한국 사업/Google Play
   [출처 목록](KR_POLICY_SOURCES.json)과
   [런북](../skills/launch-ops-support/references/example-launch-runbook.md)은
   확인 출발점이며 규정의 최신성·적격성 또는 사람의 검토를 보장하지 않습니다.
3. 위 명령으로 로컬 및 운영 finding을 구분해 보고합니다. 내용이
   검토되지 않았으면 pending/blocked로 유지합니다. 자료가 실제로
   검토되었는지와 남은 장애는 런북에 따로 기록합니다.
4. 실제 게시·이전·복구 등 외부 변경은 의도한 버전·타깃·범위의
   별도 인간 승인과 공식 요건 확인 후에만 수행합니다. 조직/개인 계정
   선택이나 이전을 필수 테스트·검증 회피에 이용하지 않습니다.

신뢰할 수 있고 실행 중 바뀌지 않는 workspace만 대상으로 합니다.
[기존 CLI 경계](PIPELINE.md)의 같은 상대 NFC slash 경로 유효성,
길이·비이식 문자·예약 이름 제한과 명시 경로 각 구성요소 lstat
검사를 재사용합니다. 링크/reparse point 및 파일·디렉터리 종류
불일치를 거부합니다. workspace 상위 경로는 신뢰 경계이며 경쟁
조건에 대한 완전한 보안 샌드박스가 아닙니다. 앱 manifest, 운영 manifest
두 파일만 읽으며 나머지는 명시 파일 메타데이터를 확인합니다.
다른 앱/타깃의 실제 경로를 탐색하지 않습니다. subprocess, 빌드,
파일 쓰기, 네트워크·계정·업로드·정산 작업을 실행하지 않습니다.
비공개 계정 토큰, 개인정보, 실제 지표·재무 등 민감한 정보를 입력하지
않고 보고서를 공개하기 전 상대 에셋 경로도 확인하세요.

## 검증

```sh
python -B -m unittest discover -s tests -p "test_launch_checklist.py" -v
python -B -m unittest discover -s tests -p "test_*.py" -v
python -B tests/smoke_pipeline.py
```

합성 워크스페이스의 실제 CLI로 selected app/target 범위, 버전 일치,
모든 상태와 경로 존재 조합, 기존 check와의 같은 선택 보고서,
입력 순서 결정성, 비정상 JSON/경로 거부, 파일 종류/링크/FIFO(지원 OS),
출력·종료 코드·파일 불변성을 검사합니다. 실제 사람의 기록·스토어 정책
검토나 출시 승인을 검증하는 하네스는 아닙니다.
