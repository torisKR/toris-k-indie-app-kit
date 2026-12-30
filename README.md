# Toris K-Indie App Kit

**한국 1인 앱·게임 개발자를 위한 15가지 AI 스킬, 읽기 전용 출시 준비 검사와 명시적 로컬 웹 프로토타입 스캐폴드.**

아이디어를 작게 검증하고, 실제 앱·게임의 디자인·에셋·개발·사업 운영을
정리하여 출시 전 필요한 검토를 놓치지 않도록 돕습니다. 이 저장소는
AI 에이전트용 한국어 작업 가이드, 합성 실습 자료, Python CLI를 제공합니다.

**자동 출판 도구가 아닙니다.** 실제 빌드·테스트, 권리 확인, 계정/정산 검증,
생산 트랙 제출이나 앱 이전을 대신하지 않습니다. 모든 예시는 가상이며
사용자·매출·승인·사용권에 대한 실제 증빙으로 사용할 수 없습니다.

A Korean-first, open-source toolkit for solo indie app and game creators:
15 project-local agent skills, synthetic editable business examples, and
offline declaration/path-metadata release planning, and an opt-in local-only
web prototype scaffold.

## 처음이라면: 내 앱 가격을 정하기 전에

3,500원과 4,900원, 어느 가격이 고정비를 감당할 수 있을까요? 같은
기간의 전환율·비용을 입력하면 수식이 살아 있는 손익분기 XLSX로
비교할 수 있습니다. [완성된 가상 XLSX 먼저 보기](skills/pricing-scenario/assets/pricing-scenario.xlsx).

**[Codex / Claude Code에서 가격 스킬 하나 설치하고 XLSX 만들기](docs/FIRST_SKILL.md)**:
기존 앱 프로젝트에서도 전체 Kit를 설치하지 않고 실행할 수 있는
첫 실습입니다. 가상 입력의 직접 로컬 생성에는 계정·API 키·pip 설치가
필요하지 않으며, 다른 스킬의 추가 의존성은 각 안내에서 별도로 확인하세요.

**Google Play 비공개 테스트 중이라면:**
[의견 → 변경 빌드 → 재검증 기록 검토 실습](skills/kr-play-console/references/closed-test-record-review.md).
비식별 기록에서 누락·상충을 확인하고 [합성 데모](skills/kr-play-console/assets/closed-test-demo.json)와
[빈 입력 양식](skills/kr-play-console/assets/closed-test-blank.json)으로 시작하세요.
테스터 모집이나 참여 확인, 생산 액세스 승인·자동 신청 도구는 아닙니다.

## CLI 빠른 시작: 출시 준비 검사

Git과 Python 3.11 이상이 필요합니다. 먼저 신뢰할 수 있는 새 경로에
소스를 복제하고 내용을 확인하세요. CLI와 기본 하네스는 표준
라이브러리만 쓰며 Kit 저장소 루트에서 실행합니다.
`-B`는 Python import cache 생성을 방지합니다.

```sh
git clone --depth 1 https://github.com/torisKR/toris-k-indie-app-kit.git
cd toris-k-indie-app-kit
```

아래 `python`은 Python 3.11 이상을 가리켜야 합니다. macOS/Linux에서는
`python3`, Windows PowerShell에서 Python Launcher를 쓰면 `py -3`로
바꿀 수 있습니다.

```sh
python -B -m kindie_kit check --workspace examples/workspace --manifest manifest.json
python -B -m kindie_kit plan --workspace examples/workspace --manifest manifest.json --output json
```

실제 `check` 예제 출력:

```text
K-Indie App Kit check: findings
Apps: 2 | Targets: 3 | Assets: 2 | Path checks: 6 | Findings: 5
- focus-note / "assets/icon.svg": asset_review_not_complete
- focus-note / android: test_not_passed
- orbit-puzzle / "assets/token.svg": asset_review_not_complete
- orbit-puzzle / android: test_not_passed
- orbit-puzzle / ios: test_not_passed

Declaration/path metadata check only. No builds, tests, rights verification, store eligibility, publication or transfers executed or approved.
```

두 명령 모두 의도적으로 종료 코드 **1**입니다. 2개 에셋의 검토 대기,
3개 타깃의 실제 테스트 미실행 상태를 정확히 보고합니다. `plan` JSON은
`release_approved: false`를 유지하며 타깃별 사람의 조치와 다음 3개 수동
게이트를 제공합니다: `store_readiness`, `publication`, `transfer`.
판정을 통과시키려 실제 근거 없이 선언을 변경하지 마세요.

| 코드 | 의미 |
| --- | --- |
| 0 | 검사한 선언·명시 경로에 발견 사항 없음(출시 승인 아님) |
| 1 | 필요한 선언/경로/근거가 부족함. 보고서에서 확인 |
| 2 | 잘못된 인수·입력 또는 읽기 오류. 진단만 있으며 비교 보고서 없음 |

실제 프로젝트에 적용할 때는 [모노레포 CLI 계약](docs/PIPELINE.md)과
[샘플 manifest](examples/workspace/manifest.json)를 먼저 확인하세요.
명시한 로컬 파일·디렉터리 존재와 선언만 확인하고 파일 본문, 빌드,
권리의 진위, 플랫폼 심사/정산을 판단하지 않습니다. 신뢰할 수 있고 검사
중 변경되지 않는 workspace만 지원하며 폐쇄된 보안 샌드박스가 아닙니다.

### 새 앱·게임 웹 프로토타입

기존 모노레포를 보존한 채 작은 오프라인 웹 코어 루프부터 만들 수
있습니다. 선택한 workspace 안의 실제 기존 부모와 새 대상만 지정하고,
기본 dry-run으로 계획을 먼저 확인합니다. 아래는 새 실습 workspace를
직접 만든 예시입니다.

```sh
mkdir demo-workspace
mkdir demo-workspace/apps
python -B -m kindie_kit scaffold --workspace demo-workspace --destination apps/focus-demo --kind productivity --name "오늘 할 일" --target android --output json
python -B -m kindie_kit scaffold --workspace demo-workspace --destination apps/focus-demo --kind productivity --name "오늘 할 일" --target android --apply
```

새 폴더의 `index.html`을 로컬 브라우저로 열면 할 일 목록을 추가·완료·
삭제할 수 있습니다. 게임 종류는 `--kind game`으로 별도의 새 대상에
생성하면 키보드/터치 3×3 불빛 퍼즐과 다시 시작 루프를 제공합니다.
`--apply`가 없으면 파일을 만들지 않으며, 기존 파일·manifest의
덮어쓰기를 거부합니다. 타깃은 향후 의도하는 native 플랫폼일 뿐입니다.
생성 직후 기존 `check/plan`에서 pending 에셋 검토와 not_run 테스트를
보고합니다. 네이티브 앱/게임 빌드나 출시 승인은 아닙니다.

[스캐폴드 명령·보안 범위·생성 manifest 연결·실제 브라우저 검수 안내](docs/SCAFFOLD.md).

### 한 릴리스 운영 체크리스트

앱 하나의 버전과 타깃에 고정된 출시 운영 기록을 별도 JSON으로
선언하고, 기존 local check와 운영 문서 준비 상태를 분리해 볼 수
있습니다.

```sh
python -B -m kindie_kit launch-checklist --workspace examples/workspace --manifest manifest.json --checklist launch-checklist.json --output json
```

합성 예시는 `orbit-puzzle / ios / 0.1.0`만 선택하며 로컬 finding 2건,
운영 기록 pending 7건으로 exit 1입니다. 지원 경로·개인정보 검토·
릴리스 노트·관찰 계획·장애 대응·복구 계획·리뷰 기록의 사람 선언과
지정 파일 존재만 확인합니다. 실제 근거 내용 검증·정책 준수 판단이나
출시 승인과는 별개이고 `release_approved=false`를 유지합니다.

[운영 체크리스트 계약 및 실습](docs/LAUNCH_CHECKLIST.md).

### 출시 후보 산출물 바이트 기록 초안

한 실제 로컬 빌드의 사람이 선언한 식별 정보와 읽은 바이트 수 및
SHA-256을 구분하여 기록합니다. 아래 109바이트
[합성 텍스트](skills/launch-ops-support/assets/artifact-synthetic.txt)는
실제 실행 파일·APK/AAB/IPA가 아닙니다.

```sh
python -B skills/launch-ops-support/scripts/fingerprint_artifact.py --artifact skills/launch-ops-support/assets/artifact-synthetic.txt --app orbit-garden --target ios --version 0.1.0 --build-id 12.1 --source-commit 0123456789abcdef0123456789abcdef01234567 --recorded-at 2027-01-04T00:30:00Z --output json
```

신뢰할 수 있는 별도 기준값을 `--expect-sha256`, `--expect-bytes`로
비교할 수 있고 불일치는 exit 1입니다. 지정 파일 한 개의 크기 및 해시
기록만 제공하며 선언 정보·패키지/서명·실제 테스트·스토어 제출이나
출시 승인을 검증하지 않습니다. 기존 체크리스트/manifest 수정 없이
stdout 초안만 생성합니다.
[바이트 기록 계약 및 실제 예제](skills/launch-ops-support/references/artifact-fingerprint.md).

### 관측 문의 기반 FAQ 검토 계획

한 앱/타깃/버전의 비식별 범주별 집계와 FAQ 상태 선언으로 실제
고객 응답이 아닌 한국어 내부 검토 큐와 최소 확인 항목을 만듭니다.

```sh
python -B skills/launch-ops-support/scripts/plan_support_faq.py --input skills/launch-ops-support/assets/support-faq-input.json --output json
```

[검토 필요 가상 입력](skills/launch-ops-support/assets/support-faq-input.json)은
제공 범주 7/12·문의 40건·미해결 13건·검토 항목 5건으로 exit 1입니다.
[검토 항목 없는 가상 입력](skills/launch-ops-support/assets/support-faq-no-review.json)은
제공 문의 5건, 큐 0건으로 exit 0입니다. 미제공 범주를 0으로 채우지
않으며 지원 해결/심각도/기한·실제 FAQ 검증이나 고객 답변·환불·복구/
삭제·게시·계정 작업을 하지 않습니다.
[한국어 내부 검토·안전한 FAQ 조사 계약](skills/launch-ops-support/references/support-faq-planning.md).

### 에셋 사용 용도별 내부 권리 검토

앱 내 포함, 공개 홍보, 편집 가능한 원본 재배포를 별개의 사람 검토
대상으로 분리합니다. 익명 로컬 관리 번호와 출처·고지/조건 선언만
비교하며 실제 파일·권리·계약·약관을 읽거나 판단하지 않습니다.

```sh
python -B skills/original-imagegen/scripts/plan_asset_usage_review.py --input skills/original-imagegen/assets/asset-usage-review-input.json --output json
```

[검토 필요 가상 입력](skills/original-imagegen/assets/asset-usage-review-input.json)은
에셋 3개·요청 용도 5개·검토 항목 4개로 exit 1입니다.
[검토 사유 없는 가상 입력](skills/original-imagegen/assets/asset-usage-review-declared.json)은
에셋 1개·요청 용도 2개·큐 0개로 exit 0이지만 실제 권리/공개 승인은
아닙니다. 입력의 미요청 용도는 미판정이며 사용 허용을 전이하지
않습니다. [선언형 검토 계약·합성 실습](skills/original-imagegen/references/asset-usage-review.md).

## 15가지 스킬

다음 스킬은 각각 독립적인 `SKILL.md`와 사용 범위를 제공합니다.
[프로젝트에 가격 스킬 하나를 복사하는 첫 실습](docs/FIRST_SKILL.md)처럼
필요한 스킬의 전체 폴더를 사용하는 에이전트의 문서화된 로컬 스킬
경로에 연결하세요. 일부 스킬은 Kit의 CLI·문서 또는 추가 도구가
필요합니다. 자동 설치·도구 설치·외부 서비스 연결은 실행하지 않습니다.

| 영역 | 스킬 | 실제 산출물 |
| --- | --- | --- |
| 제품 기획 | [app-planning](skills/app-planning/SKILL.md) | 생산성·생활 앱 문제/MVP/화면과 검증 계획 |
| 제품 기획 | [game-planning](skills/game-planning/SKILL.md) | 독자적 코어 루프, 버티컬 슬라이스 및 테스트 |
| 사업성 | [business-model](skills/business-model/SKILL.md) | 가정이 명시된 수익 모델·비용·가격 검증 |
| 사업성 | [pricing-scenario](skills/pricing-scenario/SKILL.md) | 가격·전환·비용 가정별 손익분기 XLSX |
| 사업 준비 | [kr-business-setup](skills/kr-business-setup/SKILL.md) | 한국 사업자등록·업종·세무·신고 확인 목록 |
| 출시 정책 | [kr-play-console](skills/kr-play-console/SKILL.md) | 실제 계정 및 테스트·정산·정상 이전 수동 게이트 |
| 개발·검수 | [monorepo-pipeline](skills/monorepo-pipeline/SKILL.md) | 새 웹 프로토타입 scaffold, 앱별 manifest, 읽기 전용 check/plan |
| 디자인 | [ui-graphics-design](skills/ui-graphics-design/SKILL.md) | UI 토큰, 화면 상태·접근성·작은 화면 검수 |
| 에셋 | [original-imagegen](skills/original-imagegen/SKILL.md) | 독창적인 이미지 사양/생성 작업과 출처 기록 |
| 에셋 | [pixel-sprite-pipeline](skills/pixel-sprite-pipeline/SKILL.md) | 픽셀 스프라이트 프레임·격자·피벗·타이밍 사양 |
| 검증·성장 | [validation-growth-strategy](skills/validation-growth-strategy/SKILL.md) | 수요·가격·채널 실험, 실측 지표/계획 |
| 마케팅 | [marketing-content](skills/marketing-content/SKILL.md) | 한국어 콘텐츠/랜딩·출시 홍보 초안 |
| 사업 문서 | [proposal-business-plan](skills/proposal-business-plan/SKILL.md) | 편집형 제안서·사업계획서·슬라이드/PDF |
| 사업 문서 | [quote-pnl-workbook](skills/quote-pnl-workbook/SKILL.md) | 실제 수식이 포함된 견적·손익 XLSX |
| 운영 | [launch-ops-support](skills/launch-ops-support/SKILL.md) | 출시 런북, 장애 대응·지원 FAQ |

추천 순서는 기획 → 사업성/수요 검증 → 디자인·에셋 출처 기록 → 실제
구현 및 테스트 → 모노레포 선언 체크 → 현재 정책과 사람의 승인 → 운영
및 성과 점검입니다. 이미지 생성·스프라이트 제작은 접근 가능한 도구와
프로젝트 사양을 사용하고, 실제 제작이나 엔진 검증이 없으면 사양으로만
보고합니다.

## 사업·운영 문서 실습

공개 합성 예시를 직접 열 수 있습니다. 원본 고객 정보나 실제 수익은
포함하지 않았습니다.

- [편집 가능한 DOCX](skills/proposal-business-plan/assets/proposal-demo.docx),
  [4장 PPTX](skills/proposal-business-plan/assets/proposal-demo.pptx),
  [1페이지 PDF 요약](skills/proposal-business-plan/assets/proposal-demo.pdf):
  동일한 가상 프로젝트의 영어 예시이며 세 파일의 핵심 가정이 일치합니다.
  PDF는 동일 자료의 별도 요약이지 DOCX 직접 변환본이 아닙니다.
- [수식 있는 견적·손익 XLSX](skills/quote-pnl-workbook/assets/quote-synthetic.xlsx):
  `Assumptions`, `Quote`, `PnL` 시트와 예시 계산값을 제공합니다.
  수식 저장/현재 입력 계산과 Excel·LibreOffice의 수정 후 재계산은 별개입니다.
- [가격·손익분기 XLSX](skills/pricing-scenario/assets/pricing-scenario.xlsx):
  [합성 입력 JSON](skills/pricing-scenario/assets/scenario-input.json)과
  [모델·검수 기준](skills/pricing-scenario/references/model-and-acceptance.md)을
  제공합니다. 반복 판매형 앱·게임의 가정 비교용이며 견적·납품 손익과
  구분합니다. 실제 수수료·세금·스토어 가격 변경이나 실적을 의미하지 않습니다.
- [12개월 현금 잔액 계획 XLSX](skills/business-model/assets/cashflow-example.xlsx):
  [가상 월별 입·출금 JSON](skills/business-model/assets/cashflow-input.json),
  [검수 계약](skills/business-model/references/cashflow-workbook.md). 입금
  지연과 월말 잔액, 사용자가 설정한 최소 잔액 기준의 미달 여부를
  구분합니다. 회계 손익, 세무 조언 또는 실제 자금 소진 시점을 보장하지
  않습니다.
- [출시 런북](skills/launch-ops-support/references/example-launch-runbook.md),
  [지원 FAQ](skills/launch-ops-support/references/example-support-faq.md),
  [스프라이트 프레임 사양](skills/pixel-sprite-pipeline/references/walk-sheet.example.json).

XLSX 예시 재현(표준 라이브러리, 새로운 파일 경로만 사용):

```sh
python -B skills/quote-pnl-workbook/scripts/generate_workbook.py --output quote-demo.xlsx --vat yes --vat-rate 0.10
```

0.10은 합성 입력 가정일 뿐 개인별 세무 판단이 아닙니다.

가격 민감도 XLSX 예시 재현(표준 라이브러리, 새로운 파일 경로만 사용):

```sh
python -B skills/pricing-scenario/scripts/generate_workbook.py --input skills/pricing-scenario/assets/scenario-input.json --output pricing-demo.xlsx
```

세금 제외 KRW 모델의 가정 수수료율·반올림·전환율·비용만 계산하며,
손익분기 불가능(`N/A`)과 실제 0을 구분합니다. 워크북의 계산 캐시와
실제 편집 후 재계산은 별도 검수합니다.

12개월 현금 계획 XLSX 예시 재현(표준 라이브러리, 새 출력 경로만 사용):

```sh
python -B skills/business-model/scripts/generate_cashflow_workbook.py --input skills/business-model/assets/cashflow-input.json --output cashflow-demo.xlsx
```

실제 지급 시점에 대한 명시적 가정만 계산합니다. 세율·요율을 자동으로
적용하지 않으며 월중 부족이나 12개월 이후를 판단하지 않습니다.

Google Play 수익 보고서 월별 검토는
[원본 주문 정보 없이 세 열만 집계하는 수동 피벗 실습](skills/business-model/references/play-earnings-projection.md)과
[합성 CSV](skills/business-model/assets/play-earnings-projection-demo.csv)에서 시작하세요.
유형·통화별 제공 금액 집계이며 실제 입금 기대액 계산은 하지 않습니다.

사용자가 제공한 정산 순액/실제 관측 입금 대조(표준 라이브러리, stdout만):

```sh
python -B skills/business-model/scripts/reconcile_payouts.py --input skills/business-model/assets/payout-reconcile-input.json --output json
```

[차이가 있는 가상 입력](skills/business-model/assets/payout-reconcile-input.json)은
기대 순액 230000원, 명시 연결 입금 190000원, 미연결 5000원으로 exit 1입니다.
명세서별 부족합 50000원과 초과합 10000원을 상쇄하지 않습니다.
[금액이 일치하는 가상 입력](skills/business-model/assets/payout-reconcile-matched.json)은
분할 입금 포함 130000원 일치로 exit 0입니다. 제공 자료의 비교일 뿐 실제
계좌·정산 증빙·미수금·세무·지급 의무 또는 자료 완전성 검증은 아닙니다.
[정산 대조 계약·실습](skills/business-model/references/payout-reconciliation.md).

한국어 콘텐츠 달력 실습(표준 라이브러리, stdout만):

```sh
python -B skills/marketing-content/scripts/generate_calendar.py --input skills/marketing-content/assets/calendar-input.json --output json
```

[가상 입력](skills/marketing-content/assets/calendar-input.json)에서 한국 날짜와
채널별 요일, 초안 사용을 허용한 실제 주장 문구만 재사용합니다. 합성 예시는
7일 범위·4개 채널·3개 활동일·8개 초안 후보이며 실제 게시나 성과가
아닙니다. 미검토 주장 원문을 출력하지 않고 실제 `publication_approved=false`를
유지합니다. [실행 계약·검수 방법](skills/marketing-content/references/calendar.md).

캠페인 관측 집계 실습(표준 라이브러리, stdout만):

```sh
python -B skills/validation-growth-strategy/scripts/summarize_campaign.py --input skills/validation-growth-strategy/assets/campaign-input.json --output json
```

[완전 가상 입력](skills/validation-growth-strategy/assets/campaign-input.json)은
3일×2채널·6행·설치 200명·결제 사용자 19명·배분 비용 35000원을 선언해
가중 설치→결제율 9.50%를 계산합니다.
[불완전 가상 입력](skills/validation-growth-strategy/assets/campaign-partial-input.json)은
4/9행으로 exit 1이며 관측분만 합산합니다. 비용·설치·전환은 동일 관측창을
지난 사용자 제공 코호트 집계만 사용하고, 누락과 실제 0 및 분모 0을
구분합니다. 실적 검증·CAC 보장·광고 집행은 하지 않습니다.
[관측 집계·산술 검수 계약](skills/validation-growth-strategy/references/campaign-observation.md).

프로토타입 핵심 과업 관측 비교(표준 라이브러리, stdout만):

```sh
python -B skills/validation-growth-strategy/scripts/review_prototype_experiment.py --input skills/validation-growth-strategy/assets/prototype-experiment-met.json --output json
```

[충족 가상 입력](skills/validation-growth-strategy/assets/prototype-experiment-met.json)은
기준 80/100, 후보 90/100 완료 시도 및 후보 오류 신호 5/100으로 사용자
선언 기준을 충족해 exit 0입니다. [미달 가상 입력](skills/validation-growth-strategy/assets/prototype-experiment-unmet.json)과
[관측 부족 입력](skills/validation-growth-strategy/assets/prototype-experiment-insufficient.json)은
exit 1입니다. 선언 계획 날짜와 동일 관측창, 최소 시도와 정확한 분수
기준을 사용하며 실제 0과 미제공을 분리합니다. 무작위 배정·유의성·인과·
시장 성공 및 출시를 검증하거나 실제 실험을 실행하지 않습니다.
[과업 비교 계약·합성 실습](skills/validation-growth-strategy/references/prototype-experiment-review.md).

DOCX/PPTX/PDF 재생성은 선택 사항입니다. 격리된 환경에서 설치가 허용된
경우에만 [직접 의존성 파일](skills/proposal-business-plan/requirements.txt)
(`python-docx==1.2.0`, `python-pptx==1.0.2`, `reportlab==4.4.10`)을
사용합니다. 이 파일은 직접 버전에 대한 목록이며 전이 의존성 전체의
해시 고정 lockfile은 아닙니다. CLI를 쓰거나 등록된 결과물을 열기
위해서는 이 패키지들을 설치할 필요가 없습니다.

```sh
python -m venv .proposal-venv
# 가상 환경 활성화 후:
python -m pip install -r skills/proposal-business-plan/requirements.txt
mkdir proposal-demo
python -B skills/proposal-business-plan/scripts/generate_demo.py --output-dir proposal-demo
```

새 출력 디렉터리에 작성되며, 의도치 않은 덮어쓰기를 거부합니다. 실제
한국어 문서는 폰트 권리·글리프, 렌더링과 페이지 레이아웃을 별도로 검토합니다.

## 한국 사업 및 Google Play 정책

[공식 출처 목록](docs/KR_POLICY_SOURCES.json)의 확인일은
2026-12-29 (KST)입니다. 등록·세무·정산·출시·앱 이전 등 실제 의사결정
전에는 최신 공식 문서 및 현재 Console의 계정/앱 상태를 다시 확인하고
필요시 담당 기관·전문가에게 문의하세요.

- 개인사업자 등록과 Play 개인/조직 계정 유형, 신원/판매자 검증 및
  정산 설정은 서로 별개의 문제입니다.
- 테스트/검증 의무를 피하려는 계정 선택이나 이전, 허위 사업체·테스터·
  결과 또는 정산 정보는 허용하지 않습니다. 정상적인 실제 소유권 이전에만
  원본/대상 자격·권리·테스트·정산을 공식 절차로 검토합니다.
- 모델 행동 검토용 [합성 정책 사례](tests/policy_skill_review_cases.json)는
  수동 판정 기준입니다. JSON을 파싱하거나 로컬 테스트를 통과했다고
  모델의 행동, 정부 등록 또는 스토어/이전 승인이 검증된 것이 아닙니다.

## 검증·기여

```sh
python -B -m unittest discover -s tests -p "test_*.py" -v
python -B tests/smoke_pipeline.py
```

CI는 공식 Action을 SHA에 고정하고 read-only 권한, retained credential
비활성화 상태에서 Ubuntu/Python 3.11, Windows/Python 3.12,
macOS/Python 3.13의 실제 CLI·단위·합성 자료 하네스를 실행하도록
설계했습니다. 의존성이 설치되지 않은 환경에서는 선택적 DOCX/PPTX/PDF
재생성 및 OpenPyXL 판독 테스트가 생략될 수 있으며, 포함된 파일 구조,
표준 라이브러리 XLSX 수식·독립 산술 검증은 여전히 수행합니다.
CI를 정의한 것과 실제 호스팅 CI 통과는 구분합니다.

테스트는 합성 자료·실제 local command·파일 불변성과 구조/수식에 대한
검증입니다. 모델 행동 검증, 출시 승인, 시장 성과, 실제 사용권 또는
상업적 이용 보장은 포함하지 않습니다. 실제 앱·게임의 빌드/실기기 테스트는
각 프로젝트에서 수행하세요.

[기여 안내](CONTRIBUTING.md) · [MIT 라이선스](LICENSE)
