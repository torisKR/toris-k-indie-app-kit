# 에셋 사용 용도별 내부 권리 검토 기록

앱·게임에 한 번 포함하는 것, 홍보용 영상/이미지에 공개하는 것,
편집 가능한 원본을 공개 저장소에 재배포하는 것은 각각 다른 이용
범위일 수 있습니다. 무료 또는 AI 생성·직접 제작이라는 이유만으로
권리가 확인됐다고 가정하지 않습니다.

이 도구는 **사람이 별도로 검토한 선언과 가상 관리 번호**만 비교해
미확인 사항을 찾습니다. 원본 저작권, 상표/초상 권리, 라이선스 유효성,
최신 이용 약관, 계약 내용이나 실제 파일은 보거나 판정하지 않습니다.
기존 모노레포 manifest의 에셋 경로/증거존재 검사, Asset Doctor의
기술 메타데이터 검사, 실제 권리 확인은 각각 별도입니다.

## 실행

저장소 루트에서 Python 3.11+ 표준 라이브러리만 필요합니다.

```sh
python -B skills/original-imagegen/scripts/plan_asset_usage_review.py --input skills/original-imagegen/assets/asset-usage-review-input.json --output json
python -B skills/original-imagegen/scripts/plan_asset_usage_review.py --input skills/original-imagegen/assets/asset-usage-review-declared.json --output text
```

- 첫 [합성 입력](../assets/asset-usage-review-input.json)은 에셋 3개,
  요청 용도 5개, 내부 검토 큐 4개(3개 에셋)로 **exit 1**입니다.
  생성형 스프라이트의 앱 포함 선언이 있어도 홍보와 원본 재배포의 검토
  조건은 별개입니다. 폰트와 출처 불명의 오디오 역시 사람의 검토 대상입니다.
- 두 번째 [합성 입력](../assets/asset-usage-review-declared.json)은
  에셋 1개/사용 용도 2개, 큐 0개로 **exit 0**입니다.
  원본 재배포는 미요청이며 권리가 있다고 추정하지 않습니다.
- 두 예시는 추상적인 코드 및 가상의 관리 번호만 포함합니다. 실제 에셋,
  음악, 파일, 라이선스, 계약, 법률 판단이나 상업 사용 보장은 없습니다.

기본 출력은 text이며 JSON 또는 text는 UTF-8 LF stdout입니다. 파일을
생성/수정, 실제 원본 열기, 파일이나 권리 정보 검색, 게시 또는 외부
API 호출을 하지 않습니다.

| 코드 | 의미 |
| --- | --- |
| 0 | 제공한 1개 이상 에셋의 모든 요청 용도에 아래 선언상 검토 사유 없음 |
| 1 | 에셋 기록 없음 또는 하나 이상 선언상 미확인/미허용/미이행 항목 |
| 2 | 인수·읽기·스키마 오류. stdout 비교 기록 없이 고정된 오류 반환 |

Exit 0은 증거 존재·진위·최신성, 실제 의무 충족 또는 권리·공개
승인이 아닙니다. 빈 입력 목록은 자료가 없으므로 exit 1입니다.
닫힌 stdout의 쓰기 오류도 exit 2이며 소비자가 이미 읽은 일부
바이트는 되돌릴 수 없습니다.

## 입력의 정확한 계약

BOM 없는 UTF-8 JSON, 최대 256 KiB. 명시한 일반 파일 한 개를 읽습니다.
직접 지정한 링크/리파스·디렉터리·FIFO 등 일반 파일 아닌 leaf는 거부합니다.
부모 경로는 신뢰하는 변경되지 않는 로컬 디렉터리여야 하며 모든 조상을
격리하는 보안 샌드박스 또는 적대적 동시 변경의 증명을 제공하지 않습니다.
중복 JSON 키, 알려지지 않은 필드, 타입/enum 오류를 거부합니다. 허용되는
숫자는 정확한 정수 schema_version 1뿐입니다.

- 루트: `schema_version: 1`, `release`, `assets`.
- release: `app` 로컬 ASCII 소문자 슬러그(1~63자, 소문자로 시작,
  소문자/숫자 단어를 단일 하이픈으로 연결), `target` android/ios,
  `version` X.Y.Z(각 1~9 ASCII 숫자, 0 이외 선행 0 금지).
- assets: 0~256개 객체. `id`는 `asset-` + ASCII 숫자 1~6개,
  문자열 그대로 서로 고유. 앞 0은 보존합니다. 실제 파일명/사람의
  식별자가 아닙니다. `media_kind`: audio/font/image/other/sprite/video.
  `origin`: original/generated/third_party/unknown은 사람의 분류입니다.
  `source_ref`: null 또는 `source-` + ASCII 숫자 1~6개로 별도 사람이
  보관하는 익명 관리 번호. 입력값 자체가 증거가 아니며 경로가 아닙니다.
- 각 에셋의 `uses`: 1~3개 요청 용도 객체. 같은 channel 중복 금지.

| 키 | 허용 값 및 의미 |
| --- | --- |
| channel | embedded_app (앱·게임 포함), public_promotion (공개 홍보), source_redistribution (편집 원본/공개 소스 재배포) |
| review_state | unreviewed (미확인), recorded_allow (사람이 허용으로 기록), recorded_deny (사람이 미허용으로 기록) |
| condition_state | unknown (조건 미확인), not_required (사람이 조건 불필요로 기록), outstanding (미이행/검토 남음), recorded_complete (사람이 이행으로 기록) |
| evidence_ref | null 또는 evidence- + ASCII 숫자 1~6개. 해당 용도별 사람의 별도 검토 기록 관리 번호 |

예를 들어 앱 포함의 기록된 허용은 홍보 또는 편집 원본 재배포의
기록된 허용으로 전이되지 않습니다. 요청하지 않은 채널은
`unrequested_channels`에 명시되어 미판정입니다. 실제 사용 용도마다
사람이 별도 기록하세요. 서로 다른 용도나 asset에서 같은 관리 번호를
썼다는 사실만으로 근거가 공유·유효하다고 판단하지 않습니다.
출처/증거 참조 번호의 내용은 출력하지 않고 제공 여부만 출력합니다.
실제 자료의 저장 위치, URL, 파일명, 원문, 라이선스 문구, 계약·계정,
개인정보·비밀은 이 JSON에 넣지 마세요. 앱과 에셋 번호도 가상의 내부
식별자로 만들고 실제 사용자/계정 식별자를 넣지 않습니다.

## 검토 큐와 결과

에셋 ID(ASCII 문자열), 해당 에셋 내부 channel 순으로 출력합니다.
등록된 순서에 따라 결과가 변하지 않습니다. 수치 위험도, 권리·법적
심각도나 배포 우선순위가 아닙니다. 각 요청 용도에서 별도로 아래
사유를 검사하며 동시에 여러 사유가 존재할 수 있습니다.

| 순 | 사유 코드 | 선언 조건 |
| --- | --- | --- |
| 1 | origin_unknown | origin이 unknown |
| 2 | source_reference_missing | source_ref가 null |
| 3 | use_unreviewed | 해당 review_state가 unreviewed |
| 3 | use_declared_denied | 해당 review_state가 recorded_deny |
| 4 | conditions_unknown | 해당 condition_state가 unknown |
| 4 | conditions_outstanding | 해당 condition_state가 outstanding |
| 5 | use_evidence_missing | 해당 evidence_ref가 null |

사유가 하나라도 있는 요청 용도 한 개가 큐 항목 한 개입니다.
출처가 불명확해도 다른 검토 사유를 생략하지 않습니다. 미허용 상태와
조건 이행 선언이 같이 있어도 미허용 사유는 유지됩니다. 사람의 생각과
증거 기록을 정리하기 위한 고정 한국어 내부 검토 안내만 출력합니다.
실제 허가나 법률 조언을 생성하거나, 원본과 별도 자료를 조사하지 않습니다.

JSON은 scope local_declared_asset_use_review, status
no_records/review_required/no_declared_review_items, 제공 release,
summary(에셋 수/요청 용도 수/큐 수/영향 에셋 수/채널별 요청 및 큐 수),
assets(제공 에셋, 용도별 선언과 검토 사유, 미요청 용도), review_queue를
제공합니다. data_verified, rights_verified, publication_approved,
external_actions_performed는 항상 false입니다. 제공 자료의 누락 여부를
전체 프로젝트와 비교하지 않습니다. 채널 집계의 요청 0은 이 입력에서
요청이 없다는 뜻일 뿐 실제 자산이나 권리의 부재를 확인한 것이 아닙니다.

권리나 조건의 실제 검토가 필요한 경우 관련 원본과 현재 적용 조건을
권한 있는 사람이 별도로 확인하고, 필요하면 적절한 전문가와 협의하세요.
미확인 작업을 원격 저장소에 올리거나 기록을 거짓으로 변경하지 않습니다.
