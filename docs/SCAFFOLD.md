# 새 앱·게임 웹 프로토타입 시작 / Local prototype scaffold

`scaffold`는 **신규 로컬 폴더에만** 작은 코어 루프를 시작할 원본
HTML/CSS/JavaScript·SVG·manifest를 준비합니다. 기본값은 파일을 하나도
만들지 않는 계획 출력입니다. 별도 `--apply`를 명시하면 새 폴더와 8개
파일을 만듭니다. 네이티브 개발 환경·스토어·계정·정산 자동화가 아닙니다.

## 1. 실제 작업 순서

Python 3.11 이상과 이 Kit의 소스 체크아웃이 필요합니다. 외부 패키지나
서버 없이 실행합니다. 새로운 예시 workspace를 직접 고르는 경우, 먼저
부모 디렉터리를 준비하세요(이미 존재하는 작업 디렉터리는 그대로 두세요).

```sh
mkdir demo-workspace
mkdir demo-workspace/apps
```

### 생산성 앱 예시

먼저 dry-run으로 대상과 파일 목록·바이트·SHA-256을 확인합니다.
`--workspace`와 `--destination`은 실제 선택한 경로로 지정해야 합니다.

```sh
python -B -m kindie_kit scaffold --workspace demo-workspace --destination apps/focus-demo --kind productivity --name "오늘 할 일" --target android --output json
```

생성이 필요한 경우에만 동일한 명령에 `--apply`를 추가합니다.

```sh
python -B -m kindie_kit scaffold --workspace demo-workspace --destination apps/focus-demo --kind productivity --name "오늘 할 일" --target android --apply
```

`demo-workspace/apps/focus-demo/index.html`을 로컬 브라우저에서 엽니다.
할 일을 추가하고 완료 체크, 개별 삭제, 완료 항목 삭제를 검토하세요. 페이지
메모리만 사용하며 새로고침 시 초기화합니다. 민감 데이터나 실제 사용자를
수집하는 서비스가 아닙니다.

### 게임 예시

```sh
python -B -m kindie_kit scaffold --workspace demo-workspace --destination apps/grid-demo --kind game --name "별빛 격자" --target android --target ios
python -B -m kindie_kit scaffold --workspace demo-workspace --destination apps/grid-demo --kind game --name "별빛 격자" --target android --target ios --apply
```

`demo-workspace/apps/grid-demo/index.html`을 로컬 브라우저에서 엽니다.
3×3 불빛 격자의 한 칸과 상하좌우를 토글하여 모두 끄는 게임입니다.
왼쪽 위 → 중앙 → 오른쪽 아래를 눌러 고정 퍼즐을 3회에 완성합니다.
완성 상태에서는 이동이 잠기며 다시 시작 버튼으로 초기화합니다.
Tab/Enter/Space 및 보드의 방향키, 터치를 지원하는 기본 HTML 버튼을
사용합니다. 점수, 네트워크 분석, 광고, 결제, 오디오를 수집하거나 실행하지
않습니다.

두 예시는 독자적인 기본 웹 프로토타입이며 Android/iOS 네이티브 구현,
엔진 빌드, 실기기 시험이나 출시 가능 여부를 증명하지 않습니다.

## 2. 생성물과 기존 manifest의 연결

매번 다음 8개 파일만 새 폴더에 만듭니다.

```text
LICENSE
README.md
index.html
styles.css
app.js
assets/icon.svg
evidence/asset-rights.md
manifest.json
```

SVG와 코드의 스타터는 이 저장소의 MIT 라이선스에 따릅니다. 추가·수정
에셋의 권리는 별도 검토해야 합니다. 두 예제에서 `--target`은 **향후
의도한 native 플랫폼**을 뜻합니다. 적어도 하나의 android/ios 타깃을
명시하고 두 타깃이 필요한 경우 반복하며 중복은 거부합니다.

생성된 manifest는 기존 v1 파서의 스키마를 사용합니다. `source_root`는
처음 지정한 workspace를 기준으로 `apps/focus-demo`와 같은 새 폴더
상대 경로입니다. **같은 workspace**에 생성된 manifest의 상대 위치를
주어 기존 체크를 실행하세요.

```sh
python -B -m kindie_kit check --workspace demo-workspace --manifest apps/focus-demo/manifest.json --output json
python -B -m kindie_kit plan --workspace demo-workspace --manifest apps/grid-demo/manifest.json
```

생성 직후에는 `focus-demo`가 에셋 검토 하나와 Android 테스트 미실행
하나(2건), `grid-demo`가 에셋 검토 하나와 Android/iOS 테스트 미실행
두 건(3건)으로 각각 기존 `check/plan`의 exit 1을 반환합니다. 검토가
실제로 이루어지기 전까지 `review_state: pending`과 타깃의
`state: not_run, evidence: null`을 그대로 유지합니다. 웹 브라우저
동작이 정상이어도 native 테스트를 완료한 것은 아닙니다.

기존 모노레포의 상위 manifest는 읽거나 수정하지 않습니다. 생성된
앱 레코드를 기존 manifest에 넣어야 할 때는 사람이 중복 slug, 경로,
기존 검토 상태와의 충돌을 별도로 검토한 뒤 합치고 `check`를 재실행합니다.
Plan의 세 수동 store readiness/publication/transfer 게이트는 그대로이며
플랫폼 공식 요건이나 사용자 승인을 우회하지 않습니다.

## 3. 명령 및 안전한 출력 계약

- `--workspace`: 실제 존재하는, 신뢰하는 정지된 디렉터리. 선택한
  workspace 바깥의 상위 경로는 기존 check/plan과 같이 호출자의 신뢰
  경계입니다.
- `--destination`: workspace 기준의 상대 NFC slash 경로. 부모는
  이미 존재하는 실제 디렉터리여야 하고, 마지막 구성요소는 최대 63자의
  lowercase ASCII 앱 slug입니다. 숨김 구성요소(`.git` 등), 경로
  이탈·비이식 문자, 링크/reparse point, 잘못된 종류, 부모 이름의
  불명확한 대소문자·정규화 별칭, 이미 존재하거나 대소문자 별칭이 있는
  대상은 모두 거부합니다. 명시적인 경로의 각 부모 목록만 읽고,
  한 디렉터리에 20,000개 초과 항목이 있으면 추측하지 않고 거부합니다.
- `--kind productivity|game`, `--name`, 반복 가능한
  `--target android|ios`를 명시합니다. 이름은 120자 이하의 표시용
  텍스트이고 HTML에 안전하게 escape됩니다. 이름을 코드 또는 셸
  명령으로 해석하지 않습니다. 단일 값 옵션 반복, 축약 및 중복 타깃을
  거부합니다.
- `--apply`가 없으면 새 파일·폴더를 만들지 않고 계획만 보여줍니다.
  실제 쓰기는 명시적인 `--apply`에서만 발생합니다. 생성은 새 대상
  디렉터리와 각 파일의 exclusive creation을 사용합니다. POSIX에서
  지원하는 경우 디렉터리 descriptor 및 no-follow를 함께 사용합니다.
  다른 플랫폼에서는 명시 경로 lstat와 exclusive creation을 사용합니다.
  악의적 동시 디렉터리 이동에 대한 샌드박스는 아닙니다. 실행 중
  파일시스템을 변경하지 마세요.
- 템플릿은 이 신뢰하는 Kit 체크아웃 내부의 고정 파일에서만 읽습니다.
  도구는 기존 원본 자료를 수정하거나 다른 프로젝트를 스캔하지 않으며,
  네트워크, 외부 프로세스, 빌드/배포, 계정 생성, 자격 증명, 서명,
  결제 및 앱 이전을 실행하지 않습니다. `-B`는 Python 바이트코드
  캐시 생성도 방지합니다.
- 존재하는 대상에는 dry-run도 apply도 성공하지 않습니다. 생성 후
  오류나 중단이 발생하면 새 대상 폴더가 일부 남을 수 있습니다.
  기존 파일을 덮어쓰거나 자동 삭제하지 않습니다. 출력 오류도 이미
  생성됐을 가능성이 있으니 사용자가 확인 후 새 경로를 선택합니다.

JSON 보고서는 `schema_version: 1`, `command: scaffold`,
`status: planned|created`, `prototype: offline_web`, `destination`,
`slug`, `name`, `kind`, `intended_targets`, `manifest`,
`native_verification: not_run`, `release_approved: false`, 정렬된
`files`(대상 디렉터리 기준 상대 path, bytes, sha256)을 제공합니다.
같은 입력의 계획과 생성은 status를 제외하고 동일합니다.

| 종료 코드 | scaffold 의미 |
| --- | --- |
| 0 | 계획 완료 또는 명시 신규 생성 완료. 실제 앱 테스트/출시 승인 아님. |
| 2 | 잘못된 인수/경로 또는 읽기·생성·출력 오류. 성공 보고서를 제공하지 않음. apply 이후 오류는 대상 폴더를 직접 확인. |

`check/plan`의 기존 exit 0/1/2와 JSON/text 계약은 변경되지 않습니다.

## 4. 검증 및 다음 단계

기본 하네스는 Python 표준 라이브러리만 사용하여 두 종류 실제 생성,
dry-run 불변성, 계획-생성 SHA 일치, 경계 거부, 중복 대상 보호 및 기존
manifest 체크를 시험합니다.

```sh
python -B -m unittest discover -s tests -p "test_*.py" -v
```

추가적인 실제 로컬 브라우저 smoke는 **이미 설치된** Playwright Python
패키지 및 Chromium 실행 파일이 있는 환경에서만 선택적으로 실행합니다.
이 스크립트는 설치/다운로드, 서버, 외부 사이트 연결을 수행하지 않습니다.

```sh
python -B tests/browser_scaffold.py --chromium /path/to/local/chromium
```

새 임시 starter를 file://로 열고 320/1280px 화면, 폼 입력·체크·삭제,
키보드 게임 풀이·리셋, 텍스트 기반 상태, 네트워크 요청 없음 및 생성 원본
불변성을 확인합니다. 이는 해당 브라우저의 작은 실제 동작 검증이지
Android/iOS native, 실기기 접근성, 시장 성과나 법적 검토가 아닙니다.
