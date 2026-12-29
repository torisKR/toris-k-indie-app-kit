---
name: monorepo-pipeline
description: 한국 1인 개발자의 앱·게임 모노레포에서 대상 앱, 타깃, 버전, 테스트 및 에셋 출처·검토 선언을 확인하고 K-Indie App Kit의 읽기 전용 check와 plan을 실행하며 명시적 신규 웹 프로토타입을 로컬 scaffold할 수 있다. 배포·이전·권리·실제 테스트 승인을 대신하지 않는다.
---

# 앱·게임 모노레포 체크 및 계획

대상 앱을 작고 검증 가능한 릴리스 후보로 관리한다. 실제 사용자가 반복할 수 있는 작업을 우선하되 다른 앱의 코드나 데이터를 수정하지 않는다.

## 필요한 입력

- 사용자가 지정한 저장소/모노레포 경로와 앱 slug, 생산성 앱/게임 구분, 원래의 빌드 시스템 및 타깃.
- 명시적인 앱 source_root, 버전, Android/iOS 지원 타깃, 사용 에셋의 원본/생성/제3자 출처와 권리 확인 기록.
- 실제 로컬 빌드/테스트를 실행했는지와 확인할 수 있는 시험 결과. 확인되지 않은 테스트는 `not_run`으로 남긴다.
- 스토어 작업이 목적이라면 해당 플랫폼의 최신 공식 정책 및 계정 요건을 별도 확인할 필요가 있는지 구분한다. 계정 종류를 테스트/검증 요구 회피 방법으로 제안하지 않는다.
- 이 skill만 설치한 상태라면 실제 CLI 소스가 있는 K-Indie App Kit 저장소 체크아웃을 별도로 준비해야 한다. 임의 사이트에서 코드를 내려받거나 실행하지 않는다.

## 절차

1. 앱 기획/게임 기획 스킬의 산출물로 작은 구현 범위와 실제 사용자의 검증 조건을 정한다. 새 앱과 기존 앱을 구분하고 기존 데이터·설정·공용 모듈 변경을 명확히 한다.
2. 선택한 모노레포 구조를 확인한다. 현재 manifest v1 계약은 저장소의 `docs/PIPELINE.md`와 `examples/workspace/manifest.json`을 기준으로 읽는다. 실제 앱 루트 밖을 스캔하지 않으며 상대 경로는 신뢰 가능한 workspace 내부만 사용한다. 신규 웹 프로토타입을 요청한 경우에만 `docs/SCAFFOLD.md`의 `scaffold`를 사용할 수 있다. 사용자 지정 workspace·존재하는 부모·새로운 상대 대상·앱 종류·이름·향후 의도 native 타깃을 확인하고 계획부터 실행한다. 실제 생성이 요청된 명시적 새 대상에만 `--apply`를 사용한다. 기존 파일·상위 manifest를 수정하지 않으며, 생성된 앱별 manifest는 pending / not_run 상태이다. 웹 동작을 native 테스트나 스토어 승인으로 해석하지 않는다.
3. 앱별 `slug`, `name`, `kind`, `source_root`, `version`, `targets`, `assets`, `verification`을 실제 자료에 근거해 정리한다. 타깃별 `verification.state`와 `verification.evidence`, 에셋별 `provenance`, `license`, `evidence`, `review_state`를 정확히 기록한다. 확인되지 않은 라이선스/근거는 null, 검토는 pending, 테스트는 not_run. 파일 존재만으로 그 내용이나 사용권이 증명되었다고 하지 않는다.
4. 저장소 루트에서 Python 3.11 이상으로 CLI를 실행한다. 샘플과 실제 프로젝트는 구별한다.

```sh
python -B -m kindie_kit check --workspace examples/workspace --manifest manifest.json --output json
python -B -m kindie_kit plan --workspace examples/workspace --manifest manifest.json
```

위 명령은 예시이다. 실제 작업은 사용자가 지정한 workspace와 그 안의 상대 manifest 경로로 인자를 바꾼다. 셸 문자열에 manifest 값을 그대로 삽입해 실행하지 않는다. 인자를 별도 값으로 전달한다. check와 plan은 명시 경로를 검사하며, scaffold는 명시한 신규 대상의 웹 스타터만 생성한다. 앱 빌드나 스토어 작업을 실행하지 않는다.

## 결과에 따른 다음 단계

- Exit 2: 형식·범위·파일시스템 경계 오류. stderr 진단을 확인하고 승인된 프로젝트 범위 안에서 원인을 수정/설명한다. 경로 검사를 제거하거나 잘못된 입력을 무시하지 않는다.
- Exit 1: 선언상 finding이 있으므로 해당 항목을 다음 조치로 기록한다. 존재하지 않는 증거를 만들거나 테스트 상태를 거짓으로 passed로 변경하지 않는다. 실제 테스트를 실행할 권한과 입증 자료가 있다면 해당 앱의 원래 엔트리포인트에서 로컬 테스트를 실행한다. 앱 자체의 검증 도구와 이 CLI는 별도이다.
- Exit 0: manifest 선언 및 경로 상태에서 finding 없음. 실제 테스트·권리·계정 자격·출시 승인 통과를 의미하지 않는다. `release_approved=false`는 항상 유지한다.
- Plan의 `store_readiness`, `publication`, `transfer`는 모두 사람이 확인하는 manual_required 게이트다. 계정/서명 키/결제/정산 정보 등의 비밀을 수집하거나 전송하지 않고, 별도 사용자 승인 및 해당 서비스 공식 요건 없이는 외부 게시나 계정 작업을 하지 않는다.

기존 2개 앱 샘플은 테스트와 에셋 리뷰가 대기 중이므로 정확히 다섯 개 finding과 exit 1을 예상한다. scaffold 직후 단일 앱 manifest의 finding은 pending 에셋 하나와 명시한 not_run 타깃 수의 합이다. CI에서 예제를 가짜 통과로 바꾸지 않는다.

## 산출물·완료 기준

- 타깃 앱의 검증 가능한 기능 계획, 명시적인 로컬 경로·버전·타깃과 실제 증거가 기록된 manifest.
- JSON check 결과 및 사람의 다음 조치가 포함된 plan. 반환 코드와 아직 확인할 사항을 함께 표시.
- 실제 프로젝트 테스트와 CLI 하네스 결과를 분리 기록. 테스트를 실행할 수 없거나 권리·정책 근거가 미확인이라면 솔직히 표시한다.
- 게시/이전/계정 작업은 별도 수동 검토와 사용자 승인 아래 진행할 항목으로만 남긴다. 조직/개인 계정 선택이나 앱 이전을 필수 테스트·검증 우회 수단으로 권하지 않는다.
