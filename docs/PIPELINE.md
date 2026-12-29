# 한국 1인 앱·게임 모노레포 파이프라인 / Monorepo pipeline

**`check/plan`은 배포 도구가 아니라 읽기 전용 체크·계획 도구입니다.** Android/iOS 앱 및 게임 프로젝트의 명시적인 로컬 목록과 테스트·에셋 검토 선언, 지정 경로 존재 여부를 점검합니다. 나열된 프로젝트 파일이나 검토 자료의 내용을 검사하지 않고, 빌드·테스트·서명·스토어 게시·계정 생성·이전·정산을 실행하지 않습니다. 실제 정책 준수 여부 및 사용권은 사람이 근거를 검토해야 합니다.

A small, offline, standard-library Python CLI for declarative release-candidate planning. Check and plan inspect only explicit files/directories under a chosen trusted workspace. They neither execute builds nor grant store or rights approval. The separate opt-in [web prototype scaffold](SCAFFOLD.md) creates new local files only when explicitly applied.

## 1. 준비 / Quickstart

Python 3.11 이상(표준 라이브러리만 사용, 별도 설치 패키지 없음). 저장소 루트에서 다음 명령을 실행합니다. `-B`는 Python 바이트코드 캐시 생성을 방지합니다. 예제의 `workspace` 경로는 실제 모노레포로 바꿀 수 있습니다.

```sh
python -B -m kindie_kit check --workspace examples/workspace --manifest manifest.json
python -B -m kindie_kit plan --workspace examples/workspace --manifest manifest.json --output json
python -B -m unittest discover -s tests -p "test_*.py" -v
python -B tests/smoke_pipeline.py
```

**예제는 의도적으로 미완성 상태입니다.** 생산성 앱 `focus-note`와 퍼즐 게임 `orbit-puzzle`은 실제 앱 빌드가 아닌 작은 원본 에셋·근거 문서로 만든 선언 샘플입니다. 테스트는 미실행, 권리 검토는 대기 중이므로 `check`와 `plan` 모두 종료 코드 1과 정확히 5건의 finding을 반환합니다. 이 실패를 무시하거나 검토 상태를 거짓으로 변경해서는 안 됩니다. 실제 테스트 빌드·검토 기록이 생기면 개발자가 선언을 수정하고 다시 체크합니다.

### 종료 코드와 범위 / Exit codes

| 코드 | 의미 |
| --- | --- |
| 0 | 유효한 manifest와 명시 경로에서 선언상 finding 없음. **출시 승인, 테스트 실행, 권리 확인을 의미하지 않음.** |
| 1 | 선언 미완성 또는 명시 파일·디렉터리·근거 누락(출력 보고서 제공). |
| 2 | 입력 형식, 범위, 경로 또는 파일시스템 종류가 잘못되었거나 읽기 실패. 진단은 stderr, 보고서는 stdout에 없음. |

JSON 결과는 `schema_version=1`, `command`, `status`(`clean`/`findings`), `scope=declarations_and_explicit_path_metadata_only`, **항상 `release_approved=false`**, `summary`, 결정적으로 정렬된 `findings`를 반환합니다. `plan`은 각 앱·타깃별 `plans`와 사람의 조치 단계 및 세 개의 수동 게이트를 추가합니다. CSV 업로드·스토어 API·실행 가능한 셸 명령이 아닙니다. `--output text`가 기본이며 Unicode 경로는 JSON escape로 표시하여 콘솔 인코딩 영향을 줄입니다.

## 2. Manifest v1 계약

전체 형식은 `examples/workspace/manifest.json`을 참고하세요. 모든 객체는 아래 정확한 필드 집합을 사용합니다. 임의 추가 필드는 거부합니다.

| 위치 | 필수 필드·의미 |
| --- | --- |
| 최상위 | `schema_version` (정수 1), `apps` (1~128개) |
| 앱 | `slug` (고유 lowercase ASCII, 최대 63자), `name` (표시명), `kind` (`productivity` 또는 `game`), `source_root` (workspace 기준 상대 디렉터리), `version` (정규 `major.minor.patch`, 각 최대 9자리), `targets` (중복 없는 `android` 및/또는 `ios`), `assets`, `verification` |
| 에셋 | `path` (source_root 기준 파일 경로), `provenance` (`original`, `generated`, `third_party`, `unknown`), `license` (선언 텍스트 또는 null), `evidence` (상대 파일 경로 또는 null), `review_state` (`reviewed`, `pending`, `blocked`) |
| verification | 선언한 target만 정확히 키로 두고, 각각 `state` (`not_run`, `passed`, `failed`)와 `evidence` (상대 파일 경로 또는 null) |
| 제한 | UTF-8 JSON 최대 1 MiB; 총 에셋 최대 10,000개. 중복 JSON 키, 잘못된 타입, BOM, 비표준 숫자, 중복 slug/target 거부. |

- `version`은 내부 계획용 버전입니다. Android versionCode, iOS build number 등 실제 배포 버전 규칙을 검증하지 않습니다.
- `reviewed`와 `passed`는 **사람이 기록한 선언**입니다. 도구는 evidence 파일의 존재만 확인하고 내용, 진위, 최신성, 라이선스 계약 또는 법적 권리를 판단하지 않습니다. 모르는 권리는 `license: null`, `provenance: "unknown"`, `review_state: "pending"`으로 두세요. 검토 전 `reviewed`로 변경하지 않습니다.
- `assets: []`는 명시된 에셋이 없는 경우 허용됩니다. 숨겨진 에셋이 없다는 보장이 아니며 디렉터리를 스캔하지 않습니다.
- 실제 파일에 대한 경로 검사 횟수는 `summary.path_checks`입니다. source_root가 없다면 그 아래 경로를 검사하지 않고 `source_root_missing`을 냅니다.
- 파일 내용은 읽거나 수정하지 않습니다. 근거 파일에는 개인 정보 또는 계정 키/토큰 대신 보관 위치에 대한 비민감한 설명을 사용하세요. 공개 저장소 예시는 비공개 빌드·고객 데이터·서명 키를 절대 포함하지 않아야 합니다.

### Findings

```text
source_root_missing
asset_file_missing
asset_provenance_unknown
asset_license_missing
asset_review_not_complete
asset_evidence_missing
test_not_passed
test_evidence_missing
```

`findings`의 각 항목은 `app`, `code`, 해당 시 `asset` 또는 `target`입니다. evidence 자체의 내용이나 절대 경로는 출력하지 않습니다. 테스트 실패·미실행은 `test_not_passed`, passed로 선언했으나 evidence가 없거나 지정 evidence 파일이 없으면 `test_evidence_missing`입니다.

## 3. 로컬 경로와 보안 경계

**신뢰할 수 있고 검사 중 변경하지 않는 workspace를 직접 지정하세요.** 이 CLI는 악의적으로 변경 중인 파일시스템의 보안 샌드박스가 아닙니다. workspace 바깥의 상위 경로는 호출자가 신뢰 경계로 선택한 것으로 간주합니다. 

- 상대 NFC slash 경로만 지원(경로 512자, 32 components, 각 UTF-8 255 bytes 이하). 빈 구성요소, 절대/drive/UNC, `.`·`..`, 백슬래시, 제어/서식 문자, Windows 예약 장치명·ADS 문법 등 비이식적 이름을 거부합니다.
- 앱 source_root 간 중첩과 간단한 casefold alias, 앱 내 중복 등의 명시 경로 충돌을 거부합니다. 모든 Unicode confusable/파일시스템 별 경로 별칭의 완전한 검사는 아닙니다.
- workspace 내부의 명시 경로 각 구성요소를 `lstat`하여 symlink/reparse point 및 종류가 맞지 않는 파일(FIFO, 디렉터리 등)을 거부합니다. manifest만 읽으며 나머지는 파일 메타데이터 확인입니다. 검사 중 변경·경쟁 조건의 완전 방어를 보장하지 않습니다.
- `check/plan`은 파일 생성·삭제·수정, 외부 네트워크 접근, 외부 프로세스 실행, 임의 커맨드 평가, 계정 작업 및 자동 업로드를 하지 않습니다. 별도 `scaffold`는 기본 dry-run이며 명시적 `--apply`일 때만 [새 대상 폴더](SCAFFOLD.md)에 원본 웹 starter를 만듭니다. `python -B` 사용 시 프로젝트의 바이트코드 캐시도 쓰지 않습니다.
- JSON 출력과 경로 상태를 CI에서 확인할 수 있지만, 보고서에 상대 에셋 경로가 포함될 수 있으므로 비공개 프로젝트 보고서를 공개 PR 로그에 그대로 게시하지 마세요.

## 4. 1인 앱/게임 제작 파이프라인 제안

1. 독자적인 작은 사용자 문제 또는 재미 루프를 정의, 1주 스코프·과금 가설·개인정보/콘텐츠 위험을 문서화.
2. 모노레포 `apps/<slug>/`에 각각의 코드·에셋·읽기 전용 검토 증거를 둡니다. 새로운 앱 기획이라면 [스캐폴드](SCAFFOLD.md)로 로컬 웹 프로토타입의 계획을 확인한 뒤 명시적으로 새 대상에 적용할 수 있습니다. 공용 모듈이나 디자인 규칙은 별도 관리하고 이 manifest에 실제 필요한 에셋을 명시합니다.
3. 각 대상 플랫폼의 기존 개발 도구로 **실제 테스트 및 빌드**를 수행합니다. 성공한 명령/환경/결과를 검토 증거로 기록합니다. 이 CLI는 무엇을 실행할지 추정하지 않습니다.
4. 자체 그래픽·스프라이트의 출처와 권리 선언을 작성하고 사람이 검토한 뒤 `review_state`를 갱신합니다. 제3자·생성형 도구 사용 시 원저작권 조건 및 서비스 약관 등 권리를 별도 검토합니다.
5. `check`로 선언과 파일을 검사하고 `plan`으로 남은 사람이 확인할 단계를 정리합니다.
6. 각 타깃의 **store_readiness**: 현재 공식 개발자 계정·필수 시험·검증/배포·권리 조건 검토. **publication**: 실제 서명 빌드·정책·스토어 정보·인간 승인 검토. **transfer**: 실제 이전 필요 시 두 계정의 공식 자격·정산·권리 등을 별도로 확인. 모든 조건은 수동이며 테스트나 계정 요건을 회피하기 위한 이전 방법은 제공하지 않습니다.

특정 앱·버전·타깃의 운영 기록까지 관리하려면 별도의 읽기 전용
[`launch-checklist`](LAUNCH_CHECKLIST.md) 명령을 사용합니다. 지원·개인정보·
릴리스 노트·관찰·장애·복구·리뷰의 선언과 명시 경로를 추가로 확인하며
전역 check/plan의 finding·계약은 그대로 유지합니다. 외부 출시/이전
승인은 항상 별도 수동 게이트입니다.

## 5. CI 하네스

`.github/workflows/ci.yml`은 공식 checkout/setup-python Action을 커밋 SHA에 고정하고, read-only contents 권한과 retained credential 비활성화, 비밀/배포 없는 실제 CLI 하네스만 실행합니다. Pull request, main push, workflow_dispatch의 Ubuntu/Windows/macOS native matrix를 정의합니다. 설치되는 외부 Python 패키지는 없습니다. 호스팅된 CI의 성공 여부는 실제 각 job 결과를 확인해야 합니다.

로컬 하네스에는 2종 실제 합성 파일 tree, 선언·필드·경계·경로 오류, JSON/text 출력/종료 코드, 입력 순서 결정성, symlink/FIFO(지원 플랫폼), 내용 미검사 및 workspace 파일 hash/mtime 보존 테스트가 포함됩니다. `tests/smoke_pipeline.py`는 예제가 미완성인 사실까지 검사하며, exit 1을 가짜 exit 0으로 바꾸지 않습니다.
