---
name: launch-ops-support
description: 앱·게임 출시 운영 표준절차(SOP), 체크리스트·런북, 장애 대응 및 고객지원 FAQ를 실제 승인·확인 단계와 함께 작성한다.
---

# 출시 운영·지원

요청된 출시 대상, 버전/트랙, 지표 출처, 지원 채널, 담당자, 시간대를 확인한다. 신규 운영문서라면 실제 정보가 없을 때 합성 사례 또는 `미정`을 남긴다. 정확한 현재 스토어 정책, 환불 규정, 공지 의무 등은 현재 적용되는 공식 자료와 사용자 제공 정책을 확인한 뒤 기입한다.

## SOP / 출시 런북

- 목적, 적용 범위, 입력/출력, 담당자, 승인자가 명확해야 한다. 단계마다 관찰 가능한 검수 결과와 실패 시 중단·복구 기준을 포함한다.
- 실제 변경과 검증된 결과를 분리한다: 빌드 성공이 심사 승인이나 스토어 공개를 뜻하지 않는다. 사전 검사 → 내부 테스트 → 승인된 제출 → 상태 확인 순으로 기록한다.
- 제출/게시/배포·타깃이나 가격 변경·광고 캠페인·서비스 결제는 별도 사용자 승인 후에만 수행한다. 기존 계정 권한, 비밀 값, 테스트/프로덕션 구분을 존중한다. 실패한 게이트를 낮추거나 승인된 범위를 확대하지 않는다.
- 장애 시 먼저 영향, 버전, 시간, 관찰 가능한 증거를 남긴다. 롤백도 영향과 별도 승인을 확인한다. 미리 합의한 완화책만 사용한다. 원인 확정 전 고객지원이나 상태 문서에 단정하지 않는다.

구체 예시는 [출시 런북](references/example-launch-runbook.md)을 참고한다.

## 특정 릴리스의 로컬 운영 기록 관리

K-Indie App Kit 저장소가 실제로 준비되어 있다면
[운영 체크리스트 계약](../../docs/LAUNCH_CHECKLIST.md)을 사용한다.
기존 앱 manifest와 별도 운영 JSON에서 실제 앱 slug·버전·타깃 하나를
정확히 선택한다. 합성 예시는 다음과 같으며 실제 프로젝트가 아니고
exit 1이 정상이다.

```sh
python -B -m kindie_kit launch-checklist --workspace examples/workspace --manifest manifest.json --checklist launch-checklist.json --output json
```

지원·개인정보 검토·릴리스 노트·관찰 계획·장애 대응·복구 계획·
리뷰 기록 각각의 상태는 pending/blocked/recorded로 선언한다.
실제 사람이 작성한 기록 경로만 사용한다. 내용이 확인되기 전에는
recorded로 바꾸지 않는다. 로컬 에셋/테스트 finding과 운영 finding은
구별하여 설명하고 경로 존재를 진위/최신성/권리 검증으로 해석하지 않는다.
잘못된 입력/다른 버전은 exit 2로 거부한다. exit 0이어도
release_approved=false이고 스토어/게시/이전 수동 게이트는 모두
남는다. 실제 출시, 이전, 복구 및 외부 안내는 별도 사용자 승인과
최신 공식 정책 확인이 필요한 작업으로 둔다.

SDK 버전·설정이 바뀐 경우에는 선택적 [개인정보 고지 검토 인계 양식](references/sdk-disclosure-review-handoff.md)으로
현재 적용하는 공급자 자료와 실제 후보 동작 근거, 사람이 비교할
고지 및 미해결 작업을 정리할 수 있습니다. 기존 privacy_review 과제의
수동 검토를 위한 양식일 뿐 고지 자동 작성이나 출시 승인이 아닙니다.

## 출시 후보 바이트 기록 초안 (선택)

기존 체크리스트의 사람 선언·근거 파일 존재와 달리 직접 선택한 한
로컬 산출물의 바이트와 SHA-256만 별도로 기록하려면
[산출물 지문 계약](references/artifact-fingerprint.md)을 사용합니다.
[텍스트 합성 입력](assets/artifact-synthetic.txt)은 실제 빌드가 아닙니다.

```sh
python -B skills/launch-ops-support/scripts/fingerprint_artifact.py --artifact skills/launch-ops-support/assets/artifact-synthetic.txt --app orbit-garden --target ios --version 0.1.0 --build-id 12.1 --source-commit 0123456789abcdef0123456789abcdef01234567 --recorded-at 2027-01-04T00:30:00Z --output json
```

선언된 앱/타깃/버전/빌드 번호/커밋/시각은 검증되지 않으며, 실제 파일
바이트와 분리합니다. 신뢰할 수 있는 별도 기준 해시/크기를 선택적으로
지정하고 불일치 시 exit 1을 확인합니다. 일치나 지문 생성 자체가
소스·서명·테스트·실제 스토어 제출 검증 또는 출시 승인이라는 뜻이
아닙니다. 경로/내용 출력이나 빌드·외부 업로드·실제 운영 기록 상태
변경 없이 stdout 초안만 제공하고 사람이 근거를 검토합니다.

## 관측 문의 집계로 FAQ 검토 계획 (선택)

한 앱/버전/타깃의 사용자 제공 비식별 범주별 문의 및 미해결 건수에서
내부 FAQ 조사와 지원 검토 항목을 정리하려면
[지원 FAQ 계획 계약](references/support-faq-planning.md)과
[가상 입력](assets/support-faq-input.json)을 사용합니다.

```sh
python -B skills/launch-ops-support/scripts/plan_support_faq.py --input skills/launch-ops-support/assets/support-faq-input.json --output json
```

미제공 범주는 0으로 채우지 않고 FAQ 상태는 사람이 선언합니다.
양수 문의와 미확인/누락/초안 FAQ 또는 미해결 건수를 기준으로
내부 검토 큐 및 범주별 안전한 한국어 최소 확인·검토 초안을 제공합니다.
순서가 심각도·긴급성 또는 실제 SLA 판단은 아닙니다. 계정/결제/
개인정보/데이터 분실은 권한 있는 사람의 확인 범위로 두며 실제 고객
원문·티켓·개인정보·거래 ID·계정 비밀을 입력하거나 고객 응답 작성/발송,
환불·복구·삭제·계정 조치·FAQ 게시는 수행하지 않습니다.
exit 0은 제공 기록에 해당 검토 조건이 없을 뿐 실제 지원 완료 검증이
아닙니다. exit 1은 검토 큐 또는 제공 문의 관측 없음입니다.

## 고객지원 FAQ

질문을 고객의 문제, 필요한 확인 정보, 가능한 해결책, 다음 행동으로 작성한다. 비밀번호·결제정보·개인 식별자를 요구하지 않는다. 공개 이슈는 재현에 필요한 최소 정보만 받는다. 답변할 수 없는 환불/결제/보상·개인정보 삭제·계정 액세스 정책은 확인된 공식 문구/담당자 경로만 제공하고 확정되지 않은 약속을 하지 않는다.

[지원 FAQ 예시](references/example-support-faq.md)는 합성 내부 템플릿이다. 실제 문의에 더 높은 권한이 있어도 승인되지 않은 조치를 수행하거나 외부 메시지를 발송하지 않는다. 사용자에게 문서·체크리스트와 승인 또는 미해결 상태를 전달한다.
